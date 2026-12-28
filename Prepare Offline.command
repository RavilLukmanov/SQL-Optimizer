#!/bin/sh
set -eu
cd "$(dirname "$0")"
py=$(command -v python3.12 || true)
if [ -z "$py" ]; then py=/opt/homebrew/bin/python3.12; fi
if [ ! -x "$py" ]; then echo 'Не найден CPython 3.12 arm64. См. START.md.'; exit 1; fi
if [ -e .venv ]; then echo 'Среда уже существует. Используйте новую распаковку.'; exit 1; fi
"$py" -I preflight.py
export PIP_CONFIG_FILE=/dev/null
"$py" -I -m venv .venv
.venv/bin/python -I -m pip --isolated install --disable-pip-version-check --no-index --no-cache-dir --only-binary=:all: --no-deps ./wheels/*.whl
.venv/bin/python -I preflight.py installed
echo 'Готово. Откройте SQL Optimizer.command.'
