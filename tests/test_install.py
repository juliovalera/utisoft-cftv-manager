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
