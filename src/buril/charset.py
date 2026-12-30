"""The charset that an HTML page declares in a meta tag, for an answer with no charset header."""

import codecs
import re

# A browser reads the meta tag only near the start of the page.
_HEAD_BYTES = 4096
_COMMENT = re.compile(rb"<!--.*?(?:-->|$)", re.DOTALL)
# Skip full attributes, so the text of a description cannot match.
_META = re.compile(
    rb"""<meta(?=[\s/])(?:[^<>"']|"[^"]*"|'[^']*')*?(?<=[\s"'/])"""
    rb"""(?:charset\s*=\s*["']?|content\s*=\s*["']?\s*text/html\s*;\s*charset\s*=)"""
    rb"""\s*([\w.:-]+)""",
    re.IGNORECASE,
)
# The Python codec, then the name that both a browser and Python know. A browser reads some
# old charsets as a larger one, for example latin-1 as windows-1252. A codec that is not here
# does not change the page, because Python also has codecs that are not for web pages.
_NAMES = {
    "ascii": "windows-1252",
    "iso8859-1": "windows-1252",
    "iso8859-9": "windows-1254",
    "gb2312": "gb18030",
    "gbk": "gb18030",
    "gb18030": "gb18030",
    "big5": "big5-hkscs",
    "big5hkscs": "big5-hkscs",
    "shift_jis": "windows-31j",
    "cp932": "windows-31j",
    "euc_jp": "euc-jp",
    "euc_kr": "euc-kr",
    "koi8-r": "koi8-r",
    "koi8-u": "koi8-u",
    **{f"cp{n}": f"windows-{n}" for n in range(1250, 1259)},
    **{f"iso8859-{n}": f"iso-8859-{n}" for n in (2, 3, 4, 5, 6, 7, 8, 10, 13, 14, 15, 16)},
}


def of_page(content_type: str, body: bytes) -> str | None:
    """Return the charset in the meta tag of the page. None: the header or UTF-8 is correct."""
    kind = content_type.lower()
    if "charset" in kind or (kind and "html" not in kind) or _is_utf8(body):
        return None
    match = _META.search(_COMMENT.sub(b"", body[:_HEAD_BYTES]))
    if match is None:
        return None
    try:
        return _NAMES.get(codecs.lookup(match[1].decode("ascii", "ignore")).name)
    except LookupError:
        return None


def _is_utf8(body: bytes) -> bool:
    """Some UTF-8 pages have an old meta tag with another charset. The bytes are the proof."""
    try:
        body.decode()
    except UnicodeDecodeError:
        return False
    return True
