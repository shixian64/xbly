"""Offline smoke test: one loopback Caddy, one synthetic upstream, no Docker.

Provide a locally verified Caddy binary. No production socket or config reload.
"""
from __future__ import annotations

import argparse
import gzip
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import time


ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
ASSETS = ("app.js", "message-delivery.js", "app.css")


class Origin(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        body = b'{"ok":true}'
        mime = "application/json"
        status = 200
        if path in {f"/static/{asset}" for asset in ASSETS}:
            body = (ROOT / "bbw_web" / path.lstrip("/")).read_bytes()
            mime = "text/javascript" if path.endswith(".js") else "text/css"
        elif path == "/api/im/messages":
            status = 502
            body = b'{"ok":false}'
        elif path == "/api/im/conversations":
            body = b'{"ok":true,"items":[]}' + b" " * 2048
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args: object) -> None:
        pass


def check(caddy: Path, config: str, origin_port: int, directory: str) -> None:
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
    config = config.replace("admin unix//tmp/caddy-admin.sock", "admin off\n\tpersist_config off")
    config = config.replace("\n:8000 {", f"\nhttp://{HOST}:{port} {{\n\tbind {HOST}")
    if "admin off" not in config or f"bind {HOST}" not in config:
        raise RuntimeError("Expected the standard backend template")
    env = {**os.environ, "BACKEND_UPSTREAMS": f"{HOST}:{origin_port}",
           "XDG_DATA_HOME": directory, "XDG_CONFIG_HOME": directory, "APPDATA": directory}
    config_path = Path(directory) / "Caddyfile"
    config_path.write_text(config, encoding="utf-8")
    process = subprocess.Popen(
        [str(caddy), "run", "--config", str(config_path), "--adapter", "caddyfile"],
        env=env, cwd=directory, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )

    def get(path: str, encoding: str = "gzip") -> tuple[int, str, bytes]:
        conn = HTTPConnection(HOST, port, timeout=8)
        try:
            conn.request("GET", path, headers={"Accept-Encoding": encoding})
            response = conn.getresponse()
            return response.status, response.getheader("Content-Encoding", ""), response.read()
        finally:
            conn.close()

    try:
        until = time.monotonic() + 8
        while True:
            if process.poll() is not None:
                raise RuntimeError(process.stderr.read().decode("utf-8", "replace")[-1000:])
            try:
                if get("/readyz")[0] == 200:
                    break
            except OSError:
                pass
            if time.monotonic() > until:
                raise TimeoutError("Local Caddy not ready")
            time.sleep(.05)
        assert get("/internal/test")[0] == 404
        for filename in ASSETS:
            path = "/static/" + filename + "?v=local"
            raw = (ROOT / "bbw_web" / "static" / filename).read_bytes()
            status, encoding, body = get(path)
            print(filename, "raw", len(raw), "wire", len(body), "encoding", encoding or "identity")
            assert status == 200 and encoding == "gzip" and gzip.decompress(body) == raw
            assert get(path, "identity") == (200, "", raw)
        for _ in range(3):
            assert get("/api/im/messages")[0] == 502
            start = time.monotonic()
            status, encoding, _body = get("/api/im/conversations")
            elapsed = time.monotonic() - start
            print("after 502: conversations", status, "in", round(1000 * elapsed, 1), "ms")
            assert status == 200 and encoding == "" and elapsed < 2
    finally:
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=4)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        process.stderr.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--caddy", type=Path, required=True)
    args = parser.parse_args()
    config = (ROOT / "docker" / "Caddyfile.backend").read_text(encoding="utf-8")
    with TemporaryDirectory() as tmp, ThreadingHTTPServer((HOST, 0), Origin) as origin:
        thread = Thread(target=origin.serve_forever, daemon=True)
        thread.start()
        try:
            check(args.caddy.resolve(strict=True), config, origin.server_port, tmp)
        finally:
            origin.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
