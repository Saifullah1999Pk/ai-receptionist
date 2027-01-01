"""Spec 021: signed sessions (FR-006; data-model.md Identity)."""

import pytest

from order_agent.shops.accounts import Identity
from order_agent.shops.sessions import SESSION_HOURS, Sessions

SECRET = "s" * 40


def test_a_session_reads_back_as_issued():
    sessions = Sessions(SECRET, clock=lambda: 1000.0)
    token = sessions.issue(Identity("sara.k", "owner", "corner_cafe", "abc123"))
    who = sessions.read(token)
    assert who == Identity("sara.k", "owner", "corner_cafe", "abc123")


def test_a_changed_token_another_key_or_an_old_one_is_refused():
    sessions = Sessions(SECRET, clock=lambda: 1000.0)
    token = sessions.issue(Identity("sara.k", "owner", "corner_cafe", "abc123"))
    body, _, signature = token.partition(".")
    assert sessions.read(body + "x." + signature) is None
    assert sessions.read(token[:-1] + ("A" if token[-1] != "A" else "B")) is None
    assert Sessions("t" * 40, clock=lambda: 1000.0).read(token) is None
    later = Sessions(SECRET, clock=lambda: 1000.0 + SESSION_HOURS * 3600 + 1)
    assert later.read(token) is None
    for junk in ("", "abc", "a.b.c", None):
        assert sessions.read(junk) is None


def test_a_short_secret_is_refused():
    with pytest.raises(ValueError, match="32"):
        Sessions("short")
