#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then echo "Сначала прочитайте START.md и откройте Prepare Offline.command"; exit 1; fi
.venv/bin/python -I preflight.py installed
exec .venv/bin/python -B -m optimizer.server --safari
