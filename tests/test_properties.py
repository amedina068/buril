"""Property tests for the input parsers. Only the documented errors are allowed."""

import json
import string
from urllib.parse import quote, urlsplit

from hypothesis import given, settings
from hypothesis import strategies as st

from buril.extract import RuleError, extract
from buril.guard import url_problem
from buril.params import READ, ParamError, parse_scrape_params
from buril.redact import redact

# The gate runs the same examples each time. The deadline finds a slow regex, not a slow machine.
FAST = settings(max_examples=200, deadline=1000, derandomize=True, database=None)

PAGE = """<html><head><title>T</title><script>var x = 1;</script></head><body>
<h1 class="name">Name</h1><ul><li><a href="/p/1">One</a></li><li><a href="/p/2">Two</a></li></ul>
</body></html>"""
# Most values are valid, so that a rule often reaches the deep code. A few are not.
selectors = st.sampled_from(
    ["h1", "a", "li", "ul li", "a@href", "//a", "//li/a/@href", "count(//a)", "a[", "//[", 5, None]
)
words = st.sampled_from(["auto", "css", "xpath", "item", "list", "html", "text", "@href", "@", 5])
# A rule is a string or an object with the fields that ScrapingBee documents.
rules = st.recursive(
    selectors | st.text(max_size=8),
    lambda inner: (
        st.lists(inner, max_size=2)
        | st.dictionaries(st.text(max_size=4), inner, max_size=2)
        | st.fixed_dictionaries(
            {"selector": selectors},
            optional={
                "selector_type": words,
                "type": words,
                "output": words | st.dictionaries(st.text(max_size=4), inner, max_size=2),
                "clean": st.booleans(),
            },
        )
    ),
    max_leaves=8,
)
URLS = st.sampled_from(["https://", "http://", "HTTP://", "ftp://", "", "https://u:p@"]).flatmap(
    lambda scheme: st.text(max_size=40).map(lambda rest: scheme + rest)
)
SECRET_NAMES = ["api_key", "token", "access_token", "client_secret", "sig", "password", "auth"]


@FAST
@given(st.dictionaries(st.sampled_from(sorted(READ)) | st.text(max_size=8), st.text(max_size=30)))
def test_params_parse_or_raise_param_error(params):
    try:
        p = parse_scrape_params(params)
    except ParamError:
        return
    assert url_problem(p.url) is None
    assert 0 <= p.wait_ms <= 35000
    assert p.timeout is None or p.timeout >= 1


@FAST
@given(rules | st.dictionaries(st.text(max_size=4), rules, max_size=3))
def test_extract_returns_json_or_raises_rule_error(rules):
    try:
        out = extract(PAGE, rules, base_url="https://example.com/")
    except RuleError:
        return
    assert isinstance(rules, dict)
    assert out.keys() == rules.keys()
    json.dumps(out)


@FAST
@given(
    st.sampled_from(["a", "li a", "ul > li a", 'a[href*="/"]', "h1.name", "h9"]),
    st.sampled_from(["href", "class", "data-x"]),
    st.sampled_from(["item", "list"]),
)
def test_an_object_rule_splits_the_attribute_like_the_string_shortcut(css, attr, kind):
    shortcut = {"selector": f"{css}@{attr}", "type": kind}
    explicit = {"selector": css, "type": kind, "output": f"@{attr}"}
    out = extract(PAGE, {"s": shortcut, "e": explicit})
    assert out["s"] == out["e"]
    if kind == "item":
        assert out["s"] == extract(PAGE, {"s": f"{css}@{attr}"})["s"]


@FAST
@given(st.text())
def test_redact_takes_any_text(text):
    assert isinstance(redact(text), str)


@FAST
@given(
    st.sampled_from(SECRET_NAMES),
    st.text(alphabet=string.ascii_uppercase + string.digits, min_size=8, max_size=20),
    st.text(alphabet=string.ascii_letters + string.digits + "-._~!$&'()*+,;=:@%", min_size=1),
)
def test_redact_hides_the_secrets_of_a_url(name, value, password):
    url = f"https://user:{password}@example.com/p?{name}={value}&page=2"
    assert redact(url) == f"https://***@example.com/p?{name}=***&page=2"
    # The param of a nested, percent-encoded URL is also hidden.
    nested = f"https://example.com/?next={quote(f'https://example.com/p?{name}={value}', safe='')}"
    assert value not in redact(nested)
    # The password of a nested URL is also hidden, at each level of percent-encoding.
    inner = f"https://user:{password}@example.com/"
    for e in ("%", "%25", "%2525"):
        inner = quote(inner, safe="")
        hidden = f"https{e}3A{e}2F{e}2F***{e}40example.com{e}2F"
        assert redact(f"https://example.com/?next={inner}") == f"https://example.com/?next={hidden}"


@FAST
@given(URLS)
def test_url_problem_gives_a_reason_or_a_valid_url(url):
    problem = url_problem(url)
    if problem is not None:
        assert isinstance(problem, str)
        return
    parts = urlsplit(url)
    assert parts.scheme in ("http", "https")
    assert parts.hostname
    assert parts.port is None or 1 <= parts.port <= 65535
