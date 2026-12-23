import asyncio
import secrets
import time
from contextlib import aclosing, suppress
from datetime import datetime

from fastapi import HTTPException, Request, Response

from .config import FFMPEG_OPTIONS, MAX_CHANNELS
from .dvrip import DVRFailure, Frames, STAMP, connect

LIMIT = 512 * 1024 * 1024


def interval(data):
    try:
        channel = int(data["camera"])
        begin, end = data["inicio"], data["fim"]
        start = datetime.strptime(begin, STAMP)
        finish = datetime.strptime(end, STAMP)
        if (str(data["camera"]) != str(channel) or not 1 <= channel <= MAX_CHANNELS or start >= finish or start.date() != finish.date()
                or start.strftime(STAMP) != begin or finish.strftime(STAMP) != end):
            raise ValueError
        return channel, begin, end
    except (KeyError, TypeError, ValueError, OverflowError):
        raise HTTPException(400, "Informe uma câmera e horários válidos no mesmo dia.") from None


async def collect_mp4(reader, progress):
    # Os blocos são publicados na ordem de saída do FFmpeg. Um bloco pode
    # conter apenas parte de uma caixa MP4. O navegador faz a remontagem.
    while data := await reader.read(65536):
        progress["mp4"].extend(data)


async def convert(config, recording, progress):
    progress["mp4"] = bytearray()
    frames = Frames()
    process = output = None
    try:
        async with connect(config) as client:
            async with aclosing(client.download(recording)) as packets:
                async for packet in packets:
                    if not progress["bytes"]:
                        progress["start"] = time.monotonic()
                    progress["bytes"] += len(packet)
                    if progress["bytes"] > LIMIT:
                        raise DVRFailure("O arquivo excede o limite de 512 MiB.")
                    for frame in frames.feed(packet):
                        if process is None:
                            process = await asyncio.create_subprocess_exec(
                                config.ffmpeg, "-nostdin", "-loglevel", "error",
                                "-analyzeduration", "300000", "-probesize", "65536",
                                "-f", "h264", "-framerate", str(frames.fps), "-i", "pipe:0",
                                "-map", "0:v:0", "-an", "-c:v", "copy",
                                "-bsf:v", f"setts=pts=N/({frames.fps}*TB):dts=N/({frames.fps}*TB):duration=1/({frames.fps}*TB)",
                                "-movflags",
                                "frag_keyframe+empty_moov+default_base_moof",
                                "-flush_packets", "1", "-f", "mp4", "pipe:1",
                                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                                stderr=asyncio.subprocess.DEVNULL, **FFMPEG_OPTIONS)
                            output = asyncio.create_task(collect_mp4(process.stdout, progress))
                        process.stdin.write(frame)
                        await process.stdin.drain()
        if process is None:
            raise DVRFailure("O arquivo não contém vídeo H.264 legível.")
        process.stdin.close()
        await output
        video = progress["mp4"]
        if await process.wait() or b"moof" not in video:
            raise DVRFailure("O FFmpeg não conseguiu preparar o MP4.")
        return bytes(video)
    finally:
        if process and process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
            if output and output.cancelled():
                await process.stdout.read()
            await process.wait()
        if output:
            await asyncio.gather(output, return_exceptions=True)


