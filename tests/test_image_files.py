"""Static checks of the container files. scripts/image-smoke.sh runs the image itself."""

import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent

# The image test target copies tests/ without the Docker files.
pytestmark = pytest.mark.skipif(
    not (ROOT / "Dockerfile").exists(), reason="the Docker files are not in this tree"
)


def test_dockerfile_runs_the_cli_as_a_user_and_never_allows_private_targets():
    text = (ROOT / "Dockerfile").read_text()
    assert "BURIL_ALLOW_PRIVATE" not in text
    assert 'CMD ["buril"]' in text
    assert 'ENTRYPOINT ["/usr/bin/tini", "--"]' in text
    assert "USER buril" in text
    assert 'org.opencontainers.image.licenses="AGPL-3.0-only"' in text
    assert "BURIL_HOST=0.0.0.0" in text
    assert "BURIL_DATA_DIR=/data" in text
    assert "HEALTHCHECK --start-period" in text


@pytest.mark.parametrize("name", ["docker-compose.yml", "docker-compose.image.yml"])
def test_compose_binds_to_localhost_and_waits_30s_on_stop(name):
    text = (ROOT / name).read_text()
    assert '"127.0.0.1:8080:8080"' in text
    assert '"8080:8080"' not in text
    assert "stop_grace_period: 30s" in text
    assert "shm_size: 1gb" in text
    assert "cap_drop: [ALL]" in text
    assert "no-new-privileges:true" in text


