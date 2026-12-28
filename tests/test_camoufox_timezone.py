"""Camoufox never claims the UTC time zone. Cloudflare sends a UTC browser to a manual check."""

import time

import camoufox.async_api
import pytest

from pyscrap import cloudflare


class FakeBrowser:
    def is_connected(self) -> bool:
        return True


@pytest.fixture
def launch_env(monkeypatch):
    """The env of the next Camoufox launch."""
    seen: dict[str, dict[str, str]] = {}

    class FakeCamoufox:
        def __init__(self, **options: object) -> None:
            seen["env"] = options["env"]  # type: ignore[assignment]

        async def __aenter__(self) -> FakeBrowser:
            return FakeBrowser()

        async def __aexit__(self, *exc: object) -> None:
            return None

    monkeypatch.setattr(camoufox.async_api, "AsyncCamoufox", FakeCamoufox)
    monkeypatch.setattr(cloudflare, "_browser", None)

    async def launch() -> dict[str, str]:
        await cloudflare._get_browser()
        return seen["env"]

    return launch


async def test_a_utc_server_gives_camoufox_a_real_zone(monkeypatch, launch_env):
    monkeypatch.setattr(time, "tzname", ("UTC", "UTC"))
    env = await launch_env()
    assert env["TZ"] == cloudflare.UTC_STANDIN != "UTC"


async def test_camoufox_keeps_the_zone_of_a_server_that_is_not_utc(monkeypatch, launch_env):
    monkeypatch.setattr(time, "tzname", ("CST", "CST"))
    monkeypatch.setenv("TZ", "America/Mexico_City")
    env = await launch_env()
    assert env["TZ"] == "America/Mexico_City"
