import asyncio
import re
import socket
import subprocess
from dataclasses import dataclass, field, replace
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
from shutil import which
from urllib.parse import urlsplit

from dotenv import dotenv_values
from dotenv.main import rewrite
from dotenv.parser import parse_stream

ROOT = Path(__file__).resolve().parent.parent
FFMPEG_OPTIONS = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
HOST = "127.0.0.1"
PORT = 8787
DEFAULT_DVRIP = 34567
MAX_CHANNELS = 32


NETWORKS = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


class DomainError(ValueError):
    pass


def is_domain(host):
    labels = host.split(".")
    return (len(host) <= 253 and len(labels) >= 2 and labels[-1].isalpha()
            and labels[-1] != "localhost" and all(LABEL.fullmatch(s) for s in labels))


def parse_port(value):
    if not isinstance(value, str) or not value.isdecimal() or not 1 <= int(value) <= 65535:
        raise ValueError("Porta inválida")
    return int(value)


@dataclass(frozen=True)
class Config:
    url: str = field(default="", repr=False)
    ffmpeg: str = "ffmpeg"
    dvrip_port: int = DEFAULT_DVRIP

    @classmethod
    def load(cls, path=ROOT / ".env"):
        values = dotenv_values(path, interpolate=False)
        try:
            port = parse_port(values.get("DVRIP_PORT") or str(DEFAULT_DVRIP))
        except ValueError:
            port = 0  # Permite corrigir o campo sem interromper o vídeo ao vivo.
        binary = values.get("FFMPEG_BIN") or "ffmpeg"
        bundled = ROOT / "runtime/ffmpeg.exe"
        if binary == "ffmpeg" and bundled.is_file():
            binary = str(bundled)
        if binary == "ffmpeg" and not which(binary):
            try:
                from imageio_ffmpeg import get_ffmpeg_exe
                binary = get_ffmpeg_exe()
            except (ImportError, RuntimeError):
                pass  # O instalador pode obter o binário local na próxima etapa.
        return cls(values.get("CAM01_RTSP_URL") or "", binary, port)

    def form_values(self):
        # A URL pode conter credenciais tanto na autoridade quanto no caminho.
        url = urlsplit(self.url) if self.valid() else None
        host = url.hostname if url else ""
        values = {"ip": host, "port": (url.port if url else None) or 554,
                  "dvrip": self.dvrip_port or ""}
        if is_domain(host):
            values["connection"] = "ddns"
        return values

    async def resolved(self):
        # O domínio permanece no .env. Use apenas o IPv4 validado nesta conexão.
        url = urlsplit(self.url)
        host = url.hostname
        if not host or not is_domain(host):
            return self
        try:
            addresses = await asyncio.wait_for(
                asyncio.get_running_loop().getaddrinfo(
                    host + ".", None, family=socket.AF_INET, type=socket.SOCK_STREAM
                ), 4
            )
        except (OSError, UnicodeError):
            raise DomainError("Não foi possível resolver o domínio DDNS. Confira o nome e a rede.") from None
        for entry in addresses:
            ip = IPv4Address(entry[4][0])
            if ((ip.is_global and not ip.is_multicast and not ip.is_reserved)
                    or any(ip in network for network in NETWORKS)):
                userinfo, sep, _ = url.netloc.rpartition("@")
                port = f":{url.port}" if url.port else ""
                authority = f"{userinfo}{sep}{ip}{port}"
                return replace(self, url=url._replace(netloc=authority).geturl())
        raise DomainError("O domínio DDNS não retornou um IPv4 permitido para o DVR.")

    def save(self, path):
        # Grava os dois campos juntos, preservando outras opções e comentários.
        values = {"CAM01_RTSP_URL": self.url, "DVRIP_PORT": str(self.dvrip_port)}
        with rewrite(path, encoding="utf-8") as (source, target):
            last = ""
            for binding in parse_stream(source):
                if binding.key not in values:
                    last = binding.original.string
                    target.write(last)
            if last and not last.endswith("\n"):
                target.write("\n")
            for key, value in values.items():
                escaped = value.replace("\\", "\\\\").replace("'", "\\'")
                target.write(f"{key}='{escaped}'\n")

    def valid(self):
        try:
            parts = urlsplit(self.url)
            return bool(parts.scheme == "rtsp" and parts.hostname
                        and (parts.port is None or parts.port > 0)
                        and not parts.fragment and not any(c.isspace() for c in self.url))
        except ValueError:
            return False

    def channel(self, number: int):
        if not 1 <= number <= MAX_CHANNELS:
            raise ValueError("Canal inválido")
        if number == 1:
            return self
        suffix = "&channel=1&stream=0.sdp?real_stream"
        if not self.url.endswith(suffix):
            return Config("", self.ffmpeg, self.dvrip_port)
        return Config(self.url.removesuffix(suffix) +
                      f"&channel={number}&stream=0.sdp?real_stream", self.ffmpeg, self.dvrip_port)
