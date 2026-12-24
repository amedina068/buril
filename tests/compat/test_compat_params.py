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