def test_install_dry_run_prints_the_localhost_bind():
    result = subprocess.run(
        [ROOT / "install.sh", "--dry-run", "--non-interactive"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "-p 127.0.0.1:8080:8080" in result.stdout
    assert "--shm-size=1g --cap-drop ALL --security-opt no-new-privileges" in result.stdout


@pytest.mark.parametrize("name", ["docker-compose.yml", "docker-compose.image.yml"])
def test_compose_keeps_the_volume_of_0_1(name):
    """A new volume name gives an empty /data on docker compose up, so the name stays."""
    text = (ROOT / name).read_text()
    assert "      - pyscrap:/data" in text
    assert text.endswith("volumes:\n  pyscrap:\n")


def run_install(env: dict[str, str], *args: str) -> subprocess.CompletedProcess:
    env = {"PATH": "/usr/bin:/bin", **env}
    script, flags = ROOT / "install.sh", ["--non-interactive", *args]
    return subprocess.run([script, *flags], capture_output=True, text=True, env=env, check=False)


@pytest.mark.parametrize(
    ("env", "image", "warning"),
    [
        ({}, "buril:latest", ""),
        ({"PYSCRAP_VERSION": "0.1.1"}, "buril:0.1.1", "PYSCRAP_VERSION is an old name."),
        ({"PYSCRAP_VERSION": "0.1.1", "BURIL_VERSION": "0.2.0"}, "buril:0.2.0", "no effect"),
    ],
)
def test_install_reads_the_old_version_name_for_one_release(env, image, warning):
    result = run_install(env, "--dry-run")
    assert result.returncode == 0
    assert "-v pyscrap:/data" in result.stdout
    assert f"ghcr.io/amedina068/{image}" in result.stdout
    assert warning in result.stderr
    assert bool(warning) == ("PYSCRAP_VERSION" in result.stderr)


def test_install_stops_when_the_container_of_0_1_exists(tmp_path):
    """The old container holds the port. The fix keeps the volume."""
    docker = tmp_path / "docker"
    docker.write_text('#!/bin/sh\n[ "$1" = info ] || [ "$3" = pyscrap ]\n')
    docker.chmod(0o755)

    result = run_install({"PATH": f"{tmp_path}:/usr/bin:/bin"})

    assert result.returncode == 1
    assert "The container pyscrap of version 0.1 exists." in result.stderr
    assert "docker stop -t 30 pyscrap && docker rm pyscrap" in result.stderr


VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def check_version(
    tag: str, output: Path, ref_type: str = "tag", contact: str = "conduct@example.com"
) -> subprocess.CompletedProcess:
    """Run check-version.sh in a copy of the tree, so the real CoC contact does not matter."""
    tree = output.parent / "tree"
    (tree / "scripts").mkdir(parents=True)
    shutil.copy2(ROOT / "scripts" / "check-version.sh", tree / "scripts")
    shutil.copy2(ROOT / "pyproject.toml", tree)
    (tree / "CODE_OF_CONDUCT.md").write_text(f"To report misconduct, write to {contact}.")
    script = tree / "scripts" / "check-version.sh"
    env = {"PATH": "/usr/bin:/bin", "GITHUB_OUTPUT": str(output), "GITHUB_REF_TYPE": ref_type}
    return subprocess.run([script, tag], capture_output=True, text=True, env=env, check=False)


def test_check_version_passes_the_pyproject_tag_and_writes_the_version(tmp_path):
    result = check_version(f"v{VERSION}", tmp_path / "output")
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "output").read_text() == f"version={VERSION}\n"


def test_check_version_fails_on_another_tag(tmp_path):
    major, minor, patch = VERSION.split(".")
    tag = f"v{major}.{minor}.{int(patch) + 1}"
    result = check_version(tag, tmp_path / "output")
    assert result.returncode == 1
    assert f"The tag {tag} does not match the pyproject version {VERSION}." in result.stderr
    assert not (tmp_path / "output").exists()


def test_check_version_fails_while_the_coc_contact_is_a_placeholder(tmp_path):
    result = check_version(f"v{VERSION}", tmp_path / "output", contact="MAINTAINER-CONTACT")
    assert result.returncode == 1
    assert "CODE_OF_CONDUCT.md has the placeholder MAINTAINER-CONTACT." in result.stderr
    assert "Fix: write the maintainer contact in place of MAINTAINER-CONTACT" in result.stderr
    assert not (tmp_path / "output").exists()


def test_check_version_fails_on_a_branch_with_a_tag_name(tmp_path):
    result = check_version(f"v{VERSION}", tmp_path / "output", ref_type="branch")
    assert result.returncode == 1
    assert f"v{VERSION} is a branch, not a tag." in result.stderr
    assert not (tmp_path / "output").exists()


def test_the_compat_smoke_runs_every_browser_test_and_fails_on_a_missing_browser():
    smoke = (ROOT / "scripts" / "image-smoke.sh").read_text()
    assert "-e BURIL_REQUIRE_BROWSERS=1" in smoke
    assert "pytest -q -p no:cacheprovider -m browser tests" in smoke


def test_ci_local_fails_in_ci_when_npm_is_missing(tmp_path):
    # Stub the other tools, so that only npm is missing. Do not link /usr/bin, it has npm.
    for tool in ("uv", "shellcheck", "actionlint"):
        (tmp_path / tool).write_text("#!/bin/sh\nexit 0\n")
        (tmp_path / tool).chmod(0o755)
    for tool in ("bash", "dirname"):
        (tmp_path / tool).symlink_to(f"/usr/bin/{tool}")
    env = {"PATH": str(tmp_path), "CI": "true"}
    result = subprocess.run(
        [ROOT / "scripts" / "ci-local.sh"], capture_output=True, text=True, env=env, check=False
    )
    assert result.returncode == 1
    assert "npm is missing, so the web checks did not run." in result.stderr


def test_ci_pins_node_22_by_commit_sha():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    assert re.search(r"uses: actions/setup-node@[0-9a-f]{40} #", ci)
    assert "node-version: 22\n" in ci


@pytest.mark.parametrize(
    ("tag", "newest"),
    [("v0.10.0", "true"), ("v0.9.1", "false"), ("v0.11.0-rc.1", "false"), ("v0.12.0", "true")],
)
def test_only_the_newest_release_tag_moves_latest(tmp_path, tag, newest):
    def git(*args: str) -> None:
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(["git", "-C", tmp_path, *identity, *args], check=True, env=env)

    env = {"PATH": os.environ["PATH"], "GIT_CONFIG_GLOBAL": "/dev/null"}
    git("init", "-q")
    git("commit", "-q", "--allow-empty", "-m", "a")
    for name in ("v0.9.1", "v0.10.0", "v0.11.0-rc.1", "nightly"):
        git("tag", name)
    git("remote", "add", "origin", str(tmp_path))
    script = ROOT / "scripts" / "newest-tag.sh"
    done = subprocess.run(
        [script, tag], cwd=tmp_path, env=env, capture_output=True, text=True, check=True
    )
    assert done.stdout == f"{newest}\n"


def test_the_publish_workflow_moves_latest_only_for_the_newest_tag():
    text = (ROOT / ".github/workflows/docker-publish.yml").read_text()
    steps = yaml.safe_load(text)["jobs"]["publish"]["steps"]
    newest = next(step for step in steps if step.get("id") == "newest")
    assert "scripts/newest-tag.sh" in newest["run"]
    push = next(step for step in steps if step.get("id") == "push")
    lines = [line for line in push["with"]["tags"].splitlines() if "latest" in line]
    assert len(lines) == 1
    assert "steps.newest.outputs.newest == 'true' &&" in lines[0]
