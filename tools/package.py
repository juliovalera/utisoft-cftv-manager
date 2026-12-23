"""Gera dois ZIPs a partir de uma lista explícita de arquivos distribuíveis."""
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
COMMON = (
    "README.md .env.example requirements.txt version.json "
    "app/__init__.py app/autostart.py app/linux.py app/launcher.py app/windows.py app/archive.py app/config.py app/dvrip.py app/install.py "
    "app/main.py app/realtime.py app/setup.py app/stream.py app/version.py "
    "app/static/install.js app/static/manifest.webmanifest app/static/sw.js "
    "app/static/utisoft.ico app/static/utisoft-192.png app/static/utisoft-512.png "
    "app/static/archive.js app/static/help.html app/static/help.js app/static/icon.svg "
    "app/static/index.html app/static/live.js app/static/panel.js app/static/preview.js "
    "app/static/realtime.js app/static/style.css app/static/system.js "
    "app/static/vendor/hls.light.min.js app/static/vendor/LICENSE"
).split()
SCRIPTS = {
    "linux": ["instalar-linux.sh", "iniciar-linux.sh"],
    "windows": ["instalar-windows.cmd", "iniciar-windows.cmd"],
}
SOURCE = COMMON + SCRIPTS["linux"] + SCRIPTS["windows"] + (
    "tools/instalacao.yml.example tools/build_linux.py tools/linux-wheels.txt tools/build_windows.py tools/windows.nsi tools/windows-wheels.txt .gitattributes .gitignore requirements-dev.txt tools/package.py "
    "tests/test_setup.py tests/test_archive.py tests/queue_browser.py "
    "tests/test_manager.py tests/test_realtime.py tests/test_version.py "
    "tests/test_background.py tests/test_install.py tests/test_linux.py"
).split()


def package(out):
    version = json.loads((ROOT / "version.json").read_bytes())["version"]
    folder = f"Utisoft-CFTV-Manager-{version}"
    out.mkdir(exist_ok=True, parents=True)
    checksums = []
    for platform, scripts in SCRIPTS.items():
        target = out / f"{folder}-{platform}.zip"
        with ZipFile(target, "w", ZIP_DEFLATED) as archive:
            for name in COMMON + scripts:
                path = ROOT / name
                if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
                    raise ValueError(name)
                archive.write(path, f"{folder}/{name}")
        checksums.append(f"{sha256(target.read_bytes()).hexdigest()}  {target.name}")
    (out / "SHA256SUMS.txt").write_text("\n".join(checksums) + "\n", encoding="ascii")
    return checksums


if __name__ == "__main__":
    print(*package(ROOT / "dist"), sep="\n")
