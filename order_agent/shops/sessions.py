"""Signed sessions for the admin panel (spec 021, FR-006): a small JSON with the user, role, shop, password stamp and
expiry, and an HMAC-SHA256 of it under the server's secret. Nothing is stored on the server; a changed password
(a new stamp) or a new secret ends every older session. The holder can read a token but not change it, so it holds no
secret.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from collections.abc import Callable

from order_agent.shops.accounts import Identity

SESSION_HOURS = 12
MIN_SECRET = 32


def _encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class Sessions:
    def __init__(self, secret: str, clock: Callable[[], float] = time.time) -> None:
        if not isinstance(secret, str) or len(secret) < MIN_SECRET:
            raise ValueError(f"ORDER_AGENT_SESSION_SECRET must have at least {MIN_SECRET} characters")
        self._key = secret.encode("utf-8")
        self.clock = clock

    def _sign(self, body: str) -> str:
        return _encode(hmac.new(self._key, body.encode("ascii"), hashlib.sha256).digest())

    def issue(self, who: Identity) -> str:
        data = {"u": who.user, "r": who.role, "s": who.shop, "t": who.stamp,
                "e": int(self.clock()) + SESSION_HOURS * 3600}
        body = _encode(json.dumps(data, separators=(",", ":")).encode("utf-8"))
        return f"{body}.{self._sign(body)}"

    def read(self, token: str | None) -> Identity | None:
        """The identity in a token this server issued and that has not expired; None otherwise."""
        if not isinstance(token, str) or token.count(".") != 1:
            return None
        body, signature = token.split(".")
        try:
            if not hmac.compare_digest(self._sign(body), signature):
                return None
            data = json.loads(_decode(body))
        except (ValueError, UnicodeError):
            return None
        if not isinstance(data, dict) or not isinstance(data.get("e"), int) or data["e"] <= self.clock():
            return None
        if data.get("r") not in ("admin", "owner") or not isinstance(data.get("u"), str) or not isinstance(data.get("t"), str):
            return None
        return Identity(data["u"], data["r"], data.get("s"), data["t"])
