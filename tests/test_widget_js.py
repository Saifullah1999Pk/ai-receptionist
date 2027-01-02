"""The widget's own code (widget.js), by node with a stand-in page and LiveKit client (skipped without node): a shop's
talk-to-order start as before, and a front desk's start (spec 026 FR-005)."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WIDGET_JS = ROOT / "order_agent" / "heads" / "livekit" / "page" / "shop" / "widget.js"
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_the_widgets_starts():
    run = subprocess.run([NODE, "--experimental-vm-modules", "tests/js/widget_check.mjs", str(WIDGET_JS)], cwd=ROOT,
                         capture_output=True, text=True, timeout=60, check=False)
    assert run.returncode == 0, run.stdout + run.stderr


def test_the_widget_never_writes_html_from_text():
    assert "innerHTML" not in WIDGET_JS.read_text(encoding="utf-8")
