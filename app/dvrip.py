"""Leitura do índice e de arquivos existentes no DVR Luxvision."""
import asyncio
import hashlib
import json
import re
import struct
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import unquote, urlsplit

from .config import DomainError

HEADER = struct.Struct("<BB2xII2xHI")
STAMP = "%Y-%m-%d %H:%M:%S"


class DVRFailure(Exception):
    pass


@dataclass(frozen=True)
class Recording:
    channel: int
    begin: str
    end: str
    filename: str = field(repr=False)
    size: int = 0


def file_size(value):
    # Este modelo expressa FileLength em KiB, geralmente em hexadecimal.
    try:
        count = int(str(value), 0)
    except ValueError:
        return 0
    return count * 1024 if 0 < count < 2**32 else 0


def login_value(password):
    # Formato de autenticação exigido pelo gravador.
    digest = hashlib.md5(password.encode(), usedforsecurity=False).digest()
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    return "".join(alphabet[(a + b) % 62] for a, b in zip(digest[::2], digest[1::2]))


@asynccontextmanager
async def connect(config):
    if not config.valid():
        raise DVRFailure("Configure o DVR antes de buscar gravações.")
    if not config.dvrip_port:
        raise DVRFailure("Corrija a porta DVRIP em Configurar DVR.")
    try:
        url = urlsplit((await config.resolved()).url)
    except DomainError as error:
        raise DVRFailure(str(error)) from None
    reader, writer = await asyncio.wait_for(asyncio.open_connection(url.hostname, config.dvrip_port), 8)
    try:
        client = Client(reader, writer)
        await client.send(1000, {
            "EncryptType": "MD5", "LoginType": "DVRIP-Web",
            "UserName": unquote(url.username or ""),
            "PassWord": login_value(unquote(url.password or "")),
        })
        reply = await client.response()
        if str(reply.get("Ret")) != "100":
            raise DVRFailure("O DVR recusou o acesso. Confira as credenciais e permissões.")
        client.session = int(reply["SessionID"], 16)
        yield client
    finally:
        writer.close()
        with suppress(OSError, TimeoutError):
            await asyncio.wait_for(writer.wait_closed(), 2)


class Client:
    def __init__(self, reader, writer):
        self.reader = reader
        self.writer = writer
        self.session = self.sequence = 0

    async def send(self, code, payload):
        body = json.dumps(payload).encode() + b"\n\0"
        self.writer.write(HEADER.pack(255, 0, self.session, self.sequence, code, len(body)) + body)
        self.sequence += 1
        await asyncio.wait_for(self.writer.drain(), 5)

    async def operation(self, code, name, values):
        await self.send(code, {"Name": name, "SessionID": f"0x{self.session:08X}", name: values})

    async def packet(self, timeout=15):
        async with asyncio.timeout(timeout):
            data = await self.reader.readexactly(HEADER.size)
            marker, _, _, _, code, size = HEADER.unpack(data)
            if marker != 255 or size > 16 * 1024 * 1024:
                raise DVRFailure("Pacote inválido do DVR.")
            return code, await self.reader.readexactly(size)

    async def response(self):
        _, body = await self.packet()
        result = json.loads(body.rstrip(b"\n\r\0"))
        if not isinstance(result, dict):
            raise DVRFailure("Resposta inesperada do DVR.")
        return result

    async def query(self, channel, begin, end):
        await self.operation(1440, "OPFileQuery", {
            "BeginTime": begin, "EndTime": end, "Channel": channel - 1,
            "DriverTypeMask": "0x0000FFFF", "Event": "*",
            "StreamType": "0x00000000", "Type": "h264",
        })
        return await self.response()

    async def playback(self, recording, action):
        params = {"PlayMode": "ByName", "FileName": recording.filename,
                  "StreamType": 0, "Value": 0, "TransMode": "TCP"}
        if action == "DownloadStop":
            params["Channel"] = recording.channel - 1
        await self.operation(1424 if action == "Claim" else 1420, "OPPlayBack", {
            "Action": action, "Parameter": params,
            "StartTime": recording.begin, "EndTime": recording.end,
        })

    async def files(self, channel, begin, end):
        cursor = begin
        found = {}
        for _ in range(64):
            reply = await self.query(channel, cursor, end)
            if str(reply.get("Ret")) == "119":
                break
            rows = reply.get("OPFileQuery")
            if str(reply.get("Ret")) != "100" or not isinstance(rows, list):
                raise DVRFailure("O DVR recusou a consulta de gravações.")
            for row in rows:
                start, finish = row["BeginTime"], row["EndTime"]
                datetime.strptime(start, STAMP)
                datetime.strptime(finish, STAMP)
                name = row["FileName"]
                if name and start <= end and finish > begin and finish > start:
                    found[name] = Recording(channel, start, finish, name, file_size(row.get("FileLength")))
            if len(rows) < 64:
                break
            last = max(row["EndTime"] for row in rows)
            if last >= end:
                break
            if last <= cursor:
                raise DVRFailure("O índice não avançou. Selecione um intervalo menor.")
            cursor = last
        else:
            raise DVRFailure("Muitos arquivos. Selecione um intervalo menor.")
        return sorted(found.values(), key=lambda row: row.begin)

    async def download(self, recording):
        await self.playback(recording, "Claim")
        if str((await self.response()).get("Ret")) != "100":
            raise DVRFailure("O DVR recusou a leitura deste arquivo.")
        await self.playback(recording, "DownloadStart")
        try:
            while True:
                code, data = await self.packet(120)
                if code != 1426:
                    raise DVRFailure("Transferência interrompida pelo DVR.")
                if not data:
                    return
                yield data
        finally:
            with suppress(OSError, TimeoutError):
                await self.playback(recording, "DownloadStop")


class Frames:
    """Separa os quadros H.264 dos cabeçalhos FC/FD, inclusive entre pacotes."""
    def __init__(self):
        self.buffer = bytearray()
        self.fps = None

    def feed(self, data):
        buf = self.buffer
        buf.extend(data)
        while True:
            match = re.search(rb"\x00\x00\x01[\xfc\xfd]", buf)
            if not match:
                del buf[:-3]
                return
            del buf[:match.start()]
            header = 16 if buf[3] == 252 else 8
            if len(buf) < header:
                return
            size = int.from_bytes(buf[header-4:header], "little")
            if not 0 < size <= 16 * 1024 * 1024:
                raise DVRFailure("Quadro de vídeo inválido.")
            if len(buf) < header + size:
                return
            if header == 16 and self.fps is None:
                self.fps = buf[5] if 1 <= buf[5] <= 60 else 12
            if self.fps:
                yield buf[header:header+size]
            del buf[:header+size]