def install_archive(app, primary, read_form):
    entries = {}
    job = None
    lock = asyncio.Lock()
    available = 0.0

    async def pause():
        if available > time.monotonic():
            await asyncio.sleep(available - time.monotonic())

    async def clear():
        nonlocal job
        entries.clear()
        if job:
            job["expiry"].cancel()
            task = job["task"]
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            job = None

    async def transfer(config, item, current):
        nonlocal available
        try:
            await pause()
            async with asyncio.timeout(1800):
                current["video"] = await convert(config, item, current)
            current["estado"] = "pronto"
        except DVRFailure as error:
            current.update(estado="erro", mensagem=str(error))
        except Exception:
            current.update(estado="erro", mensagem="Transferência incompleta. Confira o DVR e o FFmpeg.")
        finally:
            available = time.monotonic() + 4
            current.pop("mp4", None)
            if current is job:
                current["expiry"].cancel()
                current["expiry"] = asyncio.get_running_loop().call_later(600, expire, current["id"])

    def expire(key):
        nonlocal job
        if job and job["id"] == key:
            job["task"].cancel()
            job = None

    @app.post("/api/gravacoes/buscar")
    async def search(request: Request, response: Response):
        nonlocal available
        data = await read_form(request)
        args = interval(data)
        config = primary.config
        if lock.locked() or (job and not job["task"].done()):
            raise HTTPException(409, "Já existe uma consulta em andamento.")
        async with lock:
            await pause()
            try:
                async with asyncio.timeout(60):
                    async with connect(config) as client:
                        rows = await client.files(*args)
            except DVRFailure as error:
                raise HTTPException(422, str(error)) from None
            except (OSError, ValueError, KeyError, TypeError, asyncio.IncompleteReadError):
                raise HTTPException(502, "Falha na consulta. Confira a conexão e a porta DVRIP configurada.") from None
            finally:
                available = time.monotonic() + 4
            if config is not primary.config:
                raise HTTPException(409, "A configuração mudou. Busque novamente.")
            entries.clear()
            entries.update((secrets.token_hex(16), item) for item in rows)
            response.headers["Cache-Control"] = "no-store"
            return [{"id": key, "camera": item.channel, "inicio": item.begin, "fim": item.end,
                     "tipo": "Movimento" if "[M]" in item.filename else
                             "Contínua" if "[R]" in item.filename else "Gravação"}
                    for key, item in entries.items()]

    @app.post("/api/gravacoes/{action}")
    async def recording(action: str, request: Request, response: Response):
        nonlocal job
        data = await read_form(request)
        key = data.get("id") if isinstance(data, dict) else None
        if not isinstance(key, str):
            raise HTTPException(400, "Selecione uma gravação.")
        response.headers["Cache-Control"] = "no-store"
        if action == "recuperar":
            if key not in entries:
                raise HTTPException(404, "Atualize a busca para selecionar o arquivo.")
            if lock.locked() or (job and not job["task"].done()):
                raise HTTPException(409, "Já existe uma transferência em andamento.")
            if job:
                job["expiry"].cancel()
            token = secrets.token_hex(16)
            job = {"id": token, "estado": "recebendo", "bytes": 0, "mensagem": ""}
            job["total"] = entries[key].size
            job["expiry"] = asyncio.get_running_loop().call_later(1810, expire, token)
            job["task"] = asyncio.create_task(transfer(primary.config, entries[key], job))
            return {"id": token}
        if not job or job["id"] != key:
            raise HTTPException(404, "Transferência expirada. Selecione o arquivo novamente.")
        if action == "cancelar":
            job["expiry"].cancel()
            task = job["task"]
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            if job and job["id"] == key:
                job["expiry"].cancel()
                job = None
            return {"estado": "cancelado"}
        media = job.get("video", job.get("mp4", b""))
        if action == "status":
            status = {field: job[field] for field in ("estado", "bytes", "mensagem", "total")}
            elapsed = time.monotonic() - job["start"] if "start" in job else 0
            status["velocidade"] = round(job["bytes"] / elapsed) if elapsed >= 0.5 else 0
            status["disponivel"] = len(media)
            return status
        if action == "trecho" and job["estado"] != "erro":
            offset = data.get("offset")
            if type(offset) is not int or not 0 <= offset < len(media):
                raise HTTPException(416, "Trecho indisponível.")
            return Response(bytes(media[offset:offset + 4 * 1024 * 1024]),
                            media_type="video/mp4", headers={"Cache-Control": "no-store"})
        if action == "video" and job["estado"] == "pronto":
            return Response(job["video"], media_type="video/mp4", headers={"Cache-Control": "no-store"})
        raise HTTPException(400, "Vídeo indisponível.")

    return clear
