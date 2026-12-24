import pytest

from pyscrap import cloudflare, db, fetch
from pyscrap.app import create_app, lifespan


async def test_an_error_at_yield_still_closes_the_browsers_and_the_database(monkeypatch):
    calls = []

    async def close_browser():
        calls.append("chromium")

    async def close_camoufox():
        calls.append("camoufox")

    monkeypatch.setattr(fetch, "close_browser", close_browser)
    monkeypatch.setattr(cloudflare, "close", close_camoufox)
    close_db = db.Database.close
    monkeypatch.setattr(db.Database, "close", lambda self: (calls.append("db"), close_db(self)))
    # The server throws into the lifespan, for example when a cancel stops it.
    with pytest.raises(RuntimeError, match=r"^stop$"):
        async with lifespan(create_app()):
            raise RuntimeError("stop")
    assert calls == ["chromium", "camoufox", "db"]
