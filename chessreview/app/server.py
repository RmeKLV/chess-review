"""A tiny web server for the app window, on this computer only (127.0.0.1).

It serves exactly two folders: /ui/ (the app's own pages) and /reports/ (the review pages).
Nothing else, no folder listings, and no paths that climb out of those folders.
"""
from __future__ import annotations

import json
import mimetypes
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit


def _resolve(base: Path, rel: str) -> Path | None:
    if not rel or rel.endswith("/"):
        return None
    target = (base / rel).resolve()
    try:
        target.relative_to(base.resolve())
    except ValueError:
        return None
    return target if target.is_file() else None


PREFERRED_PORT = 47321  # a steady address lets the window remember settings like light/dark


class _Server(ThreadingHTTPServer):
    allow_reuse_address = False  # on Windows, reuse would let two copies share one port
    daemon_threads = True


def start(root: Path, ui_dir: Path, port: int = PREFERRED_PORT, dev_api=None, dev_events=None) -> tuple[str, callable]:
    """dev_api/dev_events: developer mode only (app.py --dev), so the UI can run in a normal browser:
    POST /api/<method> calls a public method of dev_api; GET /api/_events returns and clears dev_events."""
    mounts = {"/ui/": Path(ui_dir), "/reports/": Path(root) / "reports"}

    class Handler(BaseHTTPRequestHandler):
        def _json(self, data, status=200):
            body = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):  # noqa: N802
            # Read the request body first, always: answering before reading it makes Windows reset the connection.
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            path = unquote(urlsplit(self.path).path)
            name = path[len("/api/"):] if path.startswith("/api/") else ""
            method = getattr(dev_api, name, None) if dev_api is not None and name and not name.startswith("_") else None
            if not callable(method):
                return self.send_error(404)
            args = json.loads(body or b"[]")
            self._json(method(*args))

        def do_GET(self):  # noqa: N802 (http.server naming)
            path = unquote(urlsplit(self.path).path)
            if path == "/api/_events" and dev_events is not None:
                batch = dev_events[:]
                del dev_events[:len(batch)]
                return self._json(batch)
            for prefix, base in mounts.items():
                if path.startswith(prefix):
                    f = _resolve(base, path[len(prefix):])
                    if f:
                        data = f.read_bytes()
                        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                            ctype += "; charset=utf-8"
                        self.send_response(200)
                        self.send_header("Content-Type", ctype)
                        self.send_header("Content-Length", str(len(data)))
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        self.wfile.write(data)
                        return
            self.send_error(404)

        def log_message(self, *args):  # keep the console quiet
            pass

    try:
        httpd = _Server(("127.0.0.1", port), Handler)
    except OSError:  # taken (e.g. a second copy is open): any free port
        httpd = _Server(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, name="ui-server", daemon=True).start()

    def stop():
        httpd.shutdown()
        httpd.server_close()

    return f"http://127.0.0.1:{httpd.server_address[1]}", stop
