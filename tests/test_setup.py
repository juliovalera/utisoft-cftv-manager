import asyncio
from unittest.mock import patch

import httpx
import pytest

from app.config import Config
from app.main import create_app
from app.setup import candidate

FORM = dict(ip="10.20.30.40", port="554", user="teste", password="@#' &", path="xm")
URL = "http://127.0.0.1:8787"


@pytest.mark.parametrize("changes", [
    {"ip": "127.0.0.1"}, {"port": "0"}, {"dvrip": "0"}, {"dvrip": "65536"}, {"dvrip": None}, {"path": "//a\nKEY=1"}, {"user": ""},
    {"ip": "example.com"}, {"port": None}, {"password": "a\nb"}
])
def test_reject_invalid(changes):
    with pytest.raises(ValueError):
        candidate(FORM | changes, "ffmpeg")


def test_manual():
    config = candidate(FORM | {"path": "/canal?x=1&y=2"}, "ffmpeg")
    assert config.url == "rtsp://teste:%40%23%27%20%26@10.20.30.40:554/canal?x=1&y=2"


def test_save(tmp_path):
    async def exercise():
        env = tmp_path / ".env"
        env.write_text("FFMPEG_BIN=custom\n")
        transport = httpx.ASGITransport(app=create_app(env_path=env))
        async with httpx.AsyncClient(transport=transport, base_url=URL) as client:
            test = "/api/dvr/testar"
            save = "/api/dvr/salvar"
            assert (await client.post(test, json=FORM)).status_code == 403
            client.headers.update({"X-Painel": "1", "Origin": URL})
            with patch("app.main.preview", side_effect=ValueError):
                assert (await client.post(test, json=FORM)).status_code == 422
            with patch("app.main.preview", return_value=b"image"):
                response = await client.post(test, json=FORM)
            assert response.status_code == 200
            assert "rtsp://" not in response.text
            assert response.headers["cache-control"] == "no-store"
            assert (await client.post(save, json={"teste":"invalid"})).status_code == 409
            assert not Config.load(env).url
            proof = {"teste": response.json()["teste"]}
            with patch("app.stream.Stream.watch", return_value="conectando"):
                assert (await client.post(save, json=proof)).status_code == 200
            assert Config.load(env) == candidate(FORM, "custom")
            assert (await client.post(save, json=proof)).status_code == 409
    asyncio.run(exercise())


def test_installation_settings(tmp_path):
    async def check():
        env = tmp_path / ".env"
        path = "/api/dvr/configuracao"
        headers = {"X-Painel": "1", "Origin": URL}
        for before, expected in [
            (None, {"ip":"", "port":554, "dvrip":34567}),
            ("CAM01_RTSP_URL='rtsp://demo:example@10.1.2.3:9554/live?password=example'\n",
             {"ip":"10.1.2.3", "port":9554, "dvrip":34567}),
        ]:
            if before:
                env.write_text(before + "# keep\nFFMPEG_BIN=custom")
            transport = httpx.ASGITransport(app=create_app(env_path=env))
            async with httpx.AsyncClient(transport=transport, base_url=URL) as client:
                assert (await client.post(path, json={})).status_code == 403
                client.headers.update(headers)
                reply = await client.post(path, json={})
                assert reply.json() == expected
                assert reply.headers["cache-control"] == "no-store"
                assert "10.1.2.3" not in (await client.get("/")).text
                if not before:
                    assert not env.exists()
                    continue
                proposed = FORM | {"port":"8554", "dvrip":"34568"}
                with patch("app.main.preview", return_value=b"frame"):
                    result = await client.post("/api/dvr/testar", json=proposed)
                assert (await client.post(path, json={})).json() == expected
                with patch("app.stream.Stream.watch", return_value="conectando"):
                    res = await client.post("/api/dvr/salvar", json={"teste":result.json()["teste"]})
                assert res.status_code == 200
                saved = {"ip":FORM["ip"], "port":8554, "dvrip":34568}
                assert (await client.post(path, json={})).json() == saved
                assert Config.load(env).form_values() == saved
                assert Config.load(env).ffmpeg == "custom"
                assert "# keep" in env.read_text()
    asyncio.run(check())


def test_custom_dvrip():
    from app.dvrip import connect
    async def check():
        with patch("asyncio.open_connection", side_effect=ConnectionError) as dial:
            with pytest.raises(ConnectionError):
                async with connect(candidate(FORM | {"dvrip":"34568"}, "ffmpeg")):
                    pass
            dial.assert_awaited_once_with(FORM["ip"], 34568)
    asyncio.run(check())
