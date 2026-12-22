#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "$0")"
umask 077
if ! command -v python3 >/dev/null; then
  echo "Instale o Python 3.11 ou superior com venv e pip." >&2
  exit 1
fi
exec python3 -m app.install
