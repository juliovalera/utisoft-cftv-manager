import asyncio
import secrets
import time
from collections import OrderedDict
from contextlib import suppress

from .config import FFMPEG_OPTIONS, Config, DomainError, HOST, PORT
from .realtime import Broadcast


def command(config: Config, token: str):
    # O muxer publica segmentos por HTTP local, sem criar arquivos.
    destination = f"http://{HOST}:{PORT}/entrada/{token}"
    codec = ["-c:v", "copy"]
    if not config.url.endswith("&stream=0.sdp?real_stream"):
        # Mantém a conversão para fontes manuais com codec desconhecido.
        codec = ["-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency",
                 "-pix_fmt", "yuv420p", "-force_key_frames", "expr:gte(t,n_forced*2)"]
    realtime = []
    if codec == ["-c:v", "copy"]:
        realtime = [
            "-map", "0:v:0", "-an", "-c:v", "copy",
            "-movflags", "empty_moov+default_base_moof+frag_every_frame",
            "-flush_packets", "1", "-f", "mp4", "pipe:1",
        ]
    return [
        config.ffmpeg, "-nostdin", "-loglevel", "error",
        "-rtsp_transport", "tcp", "-timeout", "8000000",
        "-fflags", "+genpts", "-analyzeduration", "500000", "-probesize", "262144",
        "-i", config.url, *realtime, "-map", "0:v:0", "-an",
        *codec,
        "-f", "hls", "-hls_time", "2", "-hls_list_size", "5",
        "-hls_flags", "omit_endlist", "-method", "PUT",
        "-hls_segment_filename", destination + "/%d.ts", destination + "/live.m3u8",
    ]


class Stream:
    def __init__(self, config: Config):
        self.config = config
        self.broadcast = Broadcast()
        self.reader = None
        self.process = None
        self.token = ""
        self.state = "aguardando"
        self.segments = OrderedDict()
        self.playlist = None
        self.lock = asyncio.Lock()
        self.generation = 0
        self.retry_at = 0.0
        self.delay = 3
        self.viewer = self.updated = 0.0
        self.idle = 20
        self.viewers = set()

    async def watch(self, retry=False, idle=20):
        async with self.lock:
            self.idle = idle
            self.viewer = time.monotonic()
            automatic = self.state in ("offline", "erro") and self.viewer >= self.retry_at
            if self.process or (self.state != "aguardando" and not retry and not automatic):
                return self.state
            if not self.config.url:
                self.state = "pendente"
            elif not self.config.valid():
                self.state = "invalida"
            else:
                self.token = secrets.token_hex(24)
                self.updated = self.viewer
                try:
                    args = command(await self.config.resolved(), self.token)
                    output = asyncio.subprocess.PIPE if "pipe:1" in args else asyncio.subprocess.DEVNULL
                    self.process = await asyncio.create_subprocess_exec(
                        *args, stdout=output, stderr=asyncio.subprocess.DEVNULL, **FFMPEG_OPTIONS,
                    )
                    if output == asyncio.subprocess.PIPE:
                        self.reader = asyncio.create_task(self.broadcast.read(self.process.stdout))
                    self.generation += 1
                    self.state = "conectando"
                except DomainError:
                    await self.stop("offline")
                except (OSError, ValueError):
                    await self.stop("erro")
            return self.state

    def publish(self, name, data):
        if name == "live.m3u8":
            self.playlist = data
            self.updated = time.monotonic()
            self.delay = 3
            self.state = "online"
        else:
            self.segments[name] = data
            if len(self.segments) > 8:
                self.segments.popitem(last=False)

    async def stop(self, state="aguardando"):
        self.token = ""
        self.playlist = None
        self.segments.clear()
        self.state = state
        if state in ("offline", "erro"):
            self.retry_at = time.monotonic() + self.delay
            self.delay = min(60, self.delay * 2)
        else:
            self.delay = 3
        if self.process:
            if self.process.returncode is None:
                with suppress(ProcessLookupError):
                    self.process.kill()
            await self.process.wait()
            if self.reader:
                await asyncio.gather(self.reader, return_exceptions=True)
                self.reader = None
            self.broadcast.close()
            self.process = None

    def release(self, viewer):
        self.viewers.discard(viewer)
        if not self.viewers:
            self.viewer = time.monotonic()

    async def check(self):
        async with self.lock:
            now = time.monotonic()
            if not self.viewers and now - self.viewer > self.idle and self.state != "aguardando":
                await self.stop()
            elif self.process and (self.process.returncode is not None or now - self.updated > 18):
                await self.stop("offline")
            reconnect = bool(self.viewers) and self.state in ("erro", "offline") and now >= self.retry_at
        if reconnect:
            await self.watch(idle=self.idle)

    async def monitor(self):
        while True:
            await asyncio.sleep(1)
            await self.check()
