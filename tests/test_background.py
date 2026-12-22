import asyncio
from unittest.mock import AsyncMock, Mock, patch

import httpx

from app.config import Config
from app.main import create_app
from app.stream import Stream


def test_background_viewers_and_expiry():
    async def check():
        stream = Stream(Config())
        process = Mock(returncode=None, wait=AsyncMock())
        stream.process = process
        stream.state = "online"
        stream.viewer = 0
        stream.updated = 100
        stream.viewers.update({"tab1", "tab2"})
        with patch("app.stream.time") as clock:
            clock.monotonic.return_value = 100
            await stream.check()
            stream.release("tab1")
            await stream.check()
            process.kill.assert_not_called()
            stream.release("tab2")
            clock.monotonic.return_value = 119
            stream.updated = 119
            await stream.check()
            process.kill.assert_not_called()
            clock.monotonic.return_value = 121
            await stream.check()
            process.kill.assert_called_once()
            assert stream.state == "aguardando"
    asyncio.run(check())


def test_real_failure_in_background():
    async def check():
        stream = Stream(Config("rtsp://host"))
        stream.viewers.add("tab")
        stream.state = "online"
        stream.process = Mock(returncode=1, wait=AsyncMock())
        with patch("app.stream.time") as clock:
            clock.monotonic.return_value = 50
            await stream.check()
            assert stream.state == "offline"
            clock.monotonic.return_value = 55
            with patch("asyncio.create_subprocess_exec", return_value=Mock()) as start:
                await stream.check()
                start.assert_awaited_once()
                assert stream.state == "conectando"
    asyncio.run(check())


def test_idle_choice():
    async def check():
        transport = httpx.ASGITransport(app=create_app(Config()))
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8787",
                                     headers={"X-Painel":"1"}) as client:
            for idle in (10, 20, 60, 120, 0, 999):
                response = await client.post(f"/api/cameras?canais=1&inatividade={idle}")
                assert response.status_code == (200 if idle in (10, 20, 60, 120) else 400)
    asyncio.run(check())
