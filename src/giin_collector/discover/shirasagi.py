"""SHIRASAGI 系オープンデータカタログ（北海道 harp など）.

検索結果の各データセットに地域名（span.area）が付くので、それで自治体を特定する。
北海道 harp は Crawl-delay: 60 のため、ページを開く件数を最小限にする。
静岡県は robots.txt が /dataset/search/ を禁止しているので対象外。
"""

from __future__ import annotations

import re
from urllib.parse import urlencode, urljoin

from ..fetch import Fetcher
from .html_util import anchors, text_of
from .model import Candidate, FileLink, guess_format
from .municipalities import MunicipalityIndex
from .scoring import THRESHOLD, score

QUERIES = ("議員名簿", "議員一覧")

_ARTICLE = re.compile(r"<article>(.*?)</article>", re.DOTALL)
_TITLE = re.compile(r'<h2><a href="([^"]+/dataset/\d+\.html)">(.*?)</a>', re.DOTALL)
_AREA = re.compile(r'<span class="area">(.*?)</span>')
_TIME = re.compile(r'<time datetime="([\d-]+)"')


def _files(body: str, url: str) -> list[FileLink]:
    """リソースへのリンク。ファイル直リンクのほか、外部の原本へ転送する source-url がある."""
    files: dict[str, FileLink] = {}
    for u, t in anchors(body, url):
        if not re.search(r"/resource/\d+/(source-url|[^/]+\.\w+)$", u):
            continue
        fmt = guess_format(u)
        if u.endswith("/source-url"):
            m = re.search(r"\b(CSV|XLSX|XLS|PDF)\b", t, re.IGNORECASE)
            fmt = m.group(1).lower() if m else ""
        files.setdefault(u, FileLink(url=u, name=t, format=fmt))
    return list(files.values())


def discover(fetcher: Fetcher, site: dict, index: MunicipalityIndex, today: str, log=print) -> list[Candidate]:
    base = site["base_url"].rstrip("/") + "/"
    listed: dict[str, tuple[str, list[str], str]] = {}
    for q in QUERIES:
        url = urljoin(base, "dataset/search/?" + urlencode({"s[keyword]": q}))
        body = fetcher.get(url).content.decode("utf-8", "replace")
        for art in _ARTICLE.findall(body):
            if not (m := _TITLE.search(art)):
                continue
            listed[urljoin(base, m.group(1))] = (
                text_of(m.group(2)),
                [text_of(a) for a in _AREA.findall(art)],
                (_TIME.search(art) or [None, ""])[1],
            )

    found = []
    for url, (title, areas, modified) in listed.items():
        if score(title, [], modified)[0] + 15 < THRESHOLD:  # ファイルが見つかった場合の加点を見込む
            continue
        pref = site.get("pref")
        code = next((c for a in areas if (c := index.from_name(a, pref))), None) or index.find_in_text(title, pref)
        if not code:
            continue
        body = fetcher.get(url).content.decode("utf-8", "replace")
        files = _files(body, url)
        s, reasons = score(" ".join([title, *(f.name for f in files)]), files, modified)
        if s < THRESHOLD:
            continue
        p, name = index.name(code)
        found.append(Candidate(
            団体コード=code, 都道府県=p, 自治体=name, アダプタ="shirasagi", 掲載先=site["name"],
            タイトル=title, ページURL=url, ファイル=files, 更新日=modified,
            スコア=s, 根拠=reasons, 発見日=today,
        ))
    log(f"  {site['name']}: 一覧{len(listed)}件 → 候補{len(found)}件")
    return found
