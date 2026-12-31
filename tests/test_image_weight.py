"""Static checks that keep the image light and its browser updates visible."""

import json
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# The image test target copies tests/ without the Docker files.
pytestmark = pytest.mark.skipif(
    not (ROOT / "Dockerfile").exists(), reason="the Docker files are not in this tree"
)


def test_the_image_installs_only_the_chromium_headless_shell():
    text = (ROOT / "Dockerfile").read_text()
    assert "playwright install --with-deps --only-shell chromium" in text
    assert "playwright install --with-deps chromium" not in text


def test_dependabot_shows_browser_updates_in_their_own_pull_request():
    uv = (ROOT / ".github" / "dependabot.yml").read_text().split("package-ecosystem: uv", 1)[1]
    uv = uv.split("package-ecosystem:", 1)[0]
    assert "ignore:" not in uv
    # Dependabot puts a package in the first group that matches it.
    browsers = uv.index("browsers:")
    assert browsers < uv.index("python:")
    patterns = json.loads(re.search(r"patterns: (\[.*\])", uv[browsers:])[1])
    # Dependabot keeps the extra in the name, for example camoufox[geoip].
    pins = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["dependencies"]
    names = [pin.split("==")[0] for pin in pins if pin.startswith(("playwright", "camoufox"))]
    assert len(names) == 2
    for name in [*names, "camoucat", "camoucore"]:
        assert any(
            re.fullmatch(re.escape(pattern).replace(r"\*", ".*"), name) for pattern in patterns
        ), name


def test_dependabot_keeps_the_python_version_of_the_image():
    docker = (
        (ROOT / ".github" / "dependabot.yml").read_text().split("package-ecosystem: docker", 1)[1]
    )
    docker = docker.split("package-ecosystem:", 1)[0]
    for update in ("major", "minor"):
        assert f"version-update:semver-{update}" in docker
