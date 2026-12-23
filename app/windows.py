"""Inicializador do painel no Windows, executado pelo atalho com pythonw."""
import asyncio
import ctypes
import hashlib
import http.client
import io
import os
import subprocess
import sys
import time
from urllib.request import urlopen
from zipfile import ZipFile

from .config import HOST, PORT, ROOT

NAME = "Utisoft CFTV Manager"
URL = f"http://{HOST}:{PORT}/"
WHEEL = ("https://files.pythonhosted.org/packages/d9/07/73b19acba7237928a8199c5526d9370b842bf51db457c4cbe835d7d2b9cd/"
         "imageio_ffmpeg-0.8.2-py3-none-win_amd64.whl")
WHEEL_SHA = "c5d528e1daa9c17c71d7a600c31e1a0983ca739a20dd014159b2b7431b0b1ea7"
FFMPEG = ROOT / "runtime/ffmpeg.exe"
EVENT = "Local\\Utisoft-CFTV-" + hashlib.sha256(str(ROOT).lower().encode()).hexdigest()[:24]


def prepare():
    from .install import check_ffmpeg
    from .config import Config
    from .main import create_app
    if not FFMPEG.is_file():
        with urlopen(WHEEL, timeout=90) as response:
            data = response.read(48 * 1024 * 1024)
        if hashlib.sha256(data).hexdigest() != WHEEL_SHA:
            raise ValueError("Falha na verificação do pacote FFmpeg.")
        with ZipFile(io.BytesIO(data)) as package:
            binary = package.read("imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v9.0.2.exe")
        temporary = FFMPEG.with_suffix(".part")
        temporary.write_bytes(binary)
        temporary.replace(FFMPEG)
    check_ffmpeg(str(FFMPEG))
    create_app(Config())


def ready():
    client = http.client.HTTPConnection(HOST, PORT, timeout=4)
    try:
        client.request("GET", "/api/saude")
        response = client.getresponse()
        if response.status != 200 or response.read(100) != b"utisoft-cftv-manager":
            raise RuntimeError("A porta 8787 está ocupada. Encerre a versão anterior ou o outro programa.")
        return True
    except ConnectionRefusedError:
        return False
    except (OSError, http.client.HTTPException):
        raise RuntimeError("O servidor na porta 8787 não respondeu. Tente novamente.") from None
    finally:
        client.close()


def launch():
    if not ready():
        subprocess.Popen([sys.executable, "-m", "app.windows", "servidor"], cwd=ROOT,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for _ in range(100):
            time.sleep(.2)
            if ready():
                break
        else:
            raise RuntimeError("O servidor não iniciou. Verifique a instalação e a porta 8787.")
    os.startfile(URL)


def event_handle():
    # Um evento por pasta e sessão impede servidores duplicados e permite encerramento normal.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateEventW.restype = ctypes.c_void_p
    kernel.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p]
    ctypes.set_last_error(0)
    handle = kernel.CreateEventW(None, True, False, EVENT)
    exists = ctypes.get_last_error() == 183
    if not handle:
        raise ctypes.WinError()
    return kernel, ctypes.c_void_p(handle), exists


async def serve(kernel, handle):
    import uvicorn
    from .main import create_app
    server = uvicorn.Server(uvicorn.Config(create_app(), host=HOST, port=PORT,
                                           access_log=False, proxy_headers=False, log_config=None))

    async def monitor():
        while kernel.WaitForSingleObject(handle, 0) != 0:
            await asyncio.sleep(.3)
        server.should_exit = True

    watcher = asyncio.create_task(monitor())
    try:
        await server.serve()
    finally:
        watcher.cancel()


def control(stop):
    kernel, handle, exists = event_handle()
    try:
        if stop and exists:
            if not kernel.SetEvent(handle):
                raise ctypes.WinError()
        elif not stop and not exists:
            asyncio.run(serve(kernel, handle))
    finally:
        kernel.CloseHandle(handle)
    if stop and exists:
        for _ in range(100):
            time.sleep(.2)
            kernel, handle, exists = event_handle()
            kernel.CloseHandle(handle)
            if not exists:
                return
        raise RuntimeError("Aguarde o encerramento do servidor e tente novamente.")


def shortcuts():
    # Instalações pelo código-fonte também recebem atalhos, inclusive em áreas de trabalho redirecionadas.
    script = """
    $ErrorActionPreference = 'Stop'
    $shell = New-Object -ComObject WScript.Shell
    foreach ($folder in 'Desktop','Programs') {
        $link = $shell.CreateShortcut((Join-Path $shell.SpecialFolders.Item($folder) 'Utisoft CFTV Manager.lnk'))
        $link.TargetPath = $env:UTISOFT_PYTHON
        $link.WorkingDirectory = $env:UTISOFT_ROOT
        $link.Arguments = '-m app.windows abrir'
        $link.IconLocation = (Join-Path $env:UTISOFT_ROOT 'app\\static\\utisoft.ico') + ',0'
        $link.Save()
    }
    """
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                   env=dict(os.environ, UTISOFT_ROOT=str(ROOT),
                            UTISOFT_PYTHON=str(ROOT / ".venv/Scripts/pythonw.exe")), check=True)


def main():
    os.chdir(ROOT)
    action = sys.argv[1] if len(sys.argv) == 2 else "abrir"
    try:
        if action == "preparar":
            prepare()
        elif action == "atalhos":
            shortcuts()
        elif action in ("servidor", "parar"):
            control(action == "parar")
        elif action == "abrir":
            launch()
        else:
            raise ValueError("Opção inválida.")
    except Exception as exc:
        if action == "abrir":
            message = str(exc) if isinstance(exc, RuntimeError) else "Falha ao abrir o painel. Verifique o navegador padrão e a instalação."
            ctypes.windll.user32.MessageBoxW(None, message, NAME, 16)
        else:
            print(type(exc).__name__, str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
