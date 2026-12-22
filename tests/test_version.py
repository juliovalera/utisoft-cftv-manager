import asyncio
import json
import re

import httpx

from app.config import ROOT, Config
from app.main import create_app
from app.version import update_version


def test_version_only_changes_for_new_content(tmp_path):
    static = tmp_path / "app" / "static"
    static.mkdir(parents=True)
    deps = tmp_path / "requirements.txt"
    deps.write_bytes(b"fastapi\n")
    assert update_version(tmp_path) == "1.0.0"
    (tmp_path / ".env").write_text("CAM01_RTSP_URL=''")
    (tmp_path / "app" / "__pycache__").mkdir()
    deps.write_bytes(b"fastapi\r\n")
    assert update_version(tmp_path) == "1.0.0"
    (static / "help.html").write_text("Ajuda")
    assert update_version(tmp_path) == "1.0.1"
    assert update_version(tmp_path) == "1.0.1"
    (tmp_path / "app" / "main.py").write_text("# test")
    assert update_version(tmp_path) == "1.0.2"
    deps.write_text("fastapi\nuvicorn")
    assert update_version(tmp_path) == "1.0.3"


def test_help_and_assets_share_version():
    async def check():
        app = create_app(Config())
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8787") as client:
            response = await client.get("/")
            version = json.loads((ROOT / "version.json").read_text())["version"]
            assert app.version == version
            assert f'Versão {version}' in response.text
            assert f'id="version">{version}<' in response.text
            assert '{{' not in response.text
            assets = re.findall(r'(?:href|src)="(/static/[^"]+)"', response.text)
            assert assets and all(url.endswith("?v=" + version) for url in assets)
            assert 'id="helpSearch"' in response.text
            assert response.headers["cache-control"] == "no-store"
    asyncio.run(check())
