"""Spec 021: sign-ins. Passwords only as scrypt hashes, one-time passwords for new owners, a pause after five misses
(FR-004, FR-005; data-model.md Owner, Lockout)."""

from pathlib import Path

import pytest

from order_agent.shops.accounts import Accounts, AccountError, Lockout, hash_password, password_ok
from order_agent.shops.store import ShopStore

ROOT = Path(__file__).resolve().parent.parent
ADMIN = ("admin", "the-admins-long-password")
KEY = "the-session-secret-" * 2


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _accounts(tmp_path: Path, clock=None) -> Accounts:
    store = ShopStore(tmp_path / "shops", ROOT / "verticals", ROOT / "standard" / "policies.yaml")
    store.create("corner_cafe", "Corner Cafe", "PKR", "Asia/Karachi")
    store.create("tea_house", "Tea House", "PKR", "Asia/Karachi")
    return Accounts(store, ADMIN[0], ADMIN[1], lockout=Lockout(clock or Clock()), stamp_key=KEY)


def test_a_hash_is_scrypt_salted_and_checks_only_the_right_password():
    stored = hash_password("correct horse battery")
    assert stored.startswith("scrypt$") and "correct" not in stored
    assert stored != hash_password("correct horse battery")  # a new salt each time
    assert password_ok("correct horse battery", stored) and not password_ok("correct horse batterY", stored)
    assert not password_ok("x", "not-a-hash")


def test_a_new_owner_gets_a_one_time_password_and_can_sign_in(tmp_path):
    accounts = _accounts(tmp_path)
    one_time = accounts.add_owner("corner_cafe", "sara.k")
    assert len(one_time) >= 16
    access = (tmp_path / "shops" / "corner_cafe" / "access.yaml").read_text(encoding="utf-8")
    assert "sara.k" in access and one_time not in access
    who = accounts.check("sara.k", one_time)
    assert who is not None and who.role == "owner" and who.shop == "corner_cafe"
    assert accounts.owners("corner_cafe") == ["sara.k"]


@pytest.mark.parametrize("user, reason", [("ab", "3 to 40"), ("a" * 41, "3 to 40"), ("sara k", "letters"),
                                          ("admin", "already"), ("../x", "letters")])
def test_a_bad_or_taken_user_name_is_refused(tmp_path, user, reason):
    accounts = _accounts(tmp_path)
    with pytest.raises(AccountError, match=reason):
        accounts.add_owner("corner_cafe", user)


def test_a_user_name_is_unique_across_shops(tmp_path):
    accounts = _accounts(tmp_path)
    accounts.add_owner("corner_cafe", "sara.k")
    with pytest.raises(AccountError, match="already"):
        accounts.add_owner("tea_house", "Sara.K")


def test_a_removed_owner_cannot_sign_in(tmp_path):
    accounts = _accounts(tmp_path)
    one_time = accounts.add_owner("corner_cafe", "sara.k")
    accounts.remove_owner("corner_cafe", "sara.k")
    assert accounts.check("sara.k", one_time) is None and accounts.owners("corner_cafe") == []


def test_the_admin_signs_in_from_the_settings(tmp_path):
    accounts = _accounts(tmp_path)
    who = accounts.check(*ADMIN)
    assert who is not None and who.role == "admin" and who.shop is None
    assert accounts.check("admin", "wrong") is None


def test_five_misses_pause_a_user_name_for_fifteen_minutes(tmp_path):
    clock = Clock()
    accounts = _accounts(tmp_path, clock)
    one_time = accounts.add_owner("corner_cafe", "sara.k")
    for _ in range(5):
        assert accounts.check("sara.k", "wrong") is None
    with pytest.raises(AccountError, match="15 minutes"):
        accounts.check("sara.k", one_time)  # paused, even with the right password
    clock.now += 15 * 60 + 1
    assert accounts.check("sara.k", one_time) is not None


def test_an_owner_changes_their_password_and_the_old_stamp_ends(tmp_path):
    accounts = _accounts(tmp_path)
    one_time = accounts.add_owner("corner_cafe", "sara.k")
    before = accounts.check("sara.k", one_time)
    with pytest.raises(AccountError, match="12"):
        accounts.change_password("sara.k", one_time, "short")
    with pytest.raises(AccountError, match="current"):
        accounts.change_password("sara.k", "not-it", "a-new-long-password")
    accounts.change_password("sara.k", one_time, "a-new-long-password")
    after = accounts.check("sara.k", "a-new-long-password")
    assert after is not None and after.stamp != before.stamp
    assert accounts.current_stamp("sara.k") == after.stamp and accounts.current_stamp("admin") == accounts.check(*ADMIN).stamp


def test_no_admin_setting_means_no_admin(tmp_path):
    store = ShopStore(tmp_path / "shops", ROOT / "verticals", ROOT / "standard" / "policies.yaml")
    assert Accounts(store, None, None, stamp_key=KEY).check("admin", "") is None
    with pytest.raises(ValueError, match="12"):
        Accounts(store, "admin", "short", stamp_key=KEY)


# --- the review (2027-01-01)

