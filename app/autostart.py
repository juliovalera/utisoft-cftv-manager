"""Inicialização opcional do servidor na sessão gráfica do usuário."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
NAME = "Utisoft CFTV Manager"
MARK = "X-Utisoft-CFTV=true"


def desktop_arg(path):
    value = str(path)
    if any(c in value for c in "\r\n"):
        raise ValueError("Caminho inválido para o atalho.")
    for char in ('\\', '"', '$', '`'):
        value = value.replace(char, '\\' + char)
    return '"' + value.replace('\\', '\\\\').replace('%', '%%') + '"'


def linux_entry(root, directory, enable):
    target = directory / "utisoft-cftv-manager.desktop"
    if target.is_symlink():
        raise ValueError("O atalho existente é um link simbólico.")
    if target.exists():
        if MARK not in target.read_text(encoding="utf-8").splitlines():
            raise ValueError("Já existe um atalho de outra aplicação com esse nome.")
    elif not enable:
        return
    command = " ".join(map(desktop_arg, [root / ".venv/bin/python", root / "app/autostart.py"]))
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    target.write_text(
        f"[Desktop Entry]\nType=Application\nName={NAME}\n{MARK}\n"
        f"Exec={command} iniciar\nTerminal=false\nHidden={'false' if enable else 'true'}\n",
        encoding="utf-8",
    )


def windows_entry(root, enable):
    import winreg

    command = subprocess.list2cmdline([str(root / ".venv/Scripts/pythonw.exe"),
                                      str(root / "app/autostart.py"), "iniciar"])
    if enable and len(command) > 260:
        raise ValueError("Extraia o programa em uma pasta com caminho mais curto.")
    key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key, 0,
                            winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as handle:
        try:
            previous = winreg.QueryValueEx(handle, NAME)[0]
        except FileNotFoundError:
            previous = None
        if previous is not None and "app\\autostart.py" not in previous:
            raise ValueError("Já existe uma entrada com esse nome.")
        if enable:
            winreg.SetValueEx(handle, NAME, 0, winreg.REG_SZ, command)
        elif previous is not None:
            winreg.DeleteValue(handle, NAME)


def configure(enable):
    if os.name == "nt":
        windows_entry(ROOT, enable)
    elif sys.platform.startswith("linux"):
        directory = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
        linux_entry(ROOT, directory / "autostart", enable)
    else:
        raise ValueError("Use Linux ou Windows para configurar o início automático.")
    print("Início automático", "ativado" if enable else "desativado", "para o próximo login.")


def start():
    # A entrada do sistema pode ser executada de qualquer diretório.
    os.chdir(ROOT)
    os.umask(0o077)
    if os.name == "nt":
        # pythonw não fornece console. Encaminhe as saídas para evitar falhas de logging.
        sys.stdout = sys.stderr = open(os.devnull, "w")
    sys.path.insert(0, str(ROOT))
    from app.main import main
    main()


if __name__ == "__main__":
    action = sys.argv[1:]
    if action == ["iniciar"]:
        start()
    elif action in (["ativar"], ["desativar"]):
        try:
            configure(action == ["ativar"])
        except (OSError, ValueError) as error:
            raise SystemExit(f"Falha ao configurar o início automático. {error}")
    else:
        raise SystemExit("Escolha ativar, desativar ou iniciar.")
