"""最小限のHTML解析（依存を増やさないため正規表現で十分な範囲に限る）."""

from __future__ import annotations

import html
import re
from urllib.parse import urljoin, urldefrag

_ANCHOR = re.compile(r"<a\s[^>]*?href\s*=\s*[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<[^>]+>")
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_WS = re.compile(r"\s+")


def text_of(fragment: str) -> str:
    return _WS.sub(" ", html.unescape(_TAG.sub(" ", fragment))).strip()


def page_title(page: str) -> str:
    m = _TITLE.search(page)
    return text_of(m.group(1)) if m else ""


def anchors(page: str, base_url: str) -> list[tuple[str, str]]:
    """(絶対URL, リンク文字列) の一覧。javascript: や mailto: は除く."""
    result = []
    for href, inner in _ANCHOR.findall(page):
        href = html.unescape(href).strip()
        if href.startswith(("javascript:", "mailto:", "tel:", "#")):
            continue
        url = urldefrag(urljoin(base_url, href))[0]
        # 画像リンクは alt を文字列として使う
        alt = " ".join(re.findall(r"alt\s*=\s*[\"']([^\"']*)", inner))
        result.append((url, text_of(inner) or alt))
    return result