def test_the_admins_stamp_reveals_nothing_about_the_password(tmp_path):
    import hashlib

    accounts = _accounts(tmp_path)
    stamp = accounts.check(*ADMIN).stamp
    assert stamp != hashlib.sha256(ADMIN[1].encode()).hexdigest()[: len(stamp)]
    store = ShopStore(tmp_path / "shops", ROOT / "verticals", ROOT / "standard" / "policies.yaml")
    other_key = Accounts(store, ADMIN[0], ADMIN[1], stamp_key="another-key-" * 4)
    assert other_key.check(*ADMIN).stamp != stamp


def test_misses_from_one_client_do_not_pause_another(tmp_path):
    accounts = _accounts(tmp_path)
    for _ in range(5):
        assert accounts.check("ADMIN", "wrong", client="203.0.113.9") is None
    with pytest.raises(AccountError):
        accounts.check(*ADMIN, client="203.0.113.9")
    assert accounts.check(*ADMIN, client="198.51.100.7") is not None  # the real admin elsewhere still gets in


def test_a_broken_access_file_in_one_shop_locks_no_one_else_out(tmp_path):
    accounts = _accounts(tmp_path)
    one_time = accounts.add_owner("corner_cafe", "sara.k")
    (tmp_path / "shops" / "tea_house" / "access.yaml").write_text("owners: [ {\n", encoding="utf-8")
    assert accounts.check("sara.k", one_time) is not None
    assert accounts.add_owner("corner_cafe", "omar.z")
    (tmp_path / "shops" / "tea_house" / "menu.yaml").write_bytes(b"name: \xff\n")
    assert accounts.check("sara.k", one_time) is not None


@pytest.mark.parametrize("user", ["bob\n", "sara.k\n"])
def test_a_user_name_with_a_trailing_newline_is_refused(tmp_path, user):
    with pytest.raises(AccountError, match="letters"):
        _accounts(tmp_path).add_owner("corner_cafe", user)


# --- the re-review: requests now run in threads


def _at_once(count: int, work) -> list:
    import threading

    start = threading.Barrier(count)
    results: list = [None] * count

    def run(i: int) -> None:
        start.wait()
        try:
            results[i] = work(i)
        except Exception as exc:  # noqa: BLE001 - the test looks at which
            results[i] = exc

    threads = [threading.Thread(target=run, args=(i,)) for i in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def test_owners_added_at_once_are_all_kept(tmp_path):
    accounts = _accounts(tmp_path)
    passwords = _at_once(4, lambda i: accounts.add_owner("corner_cafe", f"owner{i}"))
    assert all(isinstance(p, str) for p in passwords), passwords
    assert sorted(accounts.owners("corner_cafe")) == ["owner0", "owner1", "owner2", "owner3"]
    assert all(accounts.check(f"owner{i}", p) is not None for i, p in enumerate(passwords))


def test_one_name_added_at_once_is_added_once(tmp_path):
    accounts = _accounts(tmp_path)
    results = _at_once(4, lambda i: accounts.add_owner(("corner_cafe", "tea_house")[i % 2], "sara.k"))
    assert sum(isinstance(r, str) for r in results) == 1, results
    assert sum(isinstance(r, AccountError) for r in results) == 3, results


def test_a_broken_access_file_is_logged_once_not_on_every_request(tmp_path):
    from loguru import logger

    accounts = _accounts(tmp_path)
    one_time = accounts.add_owner("corner_cafe", "sara.k")
    (tmp_path / "shops" / "tea_house" / "access.yaml").write_text("owners: [ {\n", encoding="utf-8")
    lines: list[str] = []
    sink = logger.add(lambda message: lines.append(str(message)), level="WARNING")
    try:
        for _ in range(3):
            assert accounts.check("sara.k", one_time) is not None
            assert accounts.current_stamp("sara.k")
    finally:
        logger.remove(sink)
    assert sum("tea_house" in line for line in lines) == 1, lines


def test_the_stamp_key_must_be_given(tmp_path):
    store = ShopStore(tmp_path / "shops", ROOT / "verticals", ROOT / "standard" / "policies.yaml")
    with pytest.raises(TypeError):
        Accounts(store, ADMIN[0], ADMIN[1])  # a random key would end every session at each restart


def test_an_owners_file_in_use_for_a_moment_is_retried(tmp_path, monkeypatch):
    import order_agent.shops.store as store_module

    accounts = _accounts(tmp_path)
    real_replace = store_module.os.replace
    tries = []

    def busy_once(src, dst):
        tries.append(dst)
        if len(tries) == 1:
            raise PermissionError("a sign-in is reading it")  # as on Windows
        return real_replace(src, dst)

    monkeypatch.setattr(store_module.os, "replace", busy_once)
    monkeypatch.setattr(store_module, "REPLACE_WAIT_SECS", 0)
    assert accounts.add_owner("corner_cafe", "sara.k")
    assert accounts.owners("corner_cafe") == ["sara.k"]


def test_an_owners_file_that_stays_in_use_is_a_plain_error(tmp_path, monkeypatch):
    import order_agent.shops.store as store_module

    accounts = _accounts(tmp_path)

    def busy(src, dst):
        raise PermissionError("a sign-in is reading it")

    monkeypatch.setattr(store_module.os, "replace", busy)
    monkeypatch.setattr(store_module, "REPLACE_WAIT_SECS", 0)
    with pytest.raises(AccountError, match="try again"):
        accounts.add_owner("corner_cafe", "sara.k")
    assert not list((tmp_path / "shops" / "corner_cafe").glob(".access-*"))  # no temporary file left
