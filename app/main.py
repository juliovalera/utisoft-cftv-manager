import asyncio
import re
import secrets
from base64 import b64encode

from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response, WebSocket
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import Config, DomainError, HOST, PORT, ROOT, MAX_CHANNELS
from .stream import Stream
from .setup import candidate, preview
from .archive import install_archive
from .version import update_version

STATIC = ROOT / "app" / "static"


def parse_channels(value):
    # Painéis antigos enviam dígitos juntos. Na lista nova, c12 identifica só a CAM12.
    if re.fullmatch("[1-8]{1,8}", value):
        return tuple(map(int, value))
    if len(value) > MAX_CHANNELS * 3 or not re.fullmatch(r"c[1-9][0-9]?(?:,[1-9][0-9]?)*", value):
        return ()
    numbers = tuple(map(int, value[1:].split(",")))
    if max(numbers) > MAX_CHANNELS or len(set(numbers)) != len(numbers):
        return ()
    return numbers


def create_app(config=None, env_path=ROOT / ".env"):
    source = config or Config.load(env_path)
    streams = {n: Stream(source.channel(n)) for n in range(1, MAX_CHANNELS + 1)}
    primary = streams[1]
    configuring = asyncio.Lock()
    testing = asyncio.Lock()
    pending = None

    @asynccontextmanager
    async def lifespan(app):
        tasks = [asyncio.create_task(item.monitor()) for item in streams.values()]
        try:
            yield
        finally:
            await clear_archive()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await asyncio.gather(*(item.stop() for item in streams.values()))

    app = FastAPI(title="Utisoft CFTV Manager", version=update_version(), lifespan=lifespan, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST])
    app.mount("/static", StaticFiles(directory=STATIC))

    @app.get("/api/saude")
    async def health():
        return Response("utisoft-cftv-manager", media_type="text/plain",
                        headers={"Cache-Control": "no-store"})

    @app.get("/sw.js")
    async def worker():
        return Response((STATIC / "sw.js").read_bytes(), media_type="text/javascript",
                        headers={"Cache-Control": "no-cache"})

    @app.get("/")
    async def index():
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        help_text = (STATIC / "help.html").read_text(encoding="utf-8")
        app.version = update_version()
        html = html.replace("{{HELP}}", help_text).replace("{{VERSION}}", app.version)
        return HTMLResponse(html, headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": f"default-src 'self'; connect-src 'self' ws://{HOST}:{PORT}; img-src 'self' data:; media-src 'self' blob:; worker-src 'self' blob:; frame-ancestors 'none'"
        })

    @app.post("/api/cam01")
    async def status(request: Request, retry: bool = False):
        if request.headers.get("X-Painel") != "1":
            raise HTTPException(403)
        return {"estado": await primary.watch(retry)}

    @app.post("/api/cameras")
    async def cameras(request: Request, canais: str = "12345678", retry: int = 0, inatividade: int = 20):
        if request.headers.get("X-Painel") != "1":
            raise HTTPException(403)
        numbers = parse_channels(canais)
        if inatividade not in (10, 20, 60, 120) or not numbers:
            raise HTTPException(400)
        selected = {n: streams[n] for n in numbers}
        async with configuring:
            await asyncio.gather(*(item.watch(n == retry, idle=inatividade) for n, item in selected.items()))
            return {n: {"estado": item.state, "versao": item.generation,
                        "rapido": bool(item.broadcast.init)}
                    for n, item in selected.items()}

    @app.websocket("/presenca/{channels}")
    async def presence(socket: WebSocket, channels: str):
        numbers = parse_channels(channels)
        if socket.headers.get("origin") != f"http://{HOST}:{PORT}" or not numbers:
            await socket.close(code=1008)
            return
        await socket.accept()
        selected = {streams[n] for n in numbers}
        for item in selected:
            item.viewers.add(socket)
        try:
            # A presença só mantém sessões iniciadas pelo painel. Não recebe vídeo.
            event = await socket.receive()
            if event["type"] != "websocket.disconnect":
                await socket.close(code=1008)
        finally:
            for item in selected:
                item.release(socket)

    @app.websocket("/ao-vivo/{channel}")
    async def realtime(socket: WebSocket, channel: int):
        if channel not in streams:
            await socket.close(code=1008)
            return
        await streams[channel].broadcast.serve(socket)

    async def read_form(request):
        if (request.headers.get("X-Painel") != "1"
                or request.headers.get("origin") != f"http://{HOST}:{PORT}"
                or request.headers.get("content-type") != "application/json"):
            raise HTTPException(403)
        if int(request.headers.get("content-length", 0)) > 8192:
            raise HTTPException(413)
        try:
            return await request.json()
        except ValueError:
            raise HTTPException(400, "Dados inválidos.") from None

    clear_archive = install_archive(app, primary, read_form)

    @app.post("/api/dvr/configuracao")
    async def settings(request: Request, response: Response):
        await read_form(request)
        response.headers["Cache-Control"] = "no-store"
        return primary.config.form_values()

    @app.post("/api/dvr/testar")
    async def test_connection(request: Request, response: Response):
        nonlocal pending
        data = await read_form(request)
        try:
            proposed = candidate(data, primary.config.ffmpeg, primary.config.dvrip_port)
        except ValueError:
            raise HTTPException(400, "Confira o tipo de conexão, o endereço, as portas, o usuário e o caminho.") from None
        if testing.locked():
            raise HTTPException(409, "Já existe um teste em andamento.")
        async with testing:
            pending = None
            try:
                frame = await preview(proposed)
            except DomainError as error:
                raise HTTPException(422, str(error)) from None
            except (TimeoutError, ValueError):
                raise HTTPException(422, "Sem imagem. Confira endereço, porta, credenciais e caminho RTSP.") from None
            except OSError:
                raise HTTPException(503, "Falha ao executar o FFmpeg.") from None
            ticket = secrets.token_hex(24)
            pending = (ticket, proposed)
            asyncio.get_running_loop().call_later(180, expire, ticket)
            response.headers["Cache-Control"] = "no-store"
            return {"teste": ticket, "imagem": b64encode(frame).decode("ascii")}

    def expire(ticket):
        nonlocal pending
        if pending and pending[0] == ticket:
            pending = None

    @app.post("/api/dvr/salvar")
    async def save(request: Request):
        nonlocal pending
        data = await read_form(request)
        async with configuring:
            if not pending or data != {"teste": pending[0]}:
                raise HTTPException(409, "Teste a conexão novamente para confirmar a imagem.")
            proposed = pending[1]
            try:
                proposed.save(env_path)
            except (OSError, UnicodeError):
                raise HTTPException(500, "Falha ao gravar o arquivo .env.") from None
            pending = None
            await clear_archive()
            for n, item in streams.items():
                async with item.lock:
                    await item.stop()
                    item.config = proposed.channel(n)
        return {"estado": await primary.watch()}

    @app.put("/entrada/{token}/{name}")
    async def receive(token: str, name: str, request: Request):
        stream = next((item for item in streams.values() if item.token == token), None)
        if stream is None or not re.fullmatch(r"live\.m3u8|[0-9]+\.ts", name):
            raise HTTPException(404)
        data = bytearray()
        async for block in request.stream():
            if len(data) + len(block) > 16 * 1024 * 1024:
                raise HTTPException(413)
            data.extend(block)
        if token != stream.token:
            raise HTTPException(404)
        stream.publish(name, bytes(data))
        return Response(status_code=204)

    @app.get("/hls/{name}")
    @app.get("/hls/{channel}/{name}")
    async def video(name: str, channel: int = 1):
        stream = streams.get(channel)
        if stream is None:
            raise HTTPException(404)
        playlist = name == "live.m3u8"
        data = stream.playlist if playlist else stream.segments.get(name)
        if not data:
            raise HTTPException(404)
        return Response(data, media_type="application/vnd.apple.mpegurl" if playlist else "video/mp2t",
                        headers={"Cache-Control": "no-store"})

    return app


def main():
    uvicorn.run(create_app(), host=HOST, port=PORT, access_log=False, proxy_headers=False)


if __name__ == "__main__":
    main()
