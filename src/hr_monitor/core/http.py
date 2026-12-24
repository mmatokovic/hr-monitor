"""Small bounded HTTP client. Never log URLs with topic names."""

import random
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_BYTES = 8_000_000


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, *args):
        if req.get_method() == "POST" or req.has_header("X-access-token"):
            return None
        return super().redirect_request(req, *args)


CLIENT = build_opener(SafeRedirect)


def delay(header, attempt):
    if header:
        try:
            if header.isdigit():
                return int(header)
            return max(
                0,
                (parsedate_to_datetime(header) - datetime.now(UTC)).total_seconds(),
            )
        except (ValueError, TypeError, OverflowError):
            pass
    return 2 ** (attempt + 1) + random.random()


def request(url, data=None, headers=None):
    req = Request(
        url,
        data=data,
        headers={
            "User-Agent": "hr-monitor/0.1 (+https://github.com/mmatokovic/hr-monitor)",
            **(headers or {}),
        },
    )
    for attempt in range(3):
        wait_header = None
        try:
            with CLIENT.open(req, timeout=20) as response:
                body = response.read(MAX_BYTES + 1)
                if len(body) > MAX_BYTES:
                    raise ValueError("Oversize response")
                return body
        except HTTPError as exc:
            code = exc.code
            wait_header = exc.headers.get("Retry-After") if exc.headers else None
            exc.close()
            reason = f"HTTP {code}"
            if code not in {408, 425, 429, 500, 502, 503, 504}:
                raise RuntimeError(reason) from None
        except (OSError, HTTPException) as exc:
            reason = type(exc).__name__
        wait = delay(wait_header, attempt)
        if attempt == 2 or wait > 60:
            raise RuntimeError(reason)
        time.sleep(wait)
