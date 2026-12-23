"""Empacota um instalador gráfico Linux x64 com o Python portátil da Astral."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

from package import COMMON, ROOT

BUILD = ROOT / ".build/linux"
PYTHON = ("https://github.com/astral-sh/python-build-standalone/releases/download/20261215/"
          "cpython-3.14.11%2B20261215-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz")
DIGEST = "af8720bd1e0d71d84f3da6cbf0d8ac93fc1bc381e868f173c880a3f134bd0b19"
HEADER = r'''#!/bin/sh
set -eu
umask 077
fail() {
    if command -v kdialog >/dev/null; then kdialog --error "$1"
    elif command -v zenity >/dev/null; then zenity --error --text="$1"
    else printf '%s\n' "$1" >&2; fi
    exit 1
}
[ "$(uname -m)" = x86_64 ] || fail "Use Linux x86-64."
[ "$(id -u)" != 0 ] || fail "Execute com sua conta pessoal, sem sudo."
cache=${XDG_CACHE_HOME:-"$HOME/.cache"}
mkdir -p "$cache"
stage=$(mktemp -d "$cache/utisoft-instalar.XXXXXXXX")
offset=$(awk '/^__UTISOFT_ARCHIVE__$/ {print NR+1; exit}' "$0")
tail -n +"$offset" "$0" > "$stage/payload.tar.gz"
echo "@HASH@  $stage/payload.tar.gz" | sha256sum --check --status - || fail "Arquivo incompleto. Baixe o instalador novamente."
mkdir "$stage/programa"
tar -xzf "$stage/payload.tar.gz" -C "$stage/programa" || fail "Não foi possível extrair o instalador."
"$stage/programa/python/bin/python3" -I -B "$stage/programa/app/linux.py" instalar || fail "Confira a sessão gráfica e a compatibilidade com Linux x64."
"$stage/programa/python/bin/python3" -I -B -c 'import shutil,sys; shutil.rmtree(sys.argv[1])' "$stage"
exit 0
__UTISOFT_ARCHIVE__
'''


def runtime(target):
    python = BUILD / "python.tar.gz"
    if not python.exists():
        with urlopen(PYTHON, timeout=90) as response:
            python.write_bytes(response.read())
    if sha256(python.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Verifique o pacote do Python.")
    with tarfile.open(python) as archive:
        archive.extractall(target, filter="data")
    wheels = BUILD / "wheels"
    lock = ROOT / "tools/linux-wheels.txt"
    pins = lock.read_text().splitlines()
    required = set((ROOT / "requirements.txt").read_text().lower().replace("_", "-").splitlines())
    if not required.issubset({line.split()[0].lower().replace("_", "-") for line in pins}):
        raise ValueError("Atualize as dependências fixadas do Linux.")
    expected = {s.split("sha256:")[1] for s in pins}

    def available():
        return {sha256(p.read_bytes()).hexdigest(): p for p in wheels.glob("*.whl")}

    if expected - available().keys():
        subprocess.run([sys.executable, "-m", "pip", "download", "--disable-pip-version-check",
                        "--no-cache-dir", "--require-hashes", "--no-deps", "--only-binary=:all:",
                        "--platform", "manylinux2014_x86_64", "--python-version", "3.14",
                        "-r", lock, "-d", wheels], check=True)
    files = available()
    for digest in sorted(expected):
        with ZipFile(files[digest]) as archive:
            archive.extractall(target / "python/lib/python3.14/site-packages")


def build():
    BUILD.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=BUILD) as work:
        source = Path(work) / "source"
        for name in COMMON:
            path = ROOT / name
            if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
                raise ValueError(name)
            (source / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, source / name)
        runtime(source)
        (source / ".pacote-linux").write_text("Utisoft CFTV Manager")
        archive = Path(work) / "payload.tar.gz"
        subprocess.run(["tar", "-czf", archive, "-C", source, "."], check=True)
        version = json.loads((source / "version.json").read_bytes())["version"]
        target = ROOT / "dist" / f"Utisoft-CFTV-Manager-{version}-linux-x64.run"
        target.parent.mkdir(exist_ok=True)
        data = archive.read_bytes()
        target.write_bytes(HEADER.replace("@HASH@", sha256(data).hexdigest()).encode() + data)
        target.chmod(0o755)
        print(target, sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    build()
