"""Distribuição local de MP4 fragmentado, com filas independentes por espectador."""
import asyncio
from contextlib import suppress

from fastapi import WebSocket, WebSocketDisconnect

from .config import HOST, PORT


class Broadcast:
    def __init__(self):
        self.init = b""
        self.clients = set()

    def close(self):
        self.init = b""
        for queue in self.clients:
            while not queue.empty():
                queue.get_nowait()
            queue.put_nowait(None)
        self.clients.clear()

    def publish(self, fragment):
        # Uma aba lenta não pode bloquear o FFmpeg nem as demais abas.
        for queue in tuple(self.clients):
            if queue.full():
                self.clients.discard(queue)
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait(None)
            else:
                queue.put_nowait(fragment)

    async def read(self, reader):
        # FFmpeg produz ftyp + moov e, depois, um par moof/mdat por quadro.
        prefix = b""
        try:
            while True:
                header = await reader.readexactly(8)
                size = int.from_bytes(header[:4], "big")
                if not 8 <= size <= 16 * 1024 * 1024:
                    break
                box = header + await reader.readexactly(size - 8)
                kind = header[4:]
                if kind in (b"ftyp", b"moof"):
                    prefix = box
                elif kind == b"moov":
                    self.init = prefix + box
                    prefix = b""
                elif kind == b"mdat" and self.init and prefix:
                    self.publish(prefix + box)
                    prefix = b""
        except (asyncio.IncompleteReadError, OSError):
            pass
        finally:
            self.close()
        # Se o formato mudar, continue drenando o pipe para preservar o HLS.
        while await reader.read(65536):
            pass

    async def serve(self, socket: WebSocket):
        if socket.headers.get("origin") != f"http://{HOST}:{PORT}" or not self.init:
            await socket.close(code=1008)
            return
        queue = asyncio.Queue(maxsize=24)
        self.clients.add(queue)
        initial = self.init
        try:
            await socket.accept()
            await socket.send_bytes(initial)
            while True:
                fragment = await asyncio.wait_for(queue.get(), 6)
                if fragment is None:
                    break
                await asyncio.wait_for(socket.send_bytes(fragment), 2)
        except (WebSocketDisconnect, OSError, TimeoutError):
            pass
        finally:
            self.clients.discard(queue)
            with suppress(WebSocketDisconnect, OSError, RuntimeError):
                await socket.close()
