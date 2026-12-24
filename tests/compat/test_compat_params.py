"""The cookies and return_page_text params, sent with the official ScrapingBee client."""

from scrapingbee import ScrapingBeeClient


def client_for(live_server: str, api_key: str) -> ScrapingBeeClient:
    client = ScrapingBeeClient(api_key=api_key)
    client.HTML_API_URL = f"{live_server}/api/v1/"
    return client


def test_the_client_cookies_reach_the_target(live_server, target, api_key):
    client = client_for(live_server, api_key)
    params = {"render_js": False}
    response = client.html_api(f"{target.url}/html", params=params, cookies={"a": "1", "b": "2"})
    assert response.status_code == 200
    assert "spb-ignored-params" not in response.headers
    sent = {k.lower(): v for k, v in target.requests[-1]["headers"].items()}
    assert sent["cookie"] == "a=1; b=2"
