"""Instalador gráfico e atalhos por usuário para o pacote Linux."""
import fcntl
import hashlib
import io
import json
import os
import re
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.autostart import MARK, NAME, desktop_arg
from app.launcher import URL, ready

SLUG = "utisoft-cftv-manager"
DATA = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
CONFIG = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
BASE = DATA / SLUG
PROGRAM = BASE / "programa"
AUTO = CONFIG / "autostart" / (SLUG + ".desktop")
LOCK = BASE / "servidor.pid"
WHEEL = ("https://files.pythonhosted.org/packages/5d/14/3b70aad546d18016d41ab45f41046ea0ab857a9b353fdf12f3f07a7a6f15/"
         "imageio_ffmpeg-0.8.2-py3-none-manylinux_2_28_x86_64.whl")
DIGEST = "4749aa8d7c46c0c194373e97d0dba0b8cee66cd1c4fcea84a91ac37d46f79dc1"


def desktop():
    if shutil.which("xdg-user-dir"):
        value = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True).stdout.strip()
        if value and Path(value).is_absolute():
            return Path(value)
    return Path.home() / "Desktop"


def command(action):
    return [str(PROGRAM / "python/bin/python3"), "-I", "-B", str(PROGRAM / "app/linux.py"), action]


def shortcuts():
    menu = DATA / "applications"
    return {menu / (SLUG + ".desktop"): "abrir", desktop() / (SLUG + ".desktop"): "abrir",
            menu / (SLUG + "-desinstalar.desktop"): "desinstalar", AUTO: "servidor"}


def entry(action, enabled=True):
    name = "Desinstalar " + NAME if action == "desinstalar" else NAME + " (Linux)"
    args = " ".join(desktop_arg(part) for part in command(action))
    icon = str(PROGRAM / "app/static/utisoft-512.png").replace("\\", "\\\\")
    return (f"[Desktop Entry]\nType=Application\nName={name}\n{MARK}\n"
            f"Exec={args}\nIcon={icon}\nTerminal=false\nCategories=AudioVideo;Video;\n"
            f"Hidden={'false' if enabled else 'true'}\n")


def owned(path):
    return path.is_file() and not path.is_symlink() and MARK in path.read_text().splitlines()


def check_paths(links):
    if os.geteuid() == 0:
        raise RuntimeError("Execute o instalador com a sua conta pessoal, sem sudo.")
    if BASE.is_symlink() or PROGRAM.is_symlink() or (BASE / ".env").is_symlink():
        raise RuntimeError("A pasta de instalação ou o arquivo de configuração é um link simbólico.")
    if PROGRAM.exists() and (not (PROGRAM / ".utisoft").is_file() or (PROGRAM / ".utisoft").read_text() != SLUG):
        raise RuntimeError("A pasta de destino já contém outro programa.")
    for path in links:
        if path.is_symlink() or (path.exists() and not owned(path)):
            raise RuntimeError(f"Este atalho pertence a outro programa. Confira {path}.")


def prepare_ffmpeg(stage):
    from app.install import check_ffmpeg
    if shutil.which("ffmpeg"):
        try:
            check_ffmpeg("ffmpeg")
            return
        except (SystemExit, subprocess.SubprocessError, OSError):
            pass
    binary = stage / "python/bin/ffmpeg"
    if (PROGRAM / "python/bin/ffmpeg").is_file():
        shutil.copy2(PROGRAM / "python/bin/ffmpeg", binary)
    else:
        with urlopen(WHEEL, timeout=90) as response:
            data = response.read(85 * 1024 * 1024)
        if hashlib.sha256(data).hexdigest() != DIGEST:
            raise RuntimeError("Não foi possível confirmar a integridade do FFmpeg.")
        with ZipFile(io.BytesIO(data)) as package:
            binary.write_bytes(package.read("imageio_ffmpeg/binaries/ffmpeg-linux-x86_64-v9.0.2"))
        binary.chmod(0o700)
    check_ffmpeg(str(binary))


