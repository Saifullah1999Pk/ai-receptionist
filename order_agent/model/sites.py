"""A shop's list of websites that may start talk-to-order calls with its widget (spec 024 FR-001).

Each is a website origin, as a browser sends it in ``Origin``: a scheme, a host and an optional port, nothing more.
``https://`` only, except ``http://localhost`` and ``http://127.0.0.1`` for a developer testing on their own machine.
``canonical_origin`` makes one plain (lower case, no trailing slash) or says why it is not one, so the web head can
compare a browser's ``Origin`` with the list exactly. The list lives in the shop's folder, ``sites.yaml``.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from order_agent.model.package import explain

MAX_SITES = 20
SITES_FILE = "sites.yaml"
_LOCAL = frozenset({"localhost", "127.0.0.1"})
_HOST = re.compile(r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_EXAMPLE = "a website origin like https://shop.example.com"


def canonical_origin(text: str) -> str:
    """``text`` as a browser would send it in ``Origin``, or ValueError saying why it is not a website origin."""
    given = (text or "").strip()
    if "://" not in given:
        raise ValueError(f"{given!r} is not {_EXAMPLE}")
    try:
        parts = urlsplit(given)
        port = parts.port
    except ValueError:
        raise ValueError(f"{given!r}: the port must be a number from 1 to 65535") from None
    scheme, host = parts.scheme.lower(), (parts.hostname or "")
    if host and not host.isascii():  # a name in other letters: as the browser sends it in Origin (punycode)
        if any(c in host for c in "\u00df\u03c2\u200c\u200d"):  # Python's IDNA 2003 and browsers differ on these
            raise ValueError(f"{given!r}: write this name in its xn-- form, as the browser's address bar shows it")
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError:
            raise ValueError(f"{given!r} is not {_EXAMPLE}") from None
    if parts.username is not None or parts.password is not None:
        raise ValueError(f"{given!r}: no user name or password in a website origin")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError(f"{given!r}: no path, only the website (like https://shop.example.com)")
    if not host or not _HOST.match(host) or " " in parts.netloc:
        raise ValueError(f"{given!r} is not {_EXAMPLE}")
    if scheme != "https" and not (scheme == "http" and host in _LOCAL):
        raise ValueError(f"{given!r}: https only (http only for localhost, for testing)")
    if port is not None and not 1 <= port <= 65535:
        raise ValueError(f"{given!r}: the port must be a number from 1 to 65535")
    if (scheme, port) in (("https", 443), ("http", 80)):
        port = None  # a browser never sends the default port
    return f"{scheme}://{host}" + (f":{port}" if port is not None else "")


class Sites(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    allowed_sites: tuple[str, ...] = Field(default=())

    @field_validator("allowed_sites", mode="before")
    @classmethod
    def _plain(cls, value: object) -> object:
        if not isinstance(value, (list, tuple)):
            return value
        found: list[str] = []
        for text in value:
            if not isinstance(text, str):
                raise ValueError(f"{text!r} is not {_EXAMPLE}")
            origin = canonical_origin(text)
            if origin not in found:
                found.append(origin)
        if len(found) > MAX_SITES:
            raise ValueError(f"at most {MAX_SITES} websites")
        return tuple(found)


def check_sites(data: object) -> list[str]:
    """A list of websites as given (a shops folder's ``sites.yaml``, or the admin's list), made plain; ValueError with
    a plain reason when it is not one."""
    try:
        return list(Sites.model_validate(data).allowed_sites)
    except ValidationError as exc:
        raise ValueError(explain(exc)) from None
