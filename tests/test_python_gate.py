"""Static checks of the Python gate: the pytest, uv and CI settings."""

import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# The image test target copies tests/ without the scripts and the workflows.
pytestmark = pytest.mark.skipif(
    not (ROOT / ".github").exists(), reason="the gate files are not in this tree"
)


def pyproject() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text())


def test_pytest_uses_one_native_table_in_strict_mode_with_a_hang_dump():
    tool = pyproject()["tool"]
    assert "ini_options" not in tool["pytest"]
    assert tool["pytest"]["strict"] is True
    assert 0 < tool["pytest"]["faulthandler_timeout"] < 15 * 60
