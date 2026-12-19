"""自治体の自前サイトを辿って議員名簿のファイルを探す.

団体マスタのオープンデータページから同一ホスト内を幅優先で辿る。
「議会」「議員」などを含むリンクを優先し、ページ数の上限で打ち切る。
"""

from __future__ import annotations

import re
from collections import deque
from urllib.parse import urlsplit

from ..encoding import decode_bytes
from ..fetch import Fetcher, RobotsDisallowed
from .html_util import anchors, page_title
from .model import Candidate, FileLink, guess_format
from .scoring import THRESHOLD, score

DEFAULT_MAX_PAGES = 20
MAX_DEPTH = 3

_FILE = re.compile(r"\.(csv|xlsx|xls|txt|pdf)(\?.*)?$", re.IGNORECASE)
_PAGE = re.compile(r"(/|\.html?|\.php|\.aspx?|\.jsp|\.cgi|/[^./]+)(\?.*)?$", re.IGNORECASE)
# 辿る価値のあるリンクの優先度（小さいほど先に辿る）
_TIER0 = re.compile(r"名簿|議員一覧|meibo")
_DISTRACTOR = re.compile(r"審議会|協議会|選挙|投票|会議録|委員会|請願|陳情|中継")
_TIER1 = re.compile(r"議員|議会|giin|gikai")
_WEAK = re.compile(r"オープンデータ|opendata|open-data|データ|一覧|行政|行財政|市政|町政|村政|区政")


def link_tier(label: str) -> int | None:
    """None は辿らない。2 は起点ページからのみ辿る."""
    if _TIER0.search(label):
        return 0
    if _DISTRACTOR.search(label):
        return 2
    if _TIER1.search(label):
        return 1
    if _WEAK.search(label):
        return 2
    return None


_RELEVANT_FILE = re.compile(r"議員|議会|giin|gikai|meibo")


def discover_one(
    fetcher: Fetcher, code: str, pref: str, name: str, start_url: str, today: str,
    max_pages: int = DEFAULT_MAX_PAGES,
) -> list[Candidate]:
    host = urlsplit(start_url).netloc
    queue: deque[tuple[int, int, str]] = deque([(0, 0, start_url)])  # (優先度, 深さ, URL)
    visited: set[str] = set()
    by_page: dict[str, tuple[str, list[tuple[FileLink, str]]]] = {}

    while queue and len(visited) < max_pages:
        # 優先度の高いもの、浅いものから
        queue = deque(sorted(queue, key=lambda x: (x[0], x[1])))
        _, depth, url = queue.popleft()
        if url in visited:
            continue
        visited.add(url)
        try:
            res = fetcher.get(url)
        except RobotsDisallowed:
            continue
        except Exception:
            continue
        if "html" not in res.content_type:
            continue
        body = decode_bytes(res.content) if res.content else ""
        title = page_title(body)

        for link, text in anchors(body, res.url):
            if urlsplit(link).netloc != host:
                continue
            if _FILE.search(link):
                if _RELEVANT_FILE.search(text + " " + link) or _TIER0.search(title):
                    fl = FileLink(url=link, name=text, format=guess_format(link))
                    by_page.setdefault(res.url, (title, []))[1].append((fl, text))
                continue
            if depth + 1 > MAX_DEPTH or link in visited or not _PAGE.search(link):
                continue
            tier = link_tier(text + " " + link)
            if tier is None or (tier == 2 and depth > 0):
                continue
            queue.append((tier, depth + 1, link))

    found = []
    for page_url, (title, items) in by_page.items():
        files = [f for f, _ in items]
        text = " ".join([title, *(t for _, t in items)])
        s, reasons = score(text, files)
        if s >= THRESHOLD:
            found.append(Candidate(
                団体コード=code, 都道府県=pref, 自治体=name, アダプタ="html", 掲載先=f"{name}ホームページ",
                タイトル=title or page_url, ページURL=page_url, ファイル=files,
                スコア=s, 根拠=[*reasons, f"{len(visited)}ページ巡回"], 発見日=today,
            ))
    return found
