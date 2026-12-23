"""Instalação local, executada com a biblioteca padrão do Python."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = os.name == "nt"
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if WINDOWS else "bin/python")
FALLBACK = "imageio-ffmpeg==0.8.2"


def check_ffmpeg(binary):
    for option, features in [
        ("-demuxers", ("rtsp",)), ("-muxers", ("hls", "mp4")),
        ("-encoders", ("libx264", "mjpeg")), ("-bsfs", ("setts",)),
    ]:
        output = subprocess.check_output(
            [binary, "-hide_banner", option], stderr=subprocess.STDOUT, timeout=20
        ).decode(errors="replace").split()
        for name in features:
            if name not in output:
                raise SystemExit(f"FFmpeg sem suporte a {name}. Confira FFMPEG_BIN no .env.")


def verify():
    from .config import Config
    from .main import create_app
    binary = Config.load().ffmpeg
    check_ffmpeg(binary)
    print("Utisoft CFTV Manager", create_app(Config()).version, "instalado.")
    print("Para abrir, execute", "iniciar-windows.cmd" if WINDOWS else "bash iniciar-linux.sh")


def install():
    if sys.version_info < (3, 11):
        raise SystemExit("Use Python 3.11 ou superior.")
    if not PYTHON.exists():
        print("Preparando o ambiente local em .venv…", flush=True)
        subprocess.run([sys.executable, "-m", "venv", ENV], check=True)
    if not (ENV / "pyvenv.cfg").is_file():
        raise SystemExit("A pasta .venv não contém um ambiente virtual válido.")
    run = [str(PYTHON), "-m"]
    pip = run + ["pip", "--disable-pip-version-check", "--no-cache-dir",
                 "--require-virtualenv", "install"]
    subprocess.run(pip + ["-r", str(ROOT / "requirements.txt")], check=True)
    probe = subprocess.run([str(PYTHON), "-c",
        "import shutil,sys; from app.config import Config; "
        "f=Config.load().ffmpeg; sys.exit(10 if f=='ffmpeg' and not shutil.which(f) else 0)"])
    if probe.returncode == 10:
        print("Instalando FFmpeg no ambiente local…", flush=True)
        subprocess.run(pip + ["--only-binary=:all:", FALLBACK], check=True)
    else:
        probe.check_returncode()
    subprocess.run(run + ["pip", "--disable-pip-version-check", "check"], check=True)
    subprocess.run(run + ["app.install", "--verificar"], check=True)
    if WINDOWS:
        subprocess.run(run + ["app.windows", "atalhos"], check=True)
        print("Abra o Utisoft CFTV Manager pelo ícone da Área de Trabalho.")
    if sys.stdin.isatty():
        print("Iniciar o servidor automaticamente ao entrar na sua conta?")
        print("A opção vale para este usuário e passa a valer no próximo login.")
        try:
            answer = input("[S] Ativar / [N] Desativar / [Enter] Manter como está: ").strip().lower()
        except EOFError:
            return
        if answer in ("s", "sim", "n", "não", "nao"):
            action = "ativar" if answer.startswith("s") else "desativar"
            subprocess.run(run + ["app.autostart", action], check=True)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--verificar"]:
            verify()
        else:
            install()
    except (OSError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Falha na instalação. Confira Python, venv, pip, internet e FFmpeg. {error}")
