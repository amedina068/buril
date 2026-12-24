"""Property tests for the input parsers. Only the documented errors are allowed."""

import json
import string
from urllib.parse import quote, urlsplit

from hypothesis import given, settings
from hypothesis import strategies as st

from pyscrap.extract import RuleError, extract
from pyscrap.guard import url_problem
from pyscrap.params import READ, ParamError, parse_scrape_params
from pyscrap.redact import redact

# The gate runs the same examples each time. The deadline finds a slow regex, not a slow machine.
FAST = settings(max_examples=200, deadline=1000, derandomize=True, database=None)

PAGE = """<html><head><title>T</title><script>var x = 1;</script></head><body>
<h1 class="name">Name</h1><ul><li><a href="/p/1">One</a></li><li><a href="/p/2">Two</a></li></ul>
</body></html>"""
WORDS = ["h1", "a", "li", "a@href", "//a", "//li/a/@href", "count(//a)", "css", "xpath", "auto"]
WORDS += ["item", "list", "html", "text", "@href", "selector", "output", "type", "clean"]
leaves = st.none() | st.booleans() | st.integers() | st.floats() | st.text(max_size=12)
json_values = st.recursive(
    leaves | st.sampled_from(WORDS),
    lambda inner: (
        st.lists(inner, max_size=3)
        | st.dictionaries(st.sampled_from(WORDS) | st.text(max_size=6), inner, max_size=4)
    ),
    max_leaves=20,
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
@given(json_values | st.dictionaries(st.text(max_size=6), json_values, max_size=4))
def test_extract_returns_json_or_raises_rule_error(rules):
    try:
        out = extract(PAGE, rules, base_url="https://example.com/")
    except RuleError:
        return
    assert isinstance(rules, dict)
    assert out.keys() == rules.keys()
    json.dumps(out)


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
