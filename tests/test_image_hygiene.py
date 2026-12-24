"""Checks of the weekly image scan and of the challenge canary script and workflow."""

import importlib.util
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType
from urllib.parse import parse_qs, urlsplit

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent

# The image test target copies tests/ without the scripts and the workflows.
pytestmark = pytest.mark.skipif(
    not (ROOT / "scripts").exists(), reason="the scripts are not in this tree"
)


def weekly_job(name: str, job_id: str) -> dict:
    flow = yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text())
    assert set(flow[True]) == {"schedule", "workflow_dispatch"}  # YAML 1.1 reads `on` as true.
    assert flow["permissions"] == {}
    assert flow["jobs"][job_id]["permissions"] == {"contents": "read"}
    return flow["jobs"][job_id]


def test_the_weekly_scan_builds_the_image_and_fails_on_a_fixed_high_or_critical():
    steps = weekly_job("image-scan.yml", "scan")["steps"]
    assert any(step.get("run", "").startswith("docker build ") for step in steps)
    scan = next(step for step in steps if step.get("uses", "").startswith("anchore/scan-action@"))
    want = {"fail-build": True, "severity-cutoff": "high", "only-fixed": True}
    assert want.items() <= scan["with"].items()
    text = (ROOT / ".github" / "workflows" / "image-scan.yml").read_text()
    assert "push" not in text


def test_the_canary_workflow_runs_the_script_against_the_image():
    runs = "\n".join(step.get("run", "") for step in weekly_job("canary.yml", "canary")["steps"])
    assert "docker build " in runs
    assert "scripts/canary.py --base " in runs


@pytest.fixture(scope="module")
def canary() -> ModuleType:
    spec = importlib.util.spec_from_file_location("canary", ROOT / "scripts" / "canary.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_page_list_loads_and_covers_plain_and_render_js(canary):
    pages = canary.load_pages(canary.PAGES.read_text())
    assert {page["render_js"] for page in pages} == {False, True}
    assert len({page["name"] for page in pages}) == len(pages)


GOOD = '[[page]]\nname = "a"\nurl = "https://example.com/"\nrender_js = false\nexpect = "x"\n'


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ("", "no page"),
        (GOOD.replace("https", "http"), "Bad page"),
        (GOOD.replace("false", '"no"'), "Bad page"),
        (GOOD.replace('"x"', '""'), "Bad page"),
        (GOOD.split("expect", maxsplit=1)[0], "Bad page"),
        (GOOD + "wait = 1\n", "Bad page"),
    ],
    ids=["empty", "http", "render_js-text", "empty-expect", "no-expect", "unknown-key"],
)
def test_a_bad_page_list_is_refused(canary, text, error):
    with pytest.raises(ValueError, match=error):
        canary.load_pages(text)


def test_a_page_passes_only_with_status_200_and_the_expected_text(canary):
    page = {"name": "a", "url": "https://example.com/", "render_js": False, "expect": "marker"}
    assert canary.judge(page, 200, "<p>marker</p>") == ""
    assert canary.judge(page, 200, "<p>other</p>") == "the expected text is not in the page"


class _FakePyscrap(BaseHTTPRequestHandler):
    """Send the marker only for the canary key and a URL with "pass". Else send 403."""

    def do_GET(self) -> None:
        query = parse_qs(urlsplit(self.path).query)
        good = query.get("api_key") == ["canary-test-key"] and "pass" in query["url"][0]
        self.send_response(200 if good or self.path == "/health" else 403)
        self.end_headers()
        self.wfile.write(b"<p>marker</p>" if good else b"Just a moment...")


@pytest.fixture
def fake_base() -> Iterator[str]:
    with ThreadingHTTPServer(("127.0.0.1", 0), _FakePyscrap) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        yield f"http://127.0.0.1:{server.server_address[1]}"
        server.shutdown()
        thread.join()


def test_the_canary_needs_a_key_then_prints_the_rate_and_writes_each_result(
    canary, fake_base, tmp_path, monkeypatch, capsys
):
    page = '[[page]]\nname = "{0}"\nurl = "https://example.com/{0}"\nrender_js = {1}\nexpect = "marker"\n'
    pages = tmp_path / "pages.toml"
    pages.write_text(page.format("pass", "true") + page.format("blocked", "false"))
    monkeypatch.setattr(canary, "PAGES", pages)
    out = tmp_path / "canary.json"
    monkeypatch.delenv("CANARY_API_KEY", raising=False)
    assert canary.main(["--base", fake_base, "--out", str(out)]) == 2
    assert "CANARY_API_KEY" in capsys.readouterr().err
    monkeypatch.setenv("CANARY_API_KEY", "canary-test-key")

    code = canary.main(["--base", fake_base, "--out", str(out)])

    assert code == 1
    assert capsys.readouterr().out.splitlines()[-1] == "canary: 1/2 pages passed (50%)"
    data = json.loads(out.read_text())
    assert (data["passed"], data["total"], data["rate"]) == (1, 2, 0.5)
    good, blocked = data["pages"]
    assert (good["name"], good["passed"], good["status"], good["reason"]) == ("pass", True, 200, "")
    assert (blocked["passed"], blocked["status"]) == (False, 403)
    assert blocked["reason"].startswith("status 403: ")
    assert "canary-test-key" not in out.read_text()
