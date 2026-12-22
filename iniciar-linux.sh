#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "$0")"
umask 077
if [[ ! -x .venv/bin/python ]]; then
  echo "Execute primeiro bash instalar-linux.sh" >&2
  exit 1
fi
echo "Assim que o servidor iniciar, abra http://127.0.0.1:8787/ neste computador."
exec .venv/bin/python -m app.main
