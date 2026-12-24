"""Static checks of the Python gate: the pytest, uv and CI settings."""

import re
import tomllib
from pathlib import Path

import pytest
from packaging.specifiers import SpecifierSet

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


def test_uv_version_agrees_with_the_image_and_the_build_backend():
    project = pyproject()
    required = SpecifierSet(project["tool"]["uv"]["required-version"])
    image = re.search(r"ghcr\.io/astral-sh/uv:([\d.]+)@", (ROOT / "Dockerfile").read_text())
    assert image
    assert image[1] in required
    assert required == SpecifierSet(project["build-system"]["requires"][0].removeprefix("uv_build"))


def test_a_manual_lock_update_waits_7_days_like_dependabot():
    assert pyproject()["tool"]["uv"]["exclude-newer"] == "7 days"
    assert '\nexclude-newer-span = "P7D"\n' in (ROOT / "uv.lock").read_text()


def gate() -> str:
    return (ROOT / "scripts" / "ci-local.sh").read_text()


def test_the_gate_audits_the_locked_runtime_packages_and_skips_only_unfixed_advisories():
    text = gate()
    audit = text.index("\nuv audit --frozen --no-dev ")
    assert text.index("\nuv lock --check\n") < audit
    assert "--ignore " not in text
    for advisory in re.findall(r"--ignore-until-fixed (\S+)", text):
        assert re.fullmatch(r"PYSEC-\d{4}-\d+", advisory)


def test_the_gate_runs_pytest_in_python_dev_mode():
    assert '\nPYTHONDEVMODE=1 uv run pytest -q -m "not browser" ' in gate()


def test_the_gate_audits_the_workflows_offline_with_a_pinned_zizmor():
    assert "\nuv run zizmor --offline .github\n" in gate()
    dev = pyproject()["dependency-groups"]["dev"]
    assert any(re.fullmatch(r"zizmor==[\d.]+", name) for name in dev)
