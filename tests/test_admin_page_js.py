"""The admin page's own code (admin.js): its pure functions by node (skipped without node), and that it puts text on
the page only as text (spec 021 plan review focus 5)."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ADMIN_JS = ROOT / "order_agent" / "heads" / "livekit" / "page" / "admin" / "admin.js"
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_the_admin_pages_logic():
    run = subprocess.run([NODE, "tests/js/admin_check.mjs", str(ADMIN_JS)], cwd=ROOT, capture_output=True, text=True,
                         timeout=60, check=False)
    assert run.returncode == 0, run.stdout + run.stderr


def test_the_admin_page_never_writes_html_from_text():
    source = ADMIN_JS.read_text(encoding="utf-8")
    assert not re.search(r"\binnerHTML\b|\bouterHTML\b|insertAdjacentHTML|document\.write", source)
