"""The charset that a page declares only in a meta tag."""

from urllib.parse import urlencode

import pytest
from test_ignored_params import get

from buril import charset

LATIN_1 = '<html><head><meta charset="ISO-8859-1"></head><body><p>caf\u00e9</p></body></html>'


@pytest.mark.parametrize(
    ("page", "name"),
    [
        (b'<meta charset="ISO-8859-1">', "windows-1252"),
        (b"<META CHARSET=latin1 />", "windows-1252"),
        (b"<meta name=a charset='windows-1251'>", "windows-1251"),
        (b'<meta http-equiv="Content-Type" content="text/html; charset=iso-8859-2">', "iso-8859-2"),
        (b"<meta content='text/html;charset=Shift_JIS' http-equiv=content-type>", "windows-31j"),
        (b'<meta charset="gb2312">', "gb18030"),
        (b'<meta charset="euc-kr">', "euc-kr"),
        # These pages stay UTF-8.
        (b"<p>no meta</p>", None),
        (b'<meta charset="utf-8">', None),
        (b'<meta charset="not-a-charset">', None),
        (b'<meta charset="punycode">', None),
        (b'<!-- <meta charset="ISO-8859-1"> --><p>a</p>', None),
        (b'<meta name="description" content="set charset=latin1 in the page">', None),
        (b'<meta data-charset="ISO-8859-1">', None),
        (b" " * 5000 + b'<meta charset="ISO-8859-1">', None),
    ],
)
def test_the_charset_of_a_page_comes_from_its_meta_tag(page, name):
    assert charset.of_page("text/html", page + b"caf\xe9") == name
    if name:
        # The name goes to the decoder of buril and to the client.
        assert b"a".decode(name) == "a"


@pytest.mark.parametrize("content_type", ["text/html; charset=utf-8", "text/plain", "text/xml"])
def test_the_header_wins_and_only_html_has_a_meta_tag(content_type):
    assert charset.of_page(content_type, LATIN_1.encode("latin-1")) is None


def scrape(target, content_type="text/html", **params):
    query = urlencode({"ct": content_type, "body": LATIN_1})
    return get({"url": f"{target.url}/type?{query}", "render_js": "false", **params})


def test_a_utf_8_page_with_an_old_meta_tag_stays_utf_8():
    assert charset.of_page("text/html", LATIN_1.encode()) is None


def test_a_latin_1_page_gives_its_text(target):
    assert scrape(target, return_page_text="true").text == "caf\u00e9"
    assert scrape(target, extract_rules='{"a": "p"}').json() == {"a": "caf\u00e9"}


def test_a_latin_1_page_keeps_its_bytes_and_names_its_charset(target):
    response = scrape(target)
    assert response.content == LATIN_1.encode("latin-1")
    assert response.headers["content-type"] == "text/html; charset=windows-1252"
    # The charset of the target stays, although the bytes do not match it.
    named = scrape(target, "text/html; charset=utf-8")
    assert named.headers["content-type"] == "text/html; charset=utf-8"