def serve():
    import uvicorn
    from app.config import Config, HOST, PORT
    from app.main import create_app
    with LOCK.open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        if ready():
            return
        lock.seek(0)
        lock.truncate()
        lock.write(str(os.getpid()))
        lock.flush()
        env = BASE / ".env"
        config = Config.load(env)
        local = PROGRAM / "python/bin/ffmpeg"
        if local.is_file() and config.ffmpeg == "ffmpeg":
            config = Config(config.url, str(local), config.dvrip_port)
        uvicorn.run(create_app(config, env), host=HOST, port=PORT, access_log=False, proxy_headers=False)


def stop():
    if not LOCK.is_file():
        return
    with LOCK.open() as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            pass
        pid = int(lock.read())
        process = Path("/proc") / str(pid)
        if (process / "exe").resolve() != (PROGRAM / "python/bin/python3").resolve():
            raise RuntimeError("Não foi possível identificar o servidor. Encerre a sessão e tente novamente.")
        os.kill(pid, signal.SIGTERM)
        for _ in range(100):
            time.sleep(.2)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except BlockingIOError:
                continue
        raise RuntimeError("Aguarde o servidor terminar de encerrar e tente novamente.")


def trash(paths):
    if paths:
        subprocess.run(["gio", "trash", *paths], check=True)


def package_version(folder):
    try:
        value = json.loads((folder / "version.json").read_bytes())["version"]
        if isinstance(value, str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value):
            return value
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def install(automatic, source=ROOT):
    if not (source / ".pacote-linux").is_file() or (source / ".env").exists():
        raise RuntimeError("Use o instalador Linux .run da página de versões.")
    links = shortcuts()
    check_paths(links)
    current, incoming = package_version(PROGRAM), package_version(source)
    if current and incoming and tuple(map(int, current.split("."))) > tuple(map(int, incoming.split("."))):
        raise RuntimeError(f"A versão instalada ({current}) é mais recente. Instalação cancelada.")
    if not shutil.which("xdg-open") or not shutil.which("gio"):
        raise RuntimeError("O ambiente gráfico precisa de xdg-open e gio.")
    BASE.mkdir(parents=True, mode=0o700, exist_ok=True)
    BASE.chmod(0o700)
    with tempfile.TemporaryDirectory(dir=BASE) as staging:
        stage = Path(staging) / "programa"
        shutil.copytree(source, stage, symlinks=True)
        (stage / ".utisoft").write_text(SLUG)
        prepare_ffmpeg(stage)
        for path in links:
            path.parent.mkdir(parents=True, exist_ok=True)
        stop()
        previous = BASE / ("anterior-" + str(time.time_ns()))
        if PROGRAM.exists():
            PROGRAM.rename(previous)
        try:
            stage.rename(PROGRAM)
        except OSError:
            if previous.exists():
                previous.rename(PROGRAM)
            raise
        for path, action in links.items():
            if path == AUTO and not automatic and not path.exists():
                continue
            path.write_text(entry(action, path != AUTO or automatic), encoding="utf-8")
            path.chmod(0o755)
        if previous.exists():
            trash([previous])


def uninstall():
    links = shortcuts()
    check_paths(links)
    stop()
    targets = [path for path, action in links.items() if owned(path) and
               desktop_arg(command(action)[0]) in path.read_text()]
    trash(targets + [PROGRAM])


