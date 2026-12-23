import sys
import subprocess
from unittest.mock import Mock

import pytest

if not sys.platform.startswith("linux"):
    pytest.skip("Atalhos da sessão Linux", allow_module_level=True)

from app import linux


@pytest.fixture
def paths(tmp_path, monkeypatch):
    data = tmp_path / "dados com espaços"
    base = data / linux.SLUG
    for name, value in {"DATA": data, "BASE": base, "PROGRAM": base / "programa",
                        "AUTO": tmp_path / "autostart/utisoft.desktop", "LOCK": base / "servidor.pid"}.items():
        monkeypatch.setattr(linux, name, value)
    monkeypatch.setattr(linux, "desktop", lambda: tmp_path / "Área de trabalho")
    monkeypatch.setattr(linux.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(linux.shutil, "which", lambda name: name)
    monkeypatch.setattr(linux, "prepare_ffmpeg", lambda stage: None)
    source = tmp_path / "fonte"
    source.mkdir()
    (source / ".pacote-linux").touch()
    return source


def test_graphical_install(paths, monkeypatch):
    linux.install(True, paths)
    for link in linux.shortcuts():
        assert linux.owned(link)
        assert "Terminal=false" in link.read_text()
        assert link.stat().st_mode & 0o100
    assert "Hidden=false" in linux.AUTO.read_text()
    env = linux.BASE / ".env"
    env.write_text("preservar")
    trash = Mock()
    monkeypatch.setattr(linux, "trash", trash)
    linux.install(False, paths)
    assert "Hidden=true" in linux.AUTO.read_text()
    linux.uninstall()
    removed = trash.call_args.args[0]
    assert linux.PROGRAM in removed and env not in removed
    assert all(link in removed for link in linux.shortcuts())
    assert env.read_text() == "preservar"


def test_install_respects_unrelated_shortcut(paths):
    linux.AUTO.parent.mkdir()
    linux.AUTO.write_text("outro aplicativo")
    with pytest.raises(RuntimeError):
        linux.install(True, paths)
    assert linux.AUTO.read_text() == "outro aplicativo"


def test_no_credentials_in_payload(paths):
    (paths / ".env").touch()
    with pytest.raises(RuntimeError):
        linux.install(True, paths)


@pytest.mark.parametrize("running", [False, True])
def test_launch(paths, monkeypatch, running):
    monkeypatch.setattr(linux, "ready", Mock(side_effect=[True] if running else [False, True]))
    monkeypatch.setattr(linux.time, "sleep", lambda _: None)
    popen = Mock()
    monkeypatch.setattr(subprocess, "Popen", popen)
    linux.launch()
    assert popen.call_count == (1 if running else 2)
    assert popen.call_args.args[0] == ["xdg-open", "http://127.0.0.1:8787/"]
    if not running:
        assert popen.call_args_list[0].args[0] == linux.command("servidor")


def test_update_and_downgrade(paths, monkeypatch):
    monkeypatch.setattr(linux, "trash", Mock())
    version = paths / "version.json"
    version.write_text('{"version":"1.0.9"}')
    linux.install(True, paths)
    version.write_text('{"version":"1.0.13"}')
    linux.install(True, paths)
    assert linux.package_version(linux.PROGRAM) == "1.0.13"
    version.write_text('{"version":"1.0.12"}')
    with pytest.raises(RuntimeError, match="mais recente"):
        linux.install(True, paths)
    assert linux.package_version(linux.PROGRAM) == "1.0.13"
