"""Numeração persistente de atualizações da aplicação local."""
import hashlib
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from .config import ROOT


def fingerprint(root: Path):
    app = root / "app"
    files = [root / "requirements.txt"]
    files.extend(app.rglob("*.py"))
    files.extend(path for path in (app / "static").rglob("*")
                 if path.is_file() and not path.name.startswith("."))
    digest = hashlib.sha256()
    for path in sorted(files, key=lambda f: f.relative_to(root).as_posix()):
        data = path.read_bytes()
        if path.suffix in {".py", ".js", ".css", ".html", ".svg", ".txt"}:
            data = data.replace(b"\r\n", b"\n")
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(data).digest())
    return digest.hexdigest()


def update_version(root=ROOT):
    path = root / "version.json"
    signature = fingerprint(root)
    version = "1.0.0"
    if path.exists():
        previous = json.loads(path.read_text(encoding="utf-8"))
        version = previous["version"]
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            raise ValueError("Versão inválida em version.json")
        if previous["fingerprint"] == signature:
            return version
        base, patch = version.rsplit(".", 1)
        version = f"{base}.{int(patch) + 1}"

    record = {"version": version, "fingerprint": signature}
    with NamedTemporaryFile("w", encoding="utf-8", dir=root, prefix=".tmp_", delete=False) as tmp:
        json.dump(record, tmp, indent=2)
        tmp.write("\n")
    Path(tmp.name).replace(path)
    return version


if __name__ == "__main__":
    print(update_version())
