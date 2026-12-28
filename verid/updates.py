"""One explicitly approved read of the public stable release metadata."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime
import json
import re
import time


_HOST = "api.github.com"
_PATH = "/repos/Zeruik/verid/releases/latest"
_PAGE = "https://github.com/Zeruik/verid/releases/"
_API = "https://api.github.com/repos/Zeruik/verid/releases/"
_LIMIT = 256 * 1024
_TIMEOUT = 4.0
_COMPONENT = r"(0|[1-9][0-9]*)"
_VERSION = re.compile(r"\.".join([_COMPONENT] * 3))


def _version(value):
    if type(value) is str and len(value) <= 64:
        match = _VERSION.fullmatch(value)
        if match:
            return tuple(map(int, match.groups()))
    return None


def _object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def _reject_constant(_):
    raise ValueError("invalid JSON number")


def _json(response, deadline):
    mime = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
    encoding = response.getheader("Content-Encoding", "identity").strip().lower()
    size = response.getheader("Content-Length")
    transfer = response.getheader("Transfer-Encoding", "").strip().lower()
    if mime not in {"application/json", "application/vnd.github+json"} or encoding != "identity":
        raise ValueError("unexpected representation")
    if transfer not in {"", "chunked"} or (transfer and size is not None):
        raise ValueError("unexpected framing")
    if size is not None and (not re.fullmatch("[0-9]{1,9}", size) or int(size) > _LIMIT):
        raise ValueError("bad length")
    body = bytearray()
    while True:
        # read1 limits each buffered step. Also bound streams without Content-Length.
        chunk = response.read1(min(16384, _LIMIT + 1 - len(body)))
        if time.monotonic() > deadline:
            raise TimeoutError
        if not chunk:
            break
        body.extend(chunk)
        if len(body) > _LIMIT:
            raise ValueError("response too large")
    if size is not None and len(body) != int(size):
        raise ValueError("truncated response")
    data = json.loads(body.decode("utf-8"), object_pairs_hook=_object, parse_constant=_reject_constant)
    if type(data) is not dict:
        raise ValueError("missing release object")
    return data


def _release(data, version):
    if data.get("draft") is not False or data.get("prerelease") is not False:
        return {"status": "invalid_response"}
    tag = data.get("tag_name")
    if type(tag) is not str:
        return {"status": "invalid_response"}
    latest = tag.removeprefix("v")
    remote = _version(latest)
    if remote is None:
        return {"status": "unsupported"}
    # The documented example omits /tag/. Never return a URL taken from JSON.
    page = _PAGE + "tag/" + tag
    if data.get("html_url") not in (page, _PAGE + tag):
        return {"status": "invalid_response"}
    release_id = data.get("id")
    if type(release_id) is not int or not 0 < release_id < 2**63:
        return {"status": "invalid_response"}
    if data.get("url") != _API + str(release_id):
        return {"status": "invalid_response"}
    when = data.get("published_at")
    if type(when) is not str or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", when):
        return {"status": "invalid_response"}
    datetime.fromisoformat(when)  # Reject invalid calendar dates.
    status = "available" if remote > version else "ahead" if remote < version else "current"
    return {"status": status, "latest": latest, "url": page}


def _limit_status(response, deadline):
    retry = response.getheader("Retry-After")
    exhausted = response.getheader("X-RateLimit-Remaining") == "0"
    if response.status == 403 and not exhausted and retry is None:
        # Secondary limits can be identified only in the message. Do not display it.
        try:
            message = _json(response, deadline).get("message")
        except (ValueError, RecursionError):
            message = None
        if not isinstance(message, str) or "rate limit" not in message.lower():
            return {"status": "unavailable"}
    delays = []
    if retry and re.fullmatch("[0-9]{1,5}", retry):
        delays.append(int(retry))
    reset = response.getheader("X-RateLimit-Reset", "")
    if exhausted and re.fullmatch("[0-9]{1,10}", reset):
        delays.append(int(reset) - int(time.time()))
    delay = max(delays, default=0)
    return {"status": "rate_limited", "retry_after": delay if 0 < delay <= 86400 else 60}


def _interpret(response, version, deadline):
    status = response.status
    if status == 200:
        return _release(_json(response, deadline), version)
    if status in (403, 429):
        return _limit_status(response, deadline)
    if status == 404:
        return {"status": "not_found"}
    if status == 410:
        return {"status": "unsupported"}
    if 200 <= status < 400:
        return {"status": "invalid_response"}
    return {"status": "unavailable"}


def _request(version):
    # Keep optional networking imports out of unapproved calls and offline startup.
    try:
        import ssl
        from http.client import HTTPException, HTTPSConnection
    except ImportError:
        return {"status": "unsupported"}
    try:
        # Creating the client context explicitly avoids environment-driven TLS key logs.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_default_certs(ssl.Purpose.SERVER_AUTH)
        if ssl.HAS_ALPN:
            context.set_alpn_protocols(["http/1.1"])
        if not context.check_hostname or context.verify_mode != ssl.CERT_REQUIRED:
            return {"status": "certificate_error"}
    except (OSError, ValueError):
        return {"status": "certificate_error"}
    except NotImplementedError:
        return {"status": "unsupported"}
    deadline = time.monotonic() + _TIMEOUT
    headers = {
        "Accept": "application/vnd.github+json",
        "Accept-Encoding": "identity",
        "User-Agent": "Verid",
        "X-GitHub-Api-Version": "2026-03-10",
        "Connection": "close",
    }
    try:
        with closing(HTTPSConnection(_HOST, port=443, timeout=_TIMEOUT, context=context)) as connection:
            connection.request("GET", _PATH, headers=headers)
            if time.monotonic() > deadline:
                raise TimeoutError
            with closing(connection.getresponse()) as response:
                if time.monotonic() > deadline:
                    raise TimeoutError
                return _interpret(response, version, deadline)
    except ssl.SSLCertVerificationError:
        return {"status": "certificate_error"}
    except OSError:
        return {"status": "offline"}
    except (HTTPException, ValueError, RecursionError, OverflowError):
        return {"status": "invalid_response"}


def check_update(current: str, *, consent: bool = False) -> dict:
    """Compare a plain local version with GitHub's latest public stable release.

    Each call requires literal True. No redirects, authentication, persisted consent,
    release notes, assets, installation commands or retries are involved.
    """
    version = _version(current)
    result = {"current": current} if version is not None else {}
    if consent is not True:
        return {**result, "status": "disabled"}
    if version is None:
        return {"status": "unsupported"}
    return {**result, **_request(version)}
