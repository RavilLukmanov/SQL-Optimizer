"""Loopback only. No submitted SQL or plan is persisted/executed."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
import subprocess
import sys
import threading
from dataclasses import asdict

from . import bench
from .validation import read_json
from .catalog import QUERY, SAMPLE
from .cases import CASES
from .xplan import EXAMPLE

ROOT = Path(__file__).resolve().parents[1]
ASSETS = {"/evidence.js": ("evidence.js","text/javascript"), "/": ("index.html", "text/html"), "/ui.js": ("ui.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}
LIMIT = 96 * 1024
SLOTS = threading.BoundedSemaphore(2)
LAB = threading.BoundedSemaphore(1)


def dispatch(path, value):
    if not isinstance(value, dict):
        raise ValueError("Нужен JSON-объект.")
    if path == "/run" and value.keys() == {"id"}:
        if not LAB.acquire(False):
            raise ValueError("Уже идёт измерение.")
        try:
            return bench.run(value["id"])
        finally:
            LAB.release()
    fields = {"/review":{"sql","schema","dialect","plan"}, "/import":{"fmt","raw"}, "/plans":{"before","after"}, "/verify":{"before","after"}, "/sql": {"sql","schema","dialect"}, "/plan": {"plan","schema"}}
    if path=="/verify" and "confirmed" in value:
        fields[path].add("confirmed")
    if path not in fields or value.keys() != fields[path] or not all(isinstance(v,str) for v in value.values()):
        raise ValueError("Неизвестный режим или неверные поля. Выполнение произвольного SQL запрещено.")
    try:
        job = subprocess.run([sys.executable, "-B", "-m", "optimizer.static_worker", path],
                             input=json.dumps(value), text=True, capture_output=True, timeout=5,
                             check=True, cwd=ROOT)
        return json.loads(job.stdout)
    except (ValueError, subprocess.SubprocessError):
        raise ValueError("Не проверено. Не удалось завершить разбор. Сократите текст или проверьте синтаксис.") from None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, value, code=200, mime="application/json"):
        body = value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=True).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime+"; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def authorized(self):
        port = str(self.server.server_port)
        host = self.headers.get("Host")
        return (host in ("127.0.0.1:" + port, "localhost:" + port) and
                self.headers.get("Origin", "http://" + host) == "http://" + host and
                self.headers.get("Sec-Fetch-Site","same-origin") in ("same-origin","none"))

    def do_GET(self):
        if not self.authorized():
            return self.send({},403)
        if self.path == "/dictionary":
            return self.send(dict(sql=(ROOT/"docs/dictionary.sql").read_text()))
        if self.path == "/examples":
            return self.send(dict(sql=QUERY, schema=SAMPLE, plan=EXAMPLE,
                                  cases={k:asdict(c) for k,c in CASES.items()}))
        if self.path not in ASSETS:
            return self.send({},404)
        name,mime = ASSETS[self.path]
        self.send((ROOT/"web"/name).read_bytes(),mime=mime)

    def do_POST(self):
        if (not self.authorized() or self.headers.get("X-Workbench") != "1" or
                self.headers.get_content_type() != "application/json" or "Transfer-Encoding" in self.headers):
            return self.send({},403)
        if not SLOTS.acquire(False):
            return self.send({"error":"Сервер занят."},429)
        try:
            length = int(self.headers.get("Content-Length","0"))
            if not 0 < length <= LIMIT:
                return self.send({"error":"Нужен непустой JSON до 96 КиБ вместе с SQL, планами и схемой. Оставьте только нужные таблицы."},413)
            data = read_json(self.rfile.read(length))
            self.send(dispatch(self.path, data))
        except (json.JSONDecodeError,UnicodeError,RecursionError):
            self.send({"error":"Некорректный JSON."},400)
        except ValueError as exc:
            self.send({"error":str(exc)},400)
        finally:
            SLOTS.release()


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True
    def server_bind(self):
        # HTTPServer normally performs a reverse DNS lookup at startup.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(8)
        return sock, addr


if __name__ == "__main__":
    with LocalServer(("127.0.0.1", 8765), Handler) as server:
        runtime = ROOT / ".runtime"
        runtime.mkdir(exist_ok=True)
        (runtime / "server.pid").write_text(str(os.getpid()) + "\n")
        if "--safari" in sys.argv and sys.platform == "darwin":
            subprocess.Popen(["/usr/bin/open", "-a", "Safari", "http://127.0.0.1:8765/"])
        print("http://127.0.0.1:8765/   Ctrl+C — остановить", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
