#!/bin/sh
set -eu
cd "$(dirname "$0")"
pid=$(cat .runtime/server.pid 2>/dev/null || true)
case "$pid" in ''|*[!0-9]*) echo "Нет PID приложения"; exit 1;; esac
if [ "$pid" -gt 1 ] && ps -p "$pid" -o command= | grep -Eq ' -m optimizer[.]server( --safari)?$' &&
   lsof -a -p "$pid" -d cwd -Fn | grep -Fxq "n$(pwd -P)" &&
   lsof -nP -a -p "$pid" -iTCP:8765 -sTCP:LISTEN -t | grep -Fxq "$pid"; then
  kill -TERM "$pid"
  echo 'Серверу SQL Optimizer отправлен сигнал остановки'
else
  echo 'Процесс проекта не найден. Ничего не остановлено.' >&2
  exit 1
fi
