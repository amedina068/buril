import pytest
from test_ignored_params import get

from buril.extract import RuleError, extract

PAGE = """
<html><head><title>T</title>
<script type="application/ld+json">{"@type": "Product", "sku": "1"}</script></head>
<body>
  <h1 class="name">  Spider-Man
     Figure </h1>
  <ul class="cards">
    <li class="card"><a href="/p/1">One</a><span class="price">$10</span></li>
    <li class="card"><a href="/p/2">Two</a><span class="price">$20</span></li>
  </ul>
  <div class="desc">Hello <script>var x = 1;</script>world</div>
  <a class="mail" href="mailto:a@b.c">mail</a>
</body></html>
"""


def test_text_shortcut_is_clean_text():
    assert extract(PAGE, {"name": "h1.name"}) == {"name": "Spider-Man Figure"}


def test_attribute_shortcut():
    assert extract(PAGE, {"href": ".card a@href"}) == {"href": "/p/1"}


def test_at_sign_inside_brackets_is_part_of_selector():
    assert extract(PAGE, {"m": 'a[href*="@"]'}) == {"m": "mail"}


def test_an_object_rule_with_no_output_reads_the_attribute_shortcut():
    out = extract(
        PAGE,
        {
            "links": {"selector": ".card a@href", "type": "list"},
            "first": {"selector": ".card a@href", "selector_type": "css"},
            "mail": {"selector": 'a[href*="@"]', "type": "list"},
            "xpath": {"selector": "//a[@class='mail']/@href", "selector_type": "xpath"},
        },
    )
    assert out == {
        "links": ["/p/1", "/p/2"],
        "first": "/p/1",
        "mail": ["mail"],
        "xpath": "mailto:a@b.c",
    }


def test_an_object_rule_with_an_output_keeps_the_at_sign_in_the_selector():
    with pytest.raises(RuleError, match=r"^selector '\.card a@href' is not valid"):
        extract(PAGE, {"links": {"selector": ".card a@href", "output": "text"}})


def test_list_and_missing_values():
    out = extract(
        PAGE,
        {
            "links": {"selector": ".card a", "type": "list", "output": "@href"},
            "none_item": "h9",
            "none_attr": "h9@href",
            "none_list": {"selector": "h9", "type": "list"},
        },
    )
    assert out == {"links": ["/p/1", "/p/2"], "none_item": None, "none_attr": None, "none_list": []}


def test_nested_rules():
    out = extract(
        PAGE,
        {
            "cards": {
                "selector": ".card",
                "type": "list",
                "output": {"title": "a", "url": "a@href", "price": ".price"},
            }
        },
    )
    assert out["cards"] == [
        {"title": "One", "url": "/p/1", "price": "$10"},
        {"title": "Two", "url": "/p/2", "price": "$20"},
    ]


def test_nested_rule_can_match_its_own_element():
    out = extract(
        PAGE,
        {
            "links": {
                "selector": ".card a",
                "type": "list",
                "output": {"anchor": "a", "href": "a@href"},
            }
        },
    )
    assert out["links"][0] == {"anchor": "One", "href": "/p/1"}


def test_text_skips_script_and_html_is_outer():
    out = extract(
        PAGE,
        {
            "desc": ".desc",
            "ld": {
                "selector": 'script[type="application/ld+json"]',
                "type": "list",
                "output": "html",
            },
            "ld_text": 'script[type="application/ld+json"]',
        },
    )
    assert out["desc"] == "Hello world"
    assert out["ld"][0].startswith("<script")
    assert '"sku": "1"' in out["ld"][0]
    assert out["ld_text"] == ""


def test_clean_false_keeps_whitespace():
    out = extract(PAGE, {"n": {"selector": "h1", "clean": False}})
    assert out["n"].startswith("  Spider-Man\n")


def test_xpath_selector():
    assert extract(PAGE, {"t": "//h1"}) == {"t": "Spider-Man Figure"}


def test_bad_rules():
    with pytest.raises(RuleError):
        extract(PAGE, {"x": {"output": "text"}})
    with pytest.raises(RuleError):
        extract(PAGE, {"x": {"selector": "h1", "output": "markdown"}})


