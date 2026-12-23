"""Gera o instalador NSIS x64. Execute com o Python do ambiente de desenvolvimento."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import mkdtemp
from urllib.request import urlopen
from zipfile import ZipFile

from package import COMMON, ROOT

BUILD = ROOT / ".build/setup"
PYTHON = "https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip"
DIGEST = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"


def runtime(target):
    python = BUILD / "python.zip"
    if not python.exists():
        with urlopen(PYTHON, timeout=90) as response:
            python.write_bytes(response.read())
    if sha256(python.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Verifique o pacote oficial do Python.")
    with ZipFile(python) as archive:
        archive.extractall(target)
    (target / "python314._pth").write_text("python314.zip\n.\npackages\n..\n", encoding="ascii")
    wheels = BUILD / "wheels"
    lock = ROOT / "tools/windows-wheels.txt"
    pins = lock.read_text().splitlines()
    required = set((ROOT / "requirements.txt").read_text().lower().splitlines())
    if not required.issubset({line.split()[0].lower() for line in pins}):
        raise ValueError("Atualize as dependências fixadas do Windows.")
    expected = {s.split("sha256:")[1] for s in pins}

    def available():
        return {sha256(p.read_bytes()).hexdigest(): p for p in wheels.glob("*.whl")}

    if expected - available().keys():
        subprocess.run([sys.executable, "-m", "pip", "download", "--disable-pip-version-check",
                        "--no-cache-dir", "--require-hashes", "--no-deps", "--only-binary=:all:",
                        "--platform", "win_amd64", "--python-version", "3.14", "-r", lock,
                        "-d", wheels], check=True)
    files = available()
    for digest in sorted(expected):
        with ZipFile(files[digest]) as archive:
            archive.extractall(target / "packages")


def build():
    BUILD.mkdir(parents=True, exist_ok=True)
    stage = Path(mkdtemp(dir=BUILD, prefix="nsis-"))
    payload = stage / "program"
    for name in COMMON:
        path = ROOT / name
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
            raise ValueError(name)
        (payload / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, payload / name)
    runtime(payload / "runtime")
    # O desinstalador conhece apenas os arquivos distribuídos, nunca o .env.
    unfiles = stage / "uninstall.nsh"
    with unfiles.open("w", encoding="utf-8") as out:
        for path in sorted(payload.rglob("*"), reverse=True):
            name = str(path.relative_to(payload)).replace("/", "\\").replace("$", "$$")
            verb = "RMDir" if path.is_dir() else "Delete"
            print(f'{verb} "$INSTDIR\\{name}"', file=out)
    version = json.loads((payload / "version.json").read_bytes())["version"]
    target = ROOT / "dist" / f"Utisoft-CFTV-Manager-{version}-windows-x64.exe"
    target.parent.mkdir(exist_ok=True)
    compiler = os.environ.get("MAKENSIS", "makensis")
    subprocess.run([compiler, "-V2", f"-DVERSION={version}", f"-DOUTFILE={target}",
                    f"-DPAYLOAD={payload}", f"-DUNFILES={unfiles}", ROOT / "tools/windows.nsi"],
                   check=True)
    print(target, sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    build()
