"""Spb-ignored-params, and the params that change the body format."""

import pytest
from conftest import TEST_KEY
from fastapi.testclient import TestClient

from pyscrap.app import create_app
from pyscrap.params import ParamError, parse_scrape_params

URL = "https://example.com/"


def get(params: dict[str, str]):
    with TestClient(create_app()) as client:
        return client.get("/api/v1/", params={"api_key": TEST_KEY, **params})


@pytest.mark.parametrize("params", [{}, {"render_js": "false"}])
def test_return_page_markdown_is_refused(params):
    with pytest.raises(ParamError, match=r"^return_page_markdown is not supported"):
        parse_scrape_params({"url": URL, "return_page_markdown": "true", **params})


def test_return_page_source_is_refused_only_with_render_js():
    with pytest.raises(ParamError, match=r"^return_page_source is not supported with render_js"):
        parse_scrape_params({"url": URL, "return_page_source": "true"})
    # Without JavaScript, the body is already the HTML of the server.
    p = parse_scrape_params({"url": URL, "return_page_source": "true", "render_js": "false"})
    assert p.ignored == ()
    assert parse_scrape_params({"url": URL, "return_page_source": "false"}).ignored == ()


def test_the_ignored_params_are_the_params_that_pyscrap_does_not_read():
    params = {"url": URL, "device": "mobile", "render_js": "false", "screenshot": "false"}
    params |= {"made_up": "1", "api_key": "k"}
    assert parse_scrape_params(params).ignored == ("device", "made_up")


def test_an_ignored_name_is_percent_encoded_and_the_list_is_capped():
    assert parse_scrape_params({"url": URL, "a,b\r\né": "1"}).ignored == ("a%2Cb%0D%0A%C3%A9",)
    names = {f"param_{n:04}": "1" for n in range(500)}
    ignored = parse_scrape_params({"url": URL, **names}).ignored
    assert 0 < len(",".join(ignored)) <= 1024
    assert ignored == tuple(sorted(names))[: len(ignored)]


def test_the_answer_lists_the_ignored_params(target):
    response = get({"url": f"{target.url}/html", "render_js": "false", "device": "mobile"})
    assert response.status_code == 200
    assert response.headers["spb-ignored-params"] == "device"
    response = get({"url": f"{target.url}/html", "render_js": "false"})
    assert "spb-ignored-params" not in response.headers


def test_the_route_refuses_return_page_markdown(target):
    response = get({"url": f"{target.url}/html", "return_page_markdown": "true"})
    assert response.status_code == 400
    assert response.json() == {"message": "return_page_markdown is not supported by this server"}
    assert target.requests == []
