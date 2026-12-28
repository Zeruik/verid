"""Exercise the real loopback boundary of our own disposable review workbench."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

from verid.ledger import canonical
from verid.server import LocalServer
from verid.service import initialize, perform

from .test_ledger import workspace


class Server(unittest.TestCase):
    def setUp(self):
        temp = workspace()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "store" / "verid.sqlite3"
        initialize(self.path, empty=True)
        self.s = LocalServer(self.path)
        self.thread = threading.Thread(target=self.s.serve_forever, kwargs={"poll_interval": 0.03}, daemon=True)
        self.thread.start()
        self.addCleanup(self.cleanup)

    def cleanup(self):
        self.s.shutdown()
        self.thread.join(timeout=3)
        self.s.server_close()

    def call(self, action="state", payload=b"{}", method="POST", *, headers=None, extra=(), path=None):
        request = http.client.HTTPConnection("127.0.0.1", self.s.server_port, timeout=8)
        self.addCleanup(request.close)
        args = {"Host": self.s.authority}
        if method == "POST":
            args.update({"X-Verid-Key": self.s.key, "Origin": self.s.origin,
                         "Content-Type": "application/json", "Content-Length": str(len(payload))})
        args.update(headers or {})
        request.putrequest(method, path or ("/api/"+action), skip_host=True, skip_accept_encoding=True)
        for k, v in (*args.items(), *extra):
            if v is not None:
                request.putheader(k, v)
        # Send only headers when a header-level rejection is expected. An unread
        # body can otherwise race a TCP close on Windows and mask the HTTP status.
        header_rejection = bool(extra or headers) or path is not None or action == "other"
        request.endheaders(payload if method == "POST" and not header_rejection else None)
        response = request.getresponse()
        content = response.read()
        self.assertNotIn(self.s.key.encode(), content)
        self.assertNotIn(str(self.path).encode(), content)
        return response.status, response.headers, content

    def test_loopback_no_referrer_no_secrets_no_cache(self):
        self.assertEqual(self.s.server_address[0], "127.0.0.1")
        self.assertEqual(self.s.url, self.s.origin + "/#" + self.s.key)
        status, h, raw = self.call(path="/", method="GET")
        self.assertEqual(status, 200)
        self.assertIn(b"Verid", raw)
        self.assertEqual(h["Referrer-Policy"], "no-referrer")
        self.assertEqual(h["Cache-Control"], "no-store")
        self.assertEqual(h["X-Frame-Options"], "DENY")
        self.assertIn("connect-src 'self'", h["Content-Security-Policy"])
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        self.assertIsNone(h.get("Access-Control-Allow-Origin"))
        self.assertEqual(self.call(path="/app.js", method="HEAD")[2], b"")
        self.assertEqual(self.call(path="/app.js", method="GET")[0], 200)
        for path in ("/api/state", "/server.py", "/.local", "/index.html?session=test", "/../ledger.py"):
            self.assertEqual(self.call(method="GET", path=path)[0], 404)
        self.assertEqual(self.call(path="/", method="GET", headers={"Host": "example.org"})[0], 403)
        status, _, raw = self.call()
        self.assertEqual((status, json.loads(raw)["study"]["id"]), (200, 1))

    def test_request_grants_are_per_launch_and_origin(self):
        with LocalServer(self.path) as second:
            self.assertNotEqual(second.key, self.s.key)
            for headers in (
                {"Host": "localhost"}, {"Origin": None}, {"Origin": second.origin},
                {"Origin": "null"}, {"X-Verid-Key": None}, {"X-Verid-Key": second.key},
                {"Sec-Fetch-Site": "cross-site"}, {"X-Verid-Key": "é"},
            ):
                status, _, raw = self.call(headers=headers)
                self.assertEqual(status, 403)
                self.assertEqual(json.loads(raw), {"error": "unauthorized"})
            for key, value in (("X-Verid-Key", self.s.key), ("Origin", self.s.origin), ("Host", self.s.authority)):
                self.assertEqual(self.call(extra=[(key, value)])[0], 403)
        self.assertEqual(self.call("other")[0], 404)

    def test_strict_json_and_request_size(self):
        for headers in ({"Content-Type": "application/x-www-form-urlencoded"}, {"Transfer-Encoding": "chunked"},
                        {"Content-Encoding": "gzip"}):
            self.assertEqual(self.call(headers=headers)[0], 415)
        for payload in (b'{"a":1,"a":2}', b'{"nested": {"b": 1, "b": 2}}', b"null", b"NaN", b"\xff", b"["*2048):
            status, _, raw = self.call(payload=payload)
            self.assertEqual(status, 400)
            self.assertEqual(json.loads(raw), {"error": "bad_request"})
        self.assertEqual(self.call(extra=[("Content-Length", "2")])[0], 400)
        self.assertEqual(self.call(headers={"Content-Length": "32769"})[0], 413)
        self.assertEqual(self.call("import", headers={"Content-Length": str(13*1024**2)})[0], 413)
        self.assertEqual(self.call(payload=canonical({"study": 2**75}))[0], 404)

    def test_mutations_and_readonly_requests(self):
        self.s.readonly = True
        before = perform(self.path, "check", {})
        self.assertTrue(json.loads(self.call()[2])["readonly"])
        self.assertEqual(self.call("create", canonical(dict(name="Second")))[0], 403)
        self.assertEqual(self.call("focus", canonical(dict(study=1)))[0], 403)
        args = dict(study=1, revision=1, consent=True)
        status, headers, raw = self.call("export", canonical(args))
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/zip")
        self.assertEqual(headers["Content-Disposition"], "attachment")
        self.assertEqual(raw[:2], b"PK")
        self.assertEqual(perform(self.path, "check", {}), before)
        self.s.readonly = False
        status, _, raw = self.call("create", canonical(dict(name="Second")))
        self.assertEqual((status, json.loads(raw)["outcome"]["created"]), (200, 2))

    def test_busy_rejects_changes_and_recovers(self):
        with self.s.workers, self.s.workers:
            status, _, raw = self.call("create", canonical(dict(name="Later")))
            self.assertEqual((status, json.loads(raw)["error"]), (503, "busy"))
        self.assertEqual(len(json.loads(self.call()[2])["studies"]), 1)

    def test_update_check_without_consent_cannot_connect(self):
        with patch("http.client.HTTPSConnection", side_effect=AssertionError):
            for choice in (False, "true", 1, None):
                self.assertEqual(json.loads(self.call("updates", canonical({"consent": choice}))[2])["status"],
                                 "disabled")
        with patch("verid.updates.check_update", return_value={"status": "offline"}) as check:
            raw = self.call("updates", canonical({"consent": True, "name": "DO-NOT-SEND"}))[2]
            self.assertEqual(json.loads(raw), {"status": "offline"})
            check.assert_called_once()
            self.assertEqual(check.call_args.kwargs, {"consent": True})
            self.assertEqual(len(check.call_args.args), 1)
