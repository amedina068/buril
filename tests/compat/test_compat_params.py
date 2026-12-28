"""The cookies param, sent with the official ScrapingBee client."""

from scrapingbee import ScrapingBeeClient


def test_the_client_cookies_go_after_a_forwarded_cookie(live_server, target, api_key):
    client = ScrapingBeeClient(api_key=api_key)
    client.HTML_API_URL = f"{live_server}/api/v1/"
    url, cookies = f"{target.url}/html", {"a": "1", "b": "2"}
    headers = {"Cookie": "x=y"}  # The client sends it as Spb-Cookie, with forward_headers.
    response = client.html_api(url, params={"render_js": False}, headers=headers, cookies=cookies)
    assert response.status_code == 200
    assert "spb-ignored-params" not in response.headers
    sent = {k.lower(): v for k, v in target.requests[-1]["headers"].items()}
    assert sent["cookie"] == "x=y; a=1; b=2"


def test_a_url_with_spaces_and_an_object_attribute_rule(live_server, target, api_key):
    client = ScrapingBeeClient(api_key=api_key)
    client.HTML_API_URL = f"{live_server}/api/v1/"
    rules = {"links": {"selector": "li a@href", "type": "list"}}
    params = {"render_js": False, "extract_rules": rules}
    response = client.html_api(f"{target.url}/html?q=a b c", params=params)
    assert response.status_code == 200
    assert response.json() == {"links": ["/p/1", "/p/2"]}
    assert response.headers["spb-resolved-url"] == f"{target.url}/html?q=a%20b%20c"
