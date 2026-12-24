"""Static checks of the Python gate: the pytest, uv and CI settings."""

import re
import tomllib
from pathlib import Path

import pytest
import yaml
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


def workflow(name: str) -> dict:
    return yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text())


def test_each_workflow_pins_each_action_by_commit_sha():
    for path in (ROOT / ".github" / "workflows").glob("*.yml"):
        for ref in re.findall(r"uses: (\S+)", path.read_text()):
            assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", ref), (path.name, ref)


def test_only_the_publish_job_can_write_and_it_signs_the_provenance_of_the_pushed_image():
    flow = workflow("docker-publish.yml")
    assert flow["permissions"] == {"contents": "read"}
    job = flow["jobs"]["publish"]
    assert job["permissions"] == {
        "contents": "read",
        "packages": "write",
        "id-token": "write",
        "attestations": "write",
    }
    steps = job["steps"]
    push = next(step for step in steps if step.get("id") == "push")
    assert push["with"]["push"] is True
    assert push["with"]["provenance"] == "mode=max"
    assert push["with"]["sbom"] is True
    attest = steps[steps.index(push) + 1]
    assert attest["uses"].startswith("actions/attest@")
    assert attest["with"] == {
        "subject-name": "${{ env.IMAGE }}",
        "subject-digest": "${{ steps.push.outputs.digest }}",
        "push-to-registry": True,
    }


def test_ci_runs_the_tests_in_dev_mode_on_the_next_python():
    steps = workflow("ci.yml")["jobs"]["gate-next-python"]["steps"]
    setup = next(step for step in steps if step.get("uses", "").startswith("astral-sh/setup-uv@"))
    assert setup["with"]["python-version"] == "3.14"
    assert steps[-1]["run"].startswith('uv run --frozen pytest -q -m "not browser" ')
    assert steps[-1]["env"] == {"PYTHONDEVMODE": "1"}
