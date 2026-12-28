"""Camoufox claims one OS, and the image keeps only the fonts of that OS."""

import re
from pathlib import Path
from typing import ClassVar

import camoufox.async_api
import pytest

from pyscrap import cloudflare

ROOT = Path(__file__).resolve().parent.parent


class FakeBrowser:
    def is_connected(self) -> bool:
        return True


class FakeCamoufox:
    options: ClassVar[dict[str, object]] = {}

    def __init__(self, **options: object) -> None:
        FakeCamoufox.options = options

    async def __aenter__(self) -> FakeBrowser:
        return FakeBrowser()

    async def __aexit__(self, *exc: object) -> None:
        return None


async def test_camoufox_claims_one_os(monkeypatch):
    monkeypatch.setattr(camoufox.async_api, "AsyncCamoufox", FakeCamoufox)
    monkeypatch.setattr(cloudflare, "_browser", None)
    await cloudflare._get_browser()
    assert FakeCamoufox.options["os"] == cloudflare.CAMOUFOX_OS == "linux"


@pytest.mark.skipif(
    not (ROOT / "Dockerfile").exists(), reason="the Docker files are not in this tree"
)
def test_the_image_keeps_only_the_font_groups_that_the_claimed_os_reads():
    text = (ROOT / "Dockerfile").read_text()
    # The fonts/groups.json key of the claimed OS.
    key = {"linux": "lin", "windows": "win", "macos": "mac"}[cloudflare.CAMOUFOX_OS]
    assert re.search(rf"\['readBy'\]\['{key}'\]", text)
