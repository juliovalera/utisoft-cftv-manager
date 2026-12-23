from pathlib import Path
from zipfile import ZipFile

import pytest

from app import install
from app.config import Config
from tools.package import COMMON, ROOT, SCRIPTS, SOURCE, package


def test_packages(tmp_path):
    assert all((ROOT / f).is_file() for f in SOURCE)
    assert len(set(SOURCE)) == len(SOURCE)
    package(tmp_path)
    assert len(list(tmp_path.glob("*.zip"))) == 2
    for platform, scripts in SCRIPTS.items():
        with ZipFile(next(tmp_path.glob(f"*-{platform}.zip"))) as archive:
            assert archive.testzip() is None
            names = [path.split("/", 1)[1] for path in archive.namelist()]
            assert sorted(names) == sorted(COMMON + scripts)
            assert all(".env" not in Path(name).parts and ".venv" not in name for name in names)
            assert "CAM01_RTSP_URL=''" in (ROOT / ".env.example").read_text(encoding="utf-8")
            help_text = (ROOT / "app/static/help.html").read_text(encoding="utf-8")
            assert all(script in help_text for script in scripts)


def test_incomplete_ffmpeg(monkeypatch):
    monkeypatch.setattr(install.subprocess, "check_output", lambda *a, **kw: b"rtsp hls mp4")
    with pytest.raises(SystemExit, match="libx264"):
        install.check_ffmpeg("ffmpeg")


def test_custom_ffmpeg_preferred(tmp_path):
    path = tmp_path / ".env"
    path.write_text("FFMPEG_BIN='pasta pessoal/ffmpeg'")
    assert Config.load(path).ffmpeg == "pasta pessoal/ffmpeg"


def test_autostart_linux(tmp_path):
    from app.autostart import linux_entry
    directory = tmp_path / "autostart"
    root = tmp_path / "UT instalação 100%"
    linux_entry(root, directory, True)
    entry = directory / "utisoft-cftv-manager.desktop"
    content = entry.read_text(encoding="utf-8")
    assert '100%%/.venv/bin/python"' in content
    assert 'app/autostart.py" iniciar' in content
    assert "Hidden=false" in content
    linux_entry(root, directory, False)
    assert "Hidden=true" in entry.read_text(encoding="utf-8")
    entry.write_text("arquivo de outra aplicação", encoding="utf-8")
    with pytest.raises(ValueError):
        linux_entry(root, directory, True)


def test_autostart_windows(tmp_path, monkeypatch):
    import sys
    from unittest.mock import MagicMock
    from app.autostart import windows_entry
    reg = MagicMock()
    monkeypatch.setitem(sys.modules, "winreg", reg)
    reg.QueryValueEx.side_effect = FileNotFoundError
    root = tmp_path / "pasta com espaços"
    windows_entry(root, True)
    command = reg.SetValueEx.call_args.args[-1]
    assert "pythonw.exe" in command and command.endswith('autostart.py" iniciar')
    assert reg.CreateKeyEx.call_args.args[0] == reg.HKEY_CURRENT_USER
    reg.QueryValueEx.side_effect = None
    reg.QueryValueEx.return_value = (command.replace("/", "\\"), reg.REG_SZ)
    windows_entry(root, False)
    reg.DeleteValue.assert_called_once()


def test_installable_assets():
    import json
    import struct
    static = ROOT / "app/static"
    manifest = json.loads((static / "manifest.webmanifest").read_bytes())
    assert manifest["display"] == "standalone"
    assert manifest["scope"] == manifest["start_url"] == "/"
    assert {i["sizes"] for i in manifest["icons"]} == {"192x192", "512x512"}
    for icon in manifest["icons"]:
        image = (ROOT / "app" / icon["src"].lstrip("/")).read_bytes()
        w, h = struct.unpack(">II", image[16:24])
        assert icon["sizes"] == f"{w}x{h}"


@pytest.mark.parametrize("already_running", [True, False])
def test_windows_shortcut(monkeypatch, already_running):
    from unittest.mock import Mock
    from app import windows

    probe = Mock(side_effect=[True] if already_running else [False, False, True])
    start = Mock()
    browser = Mock()
    monkeypatch.setattr(windows, "ready", probe)
    monkeypatch.setattr(windows.subprocess, "Popen", start)
    monkeypatch.setattr(windows.os, "startfile", browser, raising=False)
    monkeypatch.setattr(windows.time, "sleep", lambda _: None)
    windows.launch()
    browser.assert_called_once_with("http://127.0.0.1:8787/")
    if already_running:
        start.assert_not_called()
    else:
        start.assert_called_once()
        assert start.call_args.args[0][-3:] == ["-m", "app.windows", "servidor"]
        assert probe.call_count == 3


def test_windows_shortcut_rejects_foreign_server(monkeypatch):
    from unittest.mock import Mock
    from app import windows

    client = Mock()
    client.getresponse.return_value.status = 200
    client.getresponse.return_value.read.return_value = b"other app"
    from app import launcher
    monkeypatch.setattr(launcher.http.client, "HTTPConnection", Mock(return_value=client))
    with pytest.raises(RuntimeError, match="8787"):
        windows.launch()
    client.close.assert_called_once()
