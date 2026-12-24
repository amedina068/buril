"""Checks of the weekly image scan."""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent

# The image test target copies tests/ without the scripts and the workflows.
pytestmark = pytest.mark.skipif(
    not (ROOT / "scripts").exists(), reason="the scripts are not in this tree"
)


def workflow(name: str) -> dict:
    flow = yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text())
    flow["on"] = flow.pop(True)  # YAML 1.1 reads the key `on` as true.
    return flow


def test_the_weekly_scan_builds_the_image_and_fails_on_a_fixed_high_or_critical():
    flow = workflow("image-scan.yml")
    assert set(flow["on"]) == {"schedule", "workflow_dispatch"}
    assert flow["permissions"] == {}
    job = flow["jobs"]["scan"]
    assert job["permissions"] == {"contents": "read"}
    steps = job["steps"]
    assert any(step.get("run", "").startswith("docker build ") for step in steps)
    scan = next(step for step in steps if step.get("uses", "").startswith("anchore/scan-action@"))
    assert scan["with"]["fail-build"] is True
    assert scan["with"]["severity-cutoff"] == "high"
    assert scan["with"]["only-fixed"] is True
    text = (ROOT / ".github" / "workflows" / "image-scan.yml").read_text()
    assert "login" not in text
    assert "push" not in text
