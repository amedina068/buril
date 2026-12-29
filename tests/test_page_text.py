"""return_page_text: the visible text of the page."""

import pytest
from test_ignored_params import get

from buril.params import ParamError, parse_scrape_params
from buril.scrape import page_text


def test_return_page_text_is_read_and_refused_with_extract_rules():
    params = {"url": "https://example.com/", "return_page_text": "true"}
    assert parse_scrape_params(params).ignored == ()
    with pytest.raises(ParamError, match=r"^Send extract_rules or return_page_text"):
        parse_scrape_params({**params, "extract_rules": "{}"})


def test_return_page_text_gives_the_visible_text(target):
    response = get({"url": f"{target.url}/html", "render_js": "false", "return_page_text": "1"})
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/plain; charset=utf-8"
    assert response.headers["spb-initial-status-code"] == "200"
    assert response.text == "Fixture page\nHello fixture\nA page for tests.\nOne\nTwo"


def test_return_page_text_keeps_the_status_and_refuses_binary_data(target):
    params = {"render_js": "false", "return_page_text": "1"}
    response = get({"url": f"{target.url}/status/404", **params})
    assert (response.status_code, response.text) == (404, "status 404")
    response = get({"url": f"{target.url}/binary", **params})
    assert response.status_code == 400
    message = "return_page_text needs a text response, and the target sent binary data"
    assert response.json() == {"message": message}


@pytest.mark.parametrize(
    ("html", "text"),
    [
        ("<div>a</div><div>b</div><span>c</span><span>d</span>", "a\nb\ncd"),
        ("<p>x <b>y</b>\n\n  z</p>text<br>after", "x y z\ntext\nafter"),
        ("<td>1</td><td>2</td><li>i</li><h2>h</h2>", "1\n2\ni\nh"),
        ("<script>s</script><style>s</style><noscript>s</noscript><template>s</template>v", "v"),
        ("<p>a<!-- hidden -->b</p>", "ab"),
        ('<?xml version="1.0" encoding="UTF-8"?><html><body><p>x</p></body></html>', "x"),
        ('<meta charset="iso-8859-1"><p>café ✓</p>', "café ✓"),
        ("", ""),
        ("<!-- only a comment -->", ""),
        # lxml refuses these characters when buril writes the text back.
        ("<p>a\x01b&#1;c&#xFFFE;d</p><p>e\x0cf</p>", "abcd\ne f"),
    ],
)
def test_page_text(html, text):
    assert page_text(html) == text


def test_page_text_keeps_the_text_inside_and_after_deep_elements():
    # The default lxml parser stops at 255 levels and drops the rest of the page.
    html = "<p>before</p>" + "<div>" * 1000 + "deep" + "</div>" * 1000 + "<p>after</p>"
    assert page_text(html) == "before\ndeep\nafter"


@pytest.mark.browser
def test_return_page_text_reads_the_rendered_page(target):
    response = get({"url": f"{target.url}/html", "return_page_text": "1", "wait_for": "#js"})
    assert response.status_code == 200
    assert "Two\nrendered by js" in response.text
