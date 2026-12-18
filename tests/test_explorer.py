"""Logic checks for reproducible views and exports, without opening a browser."""

from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is required.")
def test_explorer_logic():
    subprocess.run(["node", str(ROOT / "tests/browser/explorer.test.cjs")], check=True)
