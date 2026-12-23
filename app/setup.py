import asyncio
from contextlib import suppress
from ipaddress import IPv4Address
from urllib.parse import quote

from .config import FFMPEG_OPTIONS, Config, DEFAULT_DVRIP, NETWORKS, is_domain, parse_port

def candidate(data, ffmpeg, default_dvrip=DEFAULT_DVRIP):
    if not isinstance(data, dict):
        raise ValueError
    ip, port, user, password, path = (
        data.get(key) for key in ("ip", "port", "user", "password", "path")
    )
    if not all(isinstance(v, str) and len(v) <= 1024 and v.isprintable()
               for v in (ip, port, user, password, path) if v != ""):
        raise ValueError
    connection = data.get("connection", "local")
    if connection == "ddns":
        host = ip.strip().lower().removesuffix(".")
        if not is_domain(host):
            raise ValueError
    elif connection == "local":
        host = IPv4Address(ip)
        if not any(host in network for network in NETWORKS):
            raise ValueError
    else:
        raise ValueError
    port = parse_port(port)
    dvrip = parse_port(data.get("dvrip", str(default_dvrip)))
    if not user.strip():
        raise ValueError
    login = quote(user, safe="")
    secret = quote(password, safe="")
    if path == "xm":
        # Hipótese para teste explícito. Só é persistida após confirmação da imagem.
        path = f"/user={login}&password={secret}&channel=1&stream=0.sdp?real_stream"
    elif not path.startswith("/") or any(c in path for c in "#\\' "):
        raise ValueError
    return Config(f"rtsp://{login}:{secret}@{host}:{port}{path}", ffmpeg, dvrip)


async def preview(config):
    config = await config.resolved()
    process = await asyncio.create_subprocess_exec(
        config.ffmpeg, "-nostdin", "-loglevel", "error", "-rtsp_transport", "tcp",
        "-timeout", "8000000", "-i", config.url, "-map", "0:v:0", "-an",
        "-frames:v", "1", "-vf", "scale=640:-2", "-c:v", "mjpeg",
        "-f", "image2pipe", "pipe:1",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, **FFMPEG_OPTIONS,
    )
    try:
        frame, _ = await asyncio.wait_for(process.communicate(), timeout=15)
        if process.returncode or not frame.startswith(b"\xff\xd8"):
            raise ValueError
        return frame
    finally:
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
            await process.communicate()
