import asyncio
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.config import Config, HOST, PORT
from app.main import create_app
from app.stream import Stream, command


def test_panel():
    async def check():
        transport = httpx.ASGITransport(app=create_app(Config()))
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8787") as client:
            assert "Utisoft CFTV Manager" in (await client.get("/")).text
            assert (await client.get("/api/saude")).text == "utisoft-cftv-manager"
            assert (await client.get("/.env")).status_code == 404
            assert (await client.get("/hls/live.m3u8")).status_code == 404
            assert (await client.put("/entrada/falso/live.m3u8")).status_code == 404
            assert (await client.post("/api/cam01")).status_code == 403
            client.headers["X-Painel"] = "1"
            assert (await client.post("/api/cam01")).json() == {"estado": "pendente"}
            assert (await client.post("/api/cam02")).status_code == 404
            assert (await client.get("/", headers={"Host": "example.org"})).status_code == 400
    asyncio.run(check())


@pytest.mark.parametrize("url", ["http://host", "rtsp://", "rtsp://host:70000", "rtsp://a b"])
def test_invalid(url):
    assert asyncio.run(Stream(Config(url)).watch()) == "invalida"


def test_command():
    config = Config("rtsp://host:554/path?x=1&y=2")
    assert config.url not in repr(config)
    cmd = command(config, "token")
    assert cmd[cmd.index("-i") + 1] == config.url
    assert (HOST, PORT) == ("127.0.0.1", 8787)
    assert cmd[-1] == "http://127.0.0.1:8787/entrada/token/live.m3u8"


def test_buffer():
    stream = Stream(Config())
    for i in range(12):
        stream.publish(f"{i}.ts", b"video")
    assert len(stream.segments) == 8
    assert "0.ts" not in stream.segments
    stream.publish("live.m3u8", b"#EXTM3U")
    assert stream.state == "online"
    asyncio.run(stream.stop())
    assert not stream.segments and not stream.playlist


def test_process():
    async def check():
        stream = Stream(Config("rtsp://host"))
        with patch("asyncio.create_subprocess_exec", side_effect=FileNotFoundError):
            assert await stream.watch() == "erro"
        process = AsyncMock(returncode=None)
        process.kill = lambda: None
        with patch("asyncio.create_subprocess_exec", return_value=process) as spawn:
            assert await stream.watch(True) == "conectando"
            await stream.watch()
            spawn.assert_awaited_once()
            process.returncode = 1
            monitor = asyncio.create_task(stream.monitor())
            await asyncio.sleep(1.2)
            monitor.cancel()
            assert stream.state == "offline"
            assert not stream.token
    asyncio.run(check())


def test_channels():
    source = Config("rtsp://host/user=u&channel=1&stream=0.sdp?real_stream")
    for n in range(1, 33):
        config = source.channel(n)
        assert f"&channel={n}&" in config.url
        assert "copy" in command(config, "token")
    assert not Config("rtsp://host/manual").channel(2).url
    with pytest.raises(ValueError):
        source.channel(33)


def test_reconnect():
    async def check():
        item = Stream(Config("rtsp://host"))
        with patch("asyncio.create_subprocess_exec", side_effect=OSError) as spawn:
            assert await item.watch() == "erro"
            assert await item.watch() == "erro"
            spawn.assert_awaited_once()
            item.retry_at = 0
            await item.watch()
            assert spawn.await_count == 2
            assert item.delay == 12
        with patch("asyncio.create_subprocess_exec", return_value=AsyncMock(returncode=0)):
            item.retry_at = 0
            assert await item.watch() == "conectando"
            item.publish("live.m3u8", b"#EXTM3U")
            assert item.delay == 3
            await item.stop()
    asyncio.run(check())


def test_isolated_feeds():
    async def check():
        source = Config("rtsp://host/user=u&channel=1&stream=0.sdp?real_stream")
        app = create_app(source)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8787") as client:
            assert (await client.post("/api/cameras")).status_code == 403
            client.headers["X-Painel"] = "1"
            assert (await client.post("/api/cameras?canais=9")).status_code == 400
            pipe = asyncio.StreamReader()
            pipe.feed_eof()
            with patch("asyncio.create_subprocess_exec", return_value=AsyncMock(returncode=0, stdout=pipe)) as spawn:
                async with app.router.lifespan_context(app):
                    result = await client.post("/api/cameras")
                    assert len(result.json()) == 8
                    await client.post("/api/cameras?canais=12")
                    assert spawn.await_count == 8
                    single = await client.post("/api/cameras?canais=c12")
                    assert list(single.json()) == ["12"]
                    channels = "c" + ",".join(map(str, range(1, 33)))
                    result = await client.post("/api/cameras", params={"canais": channels})
                    assert len(result.json()) == spawn.await_count == 32
                    for invalid in ("c0", "c33", "c1,1", "c12,", "c1,33"):
                        assert (await client.post("/api/cameras?canais=" + invalid)).status_code == 400
                    for call in spawn.await_args_list:
                        url = call.args[call.args.index("-i") + 1]
                        channel = url.split("&channel=")[1].split("&")[0]
                        path = call.args[-1].replace("live.m3u8", "0.ts")
                        assert (await client.put(path, content=channel)).status_code == 204
                    for n in range(1, 33):
                        response = await client.get(f"/hls/{n}/0.ts")
                        assert response.text == str(n)
                        assert response.headers["cache-control"] == "no-store"
    asyncio.run(check())
