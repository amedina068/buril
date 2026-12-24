"""The browser life cycle: the install check, the recycle, and the deep health check."""

import pytest

from pyscrap import cli
from pyscrap.config import Settings

# --- The Chromium install check -------------------------------------------------------


@pytest.mark.parametrize(("shell", "full", "present"), [(1, 0, True), (0, 1, False), (0, 0, False)])
def test_status_finds_the_headless_shell_that_a_launch_uses(
    tmp_path, monkeypatch, shell, full, present
):
    # Playwright names the full Chromium. A headless launch uses the shell of the same build.
    chrome = tmp_path / "chromium-1234/chrome-linux64/chrome"
    binary = tmp_path / "chromium_headless_shell-1234/chrome-headless-shell-linux64"
    for path, wanted in ((chrome, full), (binary / "chrome-headless-shell", shell)):
        if wanted:
            path.parent.mkdir(parents=True)
            path.touch()

    async def playwright_chromium() -> str:
        return str(chrome)

    monkeypatch.setattr(cli, "_playwright_chromium", playwright_chromium)
    assert cli.chromium_present(Settings()) is present
    assert cli.chromium_present(Settings(chromium_path=str(tmp_path / "none"))) is False
    assert cli.chromium_present(Settings(chromium_path=str(tmp_path))) is True
