"""Loopback-only HTTP shell for the local reviewer."""
from __future__ import annotations

import hmac
import json
import secrets
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__
from .ledger import Problem, canonical, is_link
from .previews import PreviewCache
from .service import perform

STATIC = Path(__file__).with_name("static")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
         ".ico": "image/x-icon"}
BINARY = {"image": "image/png", "raw": "application/octet-stream", "chart": "image/svg+xml",
          "export": "application/zip"}
ACTIONS = frozenset(("state", "focus", "check", "reconcile", "impact", "inspect-brief", "inspect-tree", "inspect-link", "inspect-lab", "inspect-lineage", "inspect-impact", "recovery", "preview", "compare", "image", "raw", "chart", "export",
                     "create", "run", "import", "select", "claim", "require", "mirror", "history", "updates", "summary", "slice", "inspect-slice", "column", "inspect-column",
                     "revise", "undo", "review", "save-stat", "toggle-stat", "recheck-stat", "lineage"))
POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; "
          "connect-src 'self'; font-src 'self'; frame-ancestors 'none'; object-src 'none'; "
          "base-uri 'none'; form-action 'none'")
MAX_REQUEST = 12 * 1024 * 1024


def _object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise Problem("bad_request")
        obj[key] = value
    return obj


def _reject(_):
    raise Problem("bad_request")


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True
    request_queue_size = 16

    def __init__(self, path: Path, *, port: int = 0, readonly=False):
        self.path = path
        self.readonly = readonly
        self.preview_cache = PreviewCache()
        self.key = secrets.token_urlsafe(32)
        self.slots = threading.BoundedSemaphore(12)
        self.workers = threading.BoundedSemaphore(2)
        self.files = {}
        for p in STATIC.rglob("*"):
            if (p.suffix not in TYPES or not p.is_file() or is_link(p)
                    or not p.resolve().is_relative_to(STATIC.resolve())):
                continue
            self.files["/" + p.relative_to(STATIC).as_posix()] = p
        self.files["/"] = self.files["/index.html"]
        super().__init__(("127.0.0.1", port), Handler)
        self.authority = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.authority

    @property
    def url(self):
        return self.origin + "/#" + self.key

    def server_close(self):
        super().server_close()
        self.preview_cache.clear()

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        request.settimeout(15)
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        # Never put request headers, filenames, capabilities or local paths into a log.
        pass


class Handler(BaseHTTPRequestHandler):
    server_version = "Verid/" + __version__
    sys_version = ""
    protocol_version = "HTTP/1.0"

    def log_message(self, *args):
        pass

    def send_error(self, code, message=None, explain=None):
        self.respond(code, canonical({"error": "http_error"}))

    def respond(self, status, body, mime="application/json; charset=utf-8", attachment=False):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Content-Security-Policy", POLICY)
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
        self.send_header("X-Content-Type-Options", "nosniff")
        if attachment:
            self.send_header("Content-Disposition", "attachment")
        self.send_header("Connection", "close")
        self.close_connection = True
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _host_ok(self):
        return (self.client_address[0] == "127.0.0.1"
                and self.headers.get_all("Host") == [self.server.authority])

    def do_GET(self):
        if not self._host_ok():
            self.respond(403, canonical({"error": "origin"}))
            return
        path = self.server.files.get(self.path)
        if path is None:
            self.respond(404, canonical({"error": "not_found"}))
            return
        self.respond(200, path.read_bytes(), TYPES[path.suffix])

    do_HEAD = do_GET

    def _authorized(self):
        keys = self.headers.get_all("X-Verid-Key") or []
        return (self._host_ok() and self.headers.get_all("Origin") == [self.server.origin]
                and self.headers.get("Sec-Fetch-Site", "same-origin") == "same-origin"
                and len(keys) == 1 and keys[0].isascii()
                and hmac.compare_digest(keys[0], self.server.key))

    def _read(self, action):
        if not self._authorized():
            raise Problem("unauthorized", 403)
        if action not in ACTIONS:
            raise Problem("unknown_action", 404)
        if (self.headers.get_all("Content-Type") != ["application/json"]
                or "Transfer-Encoding" in self.headers or "Content-Encoding" in self.headers):
            raise Problem("json_required", 415)
        sizes = self.headers.get_all("Content-Length") or []
        if len(sizes) != 1 or not sizes[0].isascii() or not sizes[0].isdecimal() or len(sizes[0]) > 9:
            raise Problem("bad_request")
        size = int(sizes[0])
        limit = MAX_REQUEST if action in ("import", "inspect-lineage", "inspect-impact", "inspect-lab", "inspect-link", "inspect-tree", "inspect-brief") else 32768
        if not 0 < size <= limit:
            raise Problem("upload_limit", 413)
        raw = self.rfile.read(size)
        if len(raw) != size:
            raise Problem("bad_request")
        try:
            return json.loads(raw.decode("utf-8"), object_pairs_hook=_object, parse_constant=_reject)
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise Problem("bad_request") from exc

    def do_POST(self):
        action = self.path[5:] if self.path.startswith("/api/") else ""
        try:
            data = self._read(action)
            if not self.server.workers.acquire(blocking=False):
                raise Problem("busy", 503)
            try:
                response = perform(self.server.path, action, data, readonly=self.server.readonly,
                                   preview_cache=self.server.preview_cache)
            finally:
                self.server.workers.release()
            if action in BINARY:
                self.respond(200, response, BINARY[action], action in ("raw", "export"))
            else:
                self.respond(200, canonical(response))
        except Problem as exc:
            self.respond(exc.status, canonical({"error": exc.code}))
        except sqlite3.Error:
            self.respond(409, canonical({"error": "storage_error"}))
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception:
            self.respond(500, canonical({"error": "internal_error"}))
