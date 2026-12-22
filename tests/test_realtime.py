import asyncio
from unittest.mock import AsyncMock

from app.config import Config
from app.realtime import Broadcast
from app.stream import command


def box(kind, payload=b"data"):
    return (len(payload) + 8).to_bytes(4, "big") + kind + payload


def test_single_rtsp_input():
    config = Config("rtsp://host/user=u&channel=1&stream=0.sdp?real_stream")
    args = command(config, "local")
    assert args.count("-i") == args.count(config.url) == 1
    assert args.count("copy") == 2
    assert "frag_every_frame" in " ".join(args)
    assert args[-1].endswith("/live.m3u8")
    assert "pipe:1" not in command(Config("rtsp://host/manual"), "local")


def test_broadcast_stream():
    async def check():
        broadcast = Broadcast()
        reader = asyncio.StreamReader()
        task = asyncio.create_task(broadcast.read(reader))
        init = box(b"ftyp") + box(b"moov")
        frame = box(b"moof") + box(b"mdat")
        first, second = asyncio.Queue(), asyncio.Queue()
        broadcast.clients.update((first, second))
        reader.feed_data(init[:5])
        await asyncio.sleep(0)
        assert not broadcast.init
        reader.feed_data(init[5:] + frame[:-1])
        await asyncio.sleep(0)
        assert broadcast.init == init
        assert first.empty() and second.empty()
        reader.feed_data(frame[-1:])
        assert await asyncio.wait_for(first.get(), 1) == frame
        assert await asyncio.wait_for(second.get(), 1) == frame
        reader.feed_eof()
        await task
        assert not broadcast.init and not broadcast.clients
        assert first.get_nowait() is None
    asyncio.run(check())


def test_slow_viewer():
    broadcast = Broadcast()
    slow, fast = asyncio.Queue(1), asyncio.Queue(1)
    broadcast.clients.update((slow, fast))
    broadcast.publish(b"1")
    assert fast.get_nowait() == b"1"
    broadcast.publish(b"2")
    assert slow.get_nowait() is None
    assert fast.get_nowait() == b"2"
    assert broadcast.clients == {fast}


def test_origin():
    async def check():
        broadcast = Broadcast()
        broadcast.init = b"init"
        socket = AsyncMock()
        socket.headers = {"origin": "http://example.org"}
        await broadcast.serve(socket)
        socket.accept.assert_not_awaited()
        socket.close.assert_awaited_once_with(code=1008)
    asyncio.run(check())
