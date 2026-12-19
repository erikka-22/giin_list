"""dataeye 系カタログ（埼玉県・宮城県・広島県・岩手県など）.

キーワード検索の一覧 → 点数の高いものだけデータセットページを開いてファイルを取る。
"""

from __future__ import annotations

import re
from urllib.parse import urlencode

from ..fetch import Fetcher
from ..normalize.text import to_iso_date
from .html_util import text_of
from .model import Candidate, FileLink
from .municipalities import MunicipalityIndex
from .scoring import THRESHOLD, score

QUERIES = ("議員名簿", "議員一覧")
MAX_PAGES = 5

_ITEM = re.compile(
    r'<a href="([^"]+/(datasets|resources)/(\d+))"[^>]*>\s*<dl class="p-dataset-item">\s*<dt>(.*?)</dt>(.*?)</dl>',
    re.DOTALL,
)
_LABEL = re.compile(r"u-bgc-(\w+)")
_ORG = re.compile(r"<td>\s*組織\s*</td>\s*<td>(.*?)</td>", re.DOTALL)
_UPDATED = re.compile(r"<td>\s*最終更新日\s*</td>\s*<td>(.*?)</td>", re.DOTALL)
_LICENSE = re.compile(r"<td>\s*ライセンス\s*</td>\s*<td>(.*?)</td>", re.DOTALL)


def discover(fetcher: Fetcher, site: dict, index: MunicipalityIndex, today: str, log=print) -> list[Candidate]:
    base = site["base_url"].rstrip("/")
    listed: dict[str, tuple[str, list[str]]] = {}
    for q in QUERIES:
        for page in range(1, MAX_PAGES + 1):
            params = {"keyword": q} | ({"page": page} if page > 1 else {})
            body = fetcher.get(f"{base}/datasets?{urlencode(params)}").content.decode("utf-8", "replace")
            items = [(u, text_of(t), _LABEL.findall(rest)) for u, kind, _, t, rest in _ITEM.findall(body) if kind == "datasets"]
            for url, title, labels in items:
                listed[url] = (title, labels)
            if f"page={page + 1}" not in body:
                break

    found = []
    for url, (title, labels) in listed.items():
        # 一覧の段階で点数が足りないものはページを開かない（リクエスト節約）
        pre, _ = score(title, [FileLink(url="", format=l.lower()) for l in labels])
        if pre < THRESHOLD:
            continue
        c = _detail(fetcher, url, title, site, index, today)
        if c and c.スコア >= THRESHOLD:
            found.append(c)
    log(f"  {site['name']}: 一覧{len(listed)}件 → 候補{len(found)}件")
    return found


def _detail(fetcher: Fetcher, url: str, title: str, site: dict, index: MunicipalityIndex, today: str) -> Candidate | None:
    body = fetcher.get(url).content.decode("utf-8", "replace")
    org = text_of(m.group(1)) if (m := _ORG.search(body)) else ""
    pref = site.get("pref")
    code = index.find_in_text(title, pref) or index.find_in_text(org, pref)
    if not code:
        return None
    base = site["base_url"].rstrip("/")
    files = [
        FileLink(url=f"{base}/resource_download/{rid}", name=text_of(name), format=(_LABEL.findall(rest) or [""])[0].lower())
        for _, kind, rid, name, rest in _ITEM.findall(body)
        if kind == "resources"
    ]
    updated = text_of(m.group(1)) if (m := _UPDATED.search(body)) else ""
    modified = to_iso_date(updated)
    s, reasons = score(" ".join([title, *(f.name for f in files)]), files, modified)
    p, name = index.name(code)
    return Candidate(
        団体コード=code, 都道府県=p, 自治体=name, アダプタ="dataeye", 掲載先=site["name"],
        タイトル=title, ページURL=url, ファイル=files, 更新日=modified,
        ライセンス=text_of(m.group(1)) if (m := _LICENSE.search(body)) else "",
        スコア=s, 根拠=reasons, 発見日=today,
    )
