import asyncio
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi import HTTPException

from app.archive import interval
from app.config import Config
from app.dvrip import Client, Frames, Recording
from app.main import create_app

PERIOD = dict(camera="1", inicio="2026-12-21 05:18:00", fim="2026-12-21 05:18:59")


@pytest.mark.parametrize("channel", [1, 2, 4, 8, 9, 16, 32])
def test_recording_channels(channel):
    assert interval(PERIOD | {"camera": str(channel)})[0] == channel


@pytest.mark.parametrize("change", [
    {"camera": "33"}, {"camera": 1.5}, {"inicio": "inválido"},
    {"fim": "2026-12-22 00:00:00"}, {"fim": PERIOD["inicio"]},
])
def test_period(change):
    with pytest.raises(HTTPException):
        interval(PERIOD | change)


def test_split_frames():
    frames = Frames()
    data = (b"\x00\x00\x01\xfc\x02\x0c" + bytes(6) +
            (3).to_bytes(4, "little") + b"abc" +
            b"\x00\x00\x01\xfd" + (2).to_bytes(4, "little") + b"de")
    assert [frame for b in data for frame in frames.feed(bytes([b]))] == [b"abc", b"de"]
    assert frames.fps == 12


def test_pagination():
    client = Client(None, None)
    row = dict(BeginTime=PERIOD["inicio"], EndTime="2026-12-21 05:18:40", FileName="one")
    second = dict(BeginTime=row["EndTime"], EndTime=PERIOD["fim"], FileName="two")
    client.query = AsyncMock(side_effect=[
        {"Ret": 100, "OPFileQuery": [row]*64},
        {"Ret": 100, "OPFileQuery": [row, second]},
    ])
    results = asyncio.run(client.files(*interval(PERIOD)))
    assert [r.filename for r in results] == ["one", "two"]
    client.query.assert_awaited_with(1, row["EndTime"], PERIOD["fim"])
    client.query = AsyncMock(return_value={"Ret":119})
    assert asyncio.run(client.files(*interval(PERIOD))) == []


def test_transfer_stop():
    async def run():
        client = Client(None, None)
        client.playback = AsyncMock()
        client.response = AsyncMock(return_value={"Ret":100})
        client.packet = AsyncMock(side_effect=[(1426, b"part"), TimeoutError()])
        item = Recording(*interval(PERIOD), "file")
        with pytest.raises(TimeoutError):
            async for _ in client.download(item):
                pass
        client.playback.assert_awaited_with(item, "DownloadStop")
    asyncio.run(run())


def test_recover():
    @asynccontextmanager
    async def fake_session(config):
        client = AsyncMock()
        client.files.return_value = [Recording(*interval(PERIOD), "/private/[M].h264")]
        yield client

    async def check():
        app = create_app(Config())
        transport = httpx.ASGITransport(app=app)
        url = "http://127.0.0.1:8787"
        async with httpx.AsyncClient(transport=transport, base_url=url+"/api/gravacoes/") as client:
            assert (await client.post("buscar", json=PERIOD)).status_code == 403
            client.headers.update({"Origin":url, "X-Painel":"1"})
            records = await client.post("buscar", json=PERIOD)
            assert "private" not in records.text
            assert records.json()[0]["tipo"] == "Movimento"
            assert (await client.post("recuperar", json={"id":"forged"})).status_code == 404
            with patch("app.archive.time") as clock:
                clock.monotonic.return_value = float("inf")
                task = (await client.post("recuperar", json={"id":records.json()[0]["id"]})).json()
                await asyncio.sleep(0)
                assert (await client.post("status", json=task)).json()["estado"] == "pronto"
                assert (await client.post("video", json=task)).content == b"mp4"
                await client.post("cancelar", json=task)
                assert (await client.post("video", json=task)).status_code == 404
    with patch("app.archive.connect", fake_session), patch("app.archive.convert", return_value=b"mp4"):
        asyncio.run(check())


def test_size_estimate():
    from app.dvrip import file_size
    assert file_size("0x000004B7") == 1235968
    assert file_size(123) == 123 * 1024
    assert file_size(None) == file_size("inválido") == file_size("-5") == 0


def test_progressive_access():
    @asynccontextmanager
    async def fake_session(config):
        client = AsyncMock()
        client.files.return_value = [Recording(*interval(PERIOD), "file", 1024)]
        yield client

    async def check():
        started = asyncio.Event()
        finish = asyncio.Event()

        async def delayed(config, item, progress):
            progress.update(mp4=bytearray(b"parte"), bytes=512, start=8)
            started.set()
            await finish.wait()
            return b"parte final"

        app = create_app(Config())
        url = "http://127.0.0.1:8787"
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url=url+"/api/gravacoes/") as client:
            client.headers.update({"Origin":url, "X-Painel":"1"})
            with patch("app.archive.time") as clock, patch("app.archive.convert", delayed):
                clock.monotonic.return_value = 1
                rows = (await client.post("buscar", json=PERIOD)).json()
                clock.monotonic.return_value = 10
                job = (await client.post("recuperar", json={"id":rows[0]["id"]})).json()
                await asyncio.wait_for(started.wait(), 1)
                status = (await client.post("status", json=job)).json()
                assert status["estado"] == "recebendo"
                assert status["velocidade"] == 256
                assert status["total"] == 1024
                assert status["disponivel"] == 5
                assert (await client.post("video", json=job)).status_code == 400
                for invalid in [-1, 5, None, True, "0"]:
                    assert (await client.post("trecho", json=job | {"offset":invalid})).status_code == 416
                part = await client.post("trecho", json=job | {"offset":0})
                assert part.content == b"parte"
                assert part.headers["cache-control"] == "no-store"
                finish.set()
                await asyncio.sleep(0)
                tail = await client.post("trecho", json=job | {"offset":5})
                assert part.content + tail.content == (await client.post("video", json=job)).content
                await client.post("cancelar", json=job)
                assert (await client.post("trecho", json=job | {"offset":0})).status_code == 404

    with patch("app.archive.connect", fake_session):
        asyncio.run(check())
