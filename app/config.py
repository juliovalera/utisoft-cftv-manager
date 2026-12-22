from dataclasses import dataclass, field
from pathlib import Path
from shutil import which
from urllib.parse import urlsplit

from dotenv import dotenv_values
from dotenv.main import rewrite
from dotenv.parser import parse_stream

ROOT = Path(__file__).resolve().parent.parent
HOST = "127.0.0.1"
PORT = 8787
DEFAULT_DVRIP = 34567
MAX_CHANNELS = 32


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
        return {"ip": url.hostname if url else "", "port": (url.port if url else None) or 554,
                "dvrip": self.dvrip_port or ""}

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