def launch():
    if not ready():
        subprocess.Popen(command("servidor"), cwd=BASE, start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            time.sleep(.2)
            if ready():
                break
        else:
            raise RuntimeError("O servidor não iniciou. Confira a instalação e a porta 8787.")
    subprocess.Popen(["xdg-open", URL], cwd=Path.home(), start_new_session=True)


def wizard(remove=False):
    import tkinter as tk
    from tkinter import messagebox, ttk
    window = tk.Tk()
    window.title(NAME)
    window.resizable(False, False)
    window.configure(bg="#101923", padx=26, pady=22)
    icon = tk.PhotoImage(file=str(ROOT / "app/static/utisoft-192.png"))
    window.iconphoto(True, icon)
    image = icon.subsample(3)
    tk.Label(window, image=image, bg="#101923").pack(anchor="w")

    def label(text, size=11, color="#c4d4e3"):
        value = tk.Label(window, text=text, font=("Sans", size), fg=color, bg="#101923",
                         wraplength=420, justify="left")
        value.pack(anchor="w", pady=5)
        return value

    label(NAME, 17, "#45e2bf")
    version = json.loads((ROOT / "version.json").read_bytes())["version"]
    label("Versão " + version + "   ·   Linux x64", 10)
    text = ("Conclua os downloads antes de continuar. O programa e os atalhos irão para a lixeira. "
            "Sua configuração e os vídeos baixados serão preservados." if remove else
            "Instale o programa para sua conta com atalhos na Área de Trabalho e no menu de aplicativos. "
            "Se necessário, o instalador baixará o FFmpeg.")
    action = "Desinstalar" if remove else "Instalar"
    current = package_version(PROGRAM)
    if not remove and current:
        action = "Reinstalar" if version == current else "Atualizar"
        text = (f"Versão {current} encontrada. Conclua os downloads e feche o painel. "
                "Sua configuração e os vídeos baixados serão preservados.")
    label(text)
    automatic = tk.BooleanVar(value=owned(AUTO) and "Hidden=true" not in AUTO.read_text())
    if not remove:
        tk.Checkbutton(window, text="Iniciar o servidor ao entrar na sessão", variable=automatic,
                       fg="#edf3fa", bg="#101923", activeforeground="#45e2bf", activebackground="#101923",
                       selectcolor="#13242d", font=("Sans", 11)).pack(anchor="w", pady=6)
    status = label(str(BASE), 10)
    progress = ttk.Progressbar(window, mode="indeterminate")
    progress.pack(fill="x", pady=10)
    actions = tk.Frame(window, bg="#101923")
    actions.pack(fill="x")
    cancel = tk.Button(actions, text="Cancelar", command=window.destroy, padx=12, pady=6)
    cancel.pack(side="left")
    ok = tk.Button(actions, text=action, padx=16, pady=6,
                   bg="#45e2bf", fg="#062320", default="active")
    ok.pack(side="right")
    errors = []

    def open_panel():
        try:
            launch()
        except (OSError, RuntimeError) as error:
            messagebox.showerror(NAME, str(error), parent=window)
        else:
            window.destroy()

    def begin():
        auto = automatic.get()
        def work():
            try:
                uninstall() if remove else install(auto)
            except (Exception, SystemExit) as exc:
                errors.append(str(exc))
        def poll():
            if worker.is_alive():
                window.after(150, poll)
                return
            progress.stop()
            window.protocol("WM_DELETE_WINDOW", window.destroy)
            cancel.configure(state="normal", text="Fechar")
            if errors:
                status.configure(text="Não foi possível concluir.")
                messagebox.showerror(NAME, errors[0], parent=window)
                ok.pack_forget()
            elif remove:
                status.configure(text="Desinstalação concluída.")
                ok.pack_forget()
            else:
                status.configure(text="Instalação concluída. Seus atalhos estão prontos.")
                ok.configure(state="normal", text="Abrir monitor", command=open_panel)
        window.protocol("WM_DELETE_WINDOW", lambda: None)
        ok.configure(state="disabled")
        cancel.configure(state="disabled")
        status.configure(text="Preparando o programa…" if not remove else "Desinstalando…")
        progress.start()
        worker = threading.Thread(target=work)
        worker.start()
        window.after(150, poll)

    ok.configure(command=begin)
    window.bind("<Return>", lambda _: ok.invoke())
    window.bind("<Escape>", lambda _: cancel.invoke())
    window.mainloop()


if __name__ == "__main__":
    os.umask(0o077)
    action = sys.argv[1] if len(sys.argv) == 2 else ""
    try:
        if action == "servidor":
            serve()
        elif action == "abrir":
            launch()
        elif action in ("instalar", "desinstalar"):
            wizard(action == "desinstalar")
    except (OSError, RuntimeError) as error:
        from tkinter import messagebox
        messagebox.showerror(NAME, str(error))
