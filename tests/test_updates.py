"""Exercise the real HTTP encoder/parser with in-memory transport only."""

import http.client as http
import io
import json
import os
import socket
import ssl
import sys
import unittest
from unittest.mock import patch

from verid import updates


PAGE = "https://github.com/Zeruik/verid/releases/"
API = "https://api.github.com/repos/Zeruik/verid/releases/"


def release(tag="v0.2.0", **fields):
    data = {
        "id": 123,
        "url": API + "123",
        "html_url": PAGE + "tag/" + tag,
        "tag_name": tag,
        "published_at": "2026-01-02T03:04:05Z",
        "draft": False,
        "prerelease": False,
    }
    return {**data, **fields}


class MemorySocket:
    """One response behind HTTPConnection.send and HTTPResponse.begin."""

    def __init__(self, body):
        self.stream = io.BytesIO(body)
        self.sent = bytearray()
        self.closed = False

    def makefile(self, mode):
        if mode != "rb":
            raise AssertionError("Expected a read-only response")
        return self.stream

    def sendall(self, data):
        self.sent.extend(data)

    def close(self):
        self.closed = True


class UpdateTests(unittest.TestCase):
    def setUp(self):
        # A missed stub is a test failure, never a request to an actual server.
        for name in ("getaddrinfo", "create_connection"):
            self.enterContext(patch.object(socket, name, side_effect=AssertionError("network disabled")))
        for name in ("connect", "connect_ex"):
            self.enterContext(patch.object(socket.socket, name, side_effect=AssertionError("no real transport")))
        self.trust = self.enterContext(patch.object(ssl.SSLContext, "load_default_certs", autospec=True))
        self.enterContext(patch.object(ssl, "create_default_context", side_effect=AssertionError("implicit TLS logs")))
        self.enterContext(patch.dict(os.environ, {
            "HTTPS_PROXY": "https://proxy.invalid",
            "GITHUB_TOKEN": "synthetic-test-marker",
            "SSLKEYLOGFILE": "unused-test-marker",
        }))

    def send(self, data=None, *, current="0.1.0", code=200, mime="application/json; charset=utf-8",
             headers=None, length="auto"):
        if data is None:
            data = release()
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        lines = [f"HTTP/1.1 {code} Test", "Connection: close"]
        if mime is not None:
            lines.append(f"Content-Type: {mime}")
        if length is not None:
            lines.append(f"Content-Length: {len(body) if length == 'auto' else length}")
        lines.extend(f"{name}: {value}" for name, value in (headers or {}).items())
        transport = MemorySocket(("\r\n".join(lines) + "\r\n\r\n").encode("ascii") + body)
        connections = []

        def connect(connection):
            connections.append(connection)
            connection.sock = transport

        with patch.object(http.HTTPSConnection, "connect", connect):
            result = updates.check_update(current, consent=True)
        self.assertEqual(len(connections), 1)
        connection = connections[0]
        self.assertEqual((connection.host, connection.port), ("api.github.com", 443))
        self.assertGreater(connection.timeout, 0)
        self.assertLessEqual(connection.timeout, 5)
        context = connection._context
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertIsNone(getattr(context, "keylog_filename", None))
        self.assertTrue(transport.closed)
        self.assertTrue(transport.stream.closed)
        self.wire = transport.sent.decode("ascii")
        self.assertEqual(result["current"], current)
        self.assertLess(len(json.dumps(result, allow_nan=False)), 512)
        return result

    def test_requires_a_new_literal_opt_in(self):
        with patch.object(updates, "_request") as request:
            self.assertEqual(updates.check_update("0.1.0"), {"current": "0.1.0", "status": "disabled"})
            for value in (None, False, 1, "true", ["yes"], object()):
                self.assertEqual(updates.check_update("0.1.0", consent=value)["status"], "disabled")
            request.assert_not_called()
        self.send()
        self.assertEqual(updates.check_update("0.1.0")["status"], "disabled")
        self.assertEqual(self.trust.call_count, 1)

    def test_invalid_local_versions_never_leave_the_process(self):
        for local in (None, 0, True, "", "v1.2.3", "0.1", "01.2.3", "1.０.3", "1.2.3\n",
                      "1.2.3+x", "1.2.3-rc.1", "9" * 65 + ".1.1", "private marker"):
            with self.subTest(local=local):
                self.assertEqual(updates.check_update(local, consent=True), {"status": "unsupported"})
        self.trust.assert_not_called()

    def test_exact_get_no_credentials_proxy_identity_body_or_installed_version(self):
        self.send(current="11.23.37")
        lines = self.wire.split("\r\n")
        self.assertEqual(lines[0], "GET /repos/Zeruik/verid/releases/latest HTTP/1.1")
        self.assertCountEqual(lines[1:], [
            "Host: api.github.com", "Accept: application/vnd.github+json",
            "Accept-Encoding: identity", "User-Agent: Verid",
            "X-GitHub-Api-Version: 2026-03-10", "Connection: close", "", "",
        ])
        self.assertEqual(self.trust.call_args.args[1], ssl.Purpose.SERVER_AUTH)
        before = self.wire
        self.send(current="2.0.0")
        self.assertEqual(self.wire, before)

    def test_numeric_comparison_and_safe_built_link(self):
        for local, tag, status in [
            ("0.9.20", "v0.10.0", "available"),
            ("0.1.0", "0.1.0", "current"),
            ("1.0.0", "v0.99.99", "ahead"),
            ("1.2.3", "1.2.4", "available"),
        ]:
            with self.subTest(tag=tag):
                data = release(tag, body="<script>untrusted</script>", name="ignored",
                               assets=[{"browser_download_url": "https://other.invalid"}])
                result = self.send(data, current=local)
                self.assertEqual(result, {
                    "current": local, "status": status, "latest": tag.removeprefix("v"),
                    "url": PAGE + "tag/" + tag,
                })
        legacy = self.send(release(html_url=PAGE + "v0.2.0"))
        self.assertEqual(legacy["url"], PAGE + "tag/v0.2.0")

    def test_release_must_be_a_published_non_draft_non_prerelease(self):
        for key in release():
            data = release()
            del data[key]
            with self.subTest(missing=key):
                self.assertEqual(self.send(data)["status"], "invalid_response")
        for replacement in (
            {"draft": True}, {"draft": 0}, {"prerelease": None}, {"prerelease": "false"},
            {"prerelease": True}, {"tag_name": ["v1.2.3"]}, {"id": True}, {"id": -1},
            {"id": 0}, {"id": 2**63}, {"id": 124}, {"published_at": None},
            {"published_at": "2026-02-30T00:00:00Z"}, {"published_at": "not a date"},
        ):
            with self.subTest(fields=replacement):
                self.assertEqual(self.send(release(**replacement))["status"], "invalid_response")

    def test_tag_is_ascii_dotted_decimal_and_nothing_else(self):
        for tag in ("", "v1", "1.2", "1.2.3.4", "1.02.3", "v1.2.03", "v１.2.3", "V1.2.3",
                    " 1.2.3", "1.2.3\n", "vv1.2.3", "v1.2.3+build", "1.2.3-beta",
                    "v1.2.3/other", "1.2.3#data", "0." + "7" * 5000 + ".0"):
            with self.subTest(tag=tag[:80]):
                self.assertEqual(self.send(release(tag)), {"current": "0.1.0", "status": "unsupported"})

    def test_never_echo_an_untrusted_link(self):
        for url in ("https://github.com.example.invalid/Zeruik/verid/releases/tag/v0.2.0",
                    "https://github.com@other.invalid/Zeruik/verid/releases/tag/v0.2.0",
                    "https://github.com/Zeruik/else/releases/tag/v0.2.0", "javascript:void(0)",
                    PAGE + "tag/v0.2.0?file=1", PAGE + "tag/v0.2.0#x", PAGE + "tag/0.2.0",
                    PAGE + "tag/v0.2.0/", PAGE + "tag/v0.2.0\n", PAGE + "tag/v0.2.%30", None):
            with self.subTest(url=url):
                self.assertEqual(self.send(release(html_url=url)), {"current": "0.1.0", "status": "invalid_response"})
        self.assertEqual(self.send(release(url=API + "124"))["status"], "invalid_response")

    def test_http_statuses_no_redirect_and_no_retry(self):
        for code, status in ((204, "invalid_response"), (301, "invalid_response"), (302, "invalid_response"),
                             (307, "invalid_response"), (308, "invalid_response"), (401, "unavailable"),
                             (403, "unavailable"), (404, "not_found"), (410, "unsupported"),
                             (500, "unavailable"), (502, "unavailable")):
            with self.subTest(code=code):
                result = self.send({"message": "private marker"}, code=code,
                                   headers={"Location": "https://other.invalid"})
                self.assertEqual(result, {"current": "0.1.0", "status": status})

    def test_rate_hints_never_retry_or_copy_error_text(self):
        for code, headers, delay in (
            (429, {}, 60),
            (429, {"Retry-After": "37"}, 37),
            (403, {"Retry-After": "75"}, 75),
            (403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1100"}, 100),
            (429, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1100", "Retry-After": "14"}, 100),
            (429, {"Retry-After": "private marker"}, 60),
            (429, {"Retry-After": "8" * 1000}, 60),
            (403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "900"}, 60),
            (403, {}, 60),
        ):
            with self.subTest(code=code, headers=headers), patch.object(updates.time, "time", return_value=1000):
                result = self.send({"message": "Secondary rate limit, private marker"}, code=code, headers=headers)
                self.assertEqual(result, {"status": "rate_limited", "current": "0.1.0", "retry_after": delay})

    def test_bounded_json_only_and_strict_framing(self):
        sample = json.dumps(release()).encode()
        full = sample.ljust(updates._LIMIT, b" ")
        self.assertEqual(self.send(full, mime="application/vnd.github+json")["status"], "available")
        self.assertEqual(self.send(sample, length=None)["status"], "available")
        framed = f"{len(sample):x}\r\n".encode() + sample + b"\r\n0\r\n\r\n"
        chunked = {"Transfer-Encoding": "chunked"}
        self.assertEqual(self.send(framed, length=None, headers=chunked)["status"], "available")
        for data, arguments in (
            (full + b" ", {}), (full + b" ", {"length": None}),
            (sample, {"length": len(sample) + 1}), (sample, {"length": -2}),
            (sample, {"length": "8" * 1000}), (sample, {"headers": {"Content-Length": str(len(sample))}}),
            (sample, {"mime": "text/html"}), (sample, {"mime": None}),
            (sample, {"headers": {"Content-Encoding": "gzip"}}),
            (sample, {"headers": {"Transfer-Encoding": "other"}, "length": None}),
            (framed, {"headers": chunked}),
            (b"", {}), (b"\xff", {}), (b"null", {}), (b"[]", {}),
            (b'{"draft":true,' + sample[1:], {}), (b'{"n":NaN,' + sample[1:], {}),
            (b"[" * 3000 + b"]" * 3000, {}),
        ):
            with self.subTest(size=len(data), args=arguments):
                self.assertEqual(self.send(data, **arguments)["status"], "invalid_response")

    def test_offline_certificate_and_transport_failures_are_redacted(self):
        for error, status in (
            (ssl.SSLCertVerificationError("private marker"), "certificate_error"),
            (TimeoutError("private marker"), "offline"),
            (socket.gaierror("private marker"), "offline"),
            (ConnectionResetError("private marker"), "offline"),
            (http.BadStatusLine("private marker"), "invalid_response"),
        ):
            with self.subTest(error=type(error).__name__), patch.object(http.HTTPSConnection, "connect", side_effect=error):
                self.assertEqual(updates.check_update("1.0.0", consent=True), {"status": status, "current": "1.0.0"})
        self.trust.side_effect = OSError("private marker")
        self.assertEqual(updates.check_update("1.0.0", consent=True)["status"], "certificate_error")

    def test_tls_verification_is_mandatory(self):
        for hostname, mode in ((False, ssl.CERT_REQUIRED), (True, ssl.CERT_NONE)):
            with self.subTest(hostname=hostname, mode=mode), patch.object(ssl, "SSLContext") as make_context:
                context = make_context.return_value
                context.check_hostname, context.verify_mode = hostname, mode
                result = updates.check_update("1.2.3", consent=True)
                self.assertEqual(result, {"current": "1.2.3", "status": "certificate_error"})

    def test_no_response_requested_if_connect_and_send_used_the_budget(self):
        with patch.object(updates.time, "monotonic", side_effect=[100, 106]), \
                patch.object(http.HTTPSConnection, "request") as send, \
                patch.object(http.HTTPSConnection, "getresponse") as response:
            self.assertEqual(updates.check_update("1.2.3", consent=True)["status"], "offline")
            send.assert_called_once()
            response.assert_not_called()

    def test_missing_tls_support_and_elapsed_read_budget(self):
        with patch.dict(sys.modules, {"ssl": None}):
            self.assertEqual(updates.check_update("0.1.0", consent=True)["status"], "unsupported")
        with patch.object(updates.time, "monotonic", side_effect=[100, 101, 102, 106]):
            self.assertEqual(self.send()["status"], "offline")


if __name__ == "__main__":
    unittest.main()