@pytest.mark.parametrize(
    "selector",
    [
        '//p[re:test(., "^(a+)+$")]',
        '//p[re:match(., "(a+)+$")]',
        '//p[re:replace(., "a", "g", "b")]',
        "set:distinct(//p)",
    ],
)
def test_xpath_exslt_extensions_are_refused(selector):
    # The EXSLT regex functions run a backtracking regex that can take minutes
    # and holds the GIL. The rule must fail fast with a RuleError (400).
    page = "<p>" + "a" * 5 + "!</p>"
    with pytest.raises(RuleError, match=r"is not valid"):
        extract(page, {"x": {"selector": selector, "selector_type": "xpath"}})


def test_xpath_exslt_refused_in_nested_rules():
    rules = {"rows": {"selector": "li", "type": "list", "output": {"x": '//p[re:test(., "a")]'}}}
    with pytest.raises(RuleError, match=r"is not valid"):
        extract("<ul><li><p>a</p></li></ul>", rules)


# Synthetic store pages with the shapes that real product listings use.
PRODUCT_GRID = """
<ul class="productGrid">
  <li class="product"><a href="/p/1"><h3 class="card-title">Figure One</h3></a></li>
  <li class="product"><a href="/p/2"><h3 class="card-title">Figure Two</h3></a></li>
  <li class="product"><a href="/p/3"><h3 class="card-title"> Figure
      Three </h3></a></li>
</ul>
"""


def test_product_grid_list_of_nested_items():
    out = extract(
        PRODUCT_GRID,
        {
            "items": {
                "selector": "ul.productGrid li.product",
                "type": "list",
                "output": {"url": "a@href", "title": ".card-title"},
            }
        },
    )
    assert out["items"] == [
        {"url": "/p/1", "title": "Figure One"},
        {"url": "/p/2", "title": "Figure Two"},
        {"url": "/p/3", "title": "Figure Three"},
    ]


def test_listing_permalinks_as_attribute_list():
    page = '<div><a class="permalink" href="/a">A</a><a href="/x">X</a><a class="permalink" href="/b">B</a></div>'
    out = extract(page, {"links": {"selector": "a.permalink", "type": "list", "output": "@href"}})
    assert out["links"] == ["/a", "/b"]


def test_the_text_of_a_deep_page_is_not_a_rule_error():
    html = "<div>a" + "<div>" * 1500 + "b" + "</div>" * 1500 + "c</div>"
    assert extract(html, {"text": "div"}) == {"text": "abc"}


def test_the_text_keeps_the_order_and_the_text_after_a_skipped_element():
    html = "<p>1<b>2<i>3</i>4</b>5<!-- no -->6<script>no</script>7<br>8</p>"
    assert extract(html, {"text": "p"}) == {"text": "12345678"}


def test_an_attribute_of_an_xpath_text_node_is_null():
    rule = {"selector": "//h1/text()", "selector_type": "xpath", "output": "@class"}
    assert extract(PAGE, {"a": rule, "b": {**rule, "type": "list"}}) == {"a": None, "b": [None]}


def test_a_204_answer_with_extract_rules_has_no_body(target):
    # A 204 with a body breaks the connection of the client.
    url = f"{target.url}/status/204"
    response = get({"url": url, "render_js": "false", "extract_rules": '{"a": "h1"}'})
    assert (response.status_code, response.content) == (204, b"")


def test_a_lone_surrogate_in_extract_rules_gives_400_before_the_fetch(target):
    rules = '{"\\ud800": "h1"}'
    response = get({"url": f"{target.url}/html", "render_js": "false", "extract_rules": rules})
    assert response.status_code == 400
    assert response.json()["message"].startswith("extract_rules is not valid JSON")
    assert target.requests == []


@pytest.mark.parametrize("body", ['{"a": 1}', "[1, 2]"])
@pytest.mark.parametrize("rule", ["h1", "//h1"])
def test_rules_on_a_json_body_name_the_real_problem(body, rule):
    with pytest.raises(RuleError, match=r"^extract_rules needs an HTML page, and the target sent"):
        extract(body, {"a": rule})
