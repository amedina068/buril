"""ScrapingBee `extract_rules`, run locally.

Callers send the rules that ScrapingBee documents at
https://www.scrapingbee.com/documentation/data-extraction/ and read the JSON
result. This module must return the same JSON shape:

- A string rule is a shortcut: "h1" is the text of the first match, and
  "a@href" is the href attribute of the first match.
- A dict rule has `selector`, `selector_type` (auto, css, xpath), `type`
  (item, list), `output` (text, html, @attr, or a nested dict of rules) and
  `clean` (default true).
- A dict rule with no `output` also reads the "a@href" shortcut in its CSS
  selector. ScrapingBee does not document this form, but clients send it.
- `html` is the outer HTML of the element.
- `text` does not include the contents of <script> and <style>. To read
  ld+json, use `output: html`.
- An item with no match is null. A list with no match is [].
- A nested rule can match the element that holds it. For example, a list of
  "a" elements with the nested rule {"anchor": "a"} gives the text of each "a".
"""

import re
from collections.abc import Iterator
from typing import TypedDict

from lxml import etree
from parsel import Selector
from parsel.csstranslator import HTMLTranslator

_SKIP_TEXT = {"script", "style", "noscript", "template"}
_WS = re.compile(r"\s+")
_translator = HTMLTranslator()

type Json = dict[str, Json] | list[Json] | str | int | float | bool | None


class RuleError(ValueError):
    """The extract_rules value is not valid."""


class _Rule(TypedDict):
    selector: str
    selector_type: str
    output: Json
    type: str
    clean: Json


class _Selector(Selector):
    """A parsel Selector with no EXSLT prefixes.

    parsel binds the `re` and `set` prefixes by default. The EXSLT regex
    functions run a backtracking regex that can take minutes and holds the
    GIL, so one rule can stop the server. Without the prefixes, an XPath that
    uses them is not valid. XPath 1.0 cannot bind a prefix in the expression.
    """

    _default_namespaces: dict[str, str] = {}  # noqa: RUF012 - parsel reads this class attribute


def extract(html: str, rules: Json, base_url: str | None = None) -> dict[str, Json]:
    if not isinstance(rules, dict):
        raise RuleError("extract_rules must be a JSON object")
    root = _Selector(text=html, base_url=base_url or "")
    if rules and root.type == "json":
        raise RuleError("extract_rules needs an HTML page, and the target sent JSON")
    try:
        return _apply(root, rules)
    except RecursionError:
        raise RuleError("extract_rules is nested too deeply") from None


def _apply(node: Selector, rules: dict[str, Json]) -> dict[str, Json]:
    return {name: _rule(node, name, rule) for name, rule in rules.items()}


def _normalize(name: str, rule: Json) -> _Rule:
    if isinstance(rule, str):
        selector, output = _shortcut(rule)
        return _Rule(
            selector=selector, selector_type="auto", output=output, type="item", clean=True
        )
    if isinstance(rule, dict):
        if "selector" not in rule:
            raise RuleError(f"rule {name!r} has no selector")
        selector = _string(name, rule, "selector", "")
        selector_type = _string(name, rule, "selector_type", "auto")
        out = rule.get("output", "text")
        # With no output, "a@href" in an object rule is also the attribute shortcut.
        if "output" not in rule and selector_type != "xpath":
            selector, out = _shortcut(selector)
        return _Rule(
            selector=selector,
            selector_type=selector_type,
            output=out,
            type=_string(name, rule, "type", "item"),
            clean=rule.get("clean", True),
        )
    raise RuleError(f"rule {name!r} must be a string or an object")


def _shortcut(selector: str) -> tuple[str, str]:
    """Split "a@href" into the selector "a" and the output "@href". Else the output is text.

    An "@" inside brackets belongs to the selector, for example a[href*="@"].
    An XPath keeps its "@", for example //a/@href.
    """
    at = selector.rfind("@")
    if at > 0 and "]" not in selector[at:] and not selector.startswith("/"):
        return selector[:at], selector[at:]
    return selector, "text"


def _string(name: str, rule: dict[str, Json], field: str, default: str) -> str:
    value = rule.get(field, default)
    if not isinstance(value, str):
        raise RuleError(f"rule {name!r} has a {field} that is not a string")
    return value


def _rule(node: Selector, name: str, raw: Json) -> Json:
    rule = _normalize(name, raw)
    if rule["type"] not in ("item", "list"):
        raise RuleError(f"rule {name!r} has an unknown type {rule['type']!r}")

    matches = _select(node, rule["selector"], rule["selector_type"])
    if rule["type"] == "item":
        return _output(matches[0], rule) if matches else None
    return [_output(m, rule) for m in matches]


def _select(node: Selector, selector: str, selector_type: str) -> list[Selector]:
    is_xpath = selector_type == "xpath" or (selector_type == "auto" and selector.startswith("/"))
    try:
        if is_xpath:
            return list(node.xpath(selector))
        found = list(node.css(selector))
    except RecursionError:
        raise
    except Exception as exc:  # parsel raises several exception types for a bad selector
        raise RuleError(f"selector {selector!r} is not valid: {exc}") from exc

    if not found and _matches_self(node, selector):
        return [node]
    return found


def _matches_self(node: Selector, css: str) -> bool:
    if not isinstance(node.root, etree._Element):
        return False
    try:
        return bool(node.root.xpath(_translator.css_to_xpath(css, prefix="self::")))
    except Exception:  # noqa: BLE001 - a selector that cannot match the element alone
        # A selector with a combinator ("div a") cannot match the element alone.
        return False


def _output(el: Selector, rule: _Rule) -> Json:
    output = rule["output"]
    if isinstance(output, dict):
        return _apply(el, output)
    if not isinstance(output, str):
        raise RuleError(f"output {output!r} is not supported")
    if output.startswith("@"):
        # An XPath can select a text node, which has no attributes.
        return el.attrib.get(output[1:]) if isinstance(el.root, etree._Element) else None
    if output == "html":
        return str(el.get())  # parsel types get() as Any. For HTML, it is a str.
    if output == "text":
        return _text(el, clean=bool(rule["clean"]))
    raise RuleError(f"output {output!r} is not supported")


def _text(el: Selector, *, clean: bool) -> str:
    root = el.root
    text = "".join(_itertext(root)) if isinstance(root, etree._Element) else str(root)
    return _WS.sub(" ", text).strip() if clean else text


def _itertext(element: etree._Element) -> Iterator[str]:
    """Give the text in document order. No recursion, because a page can nest very deep."""
    stack: list[etree._Element | str] = [element]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            yield item
        # The tag of a comment is not a str. Its tail is already in the stack.
        elif isinstance(item.tag, str) and item.tag.lower() not in _SKIP_TEXT:
            if item.text:
                yield item.text
            for child in reversed(item):
                if child.tail:
                    stack.append(child.tail)
                stack.append(child)
