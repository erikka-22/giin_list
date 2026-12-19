"""CKAN の package_search API（BODIK、東京都カタログなど）.

組織名に団体コードが入っている（BODIK: '282197'、東京都: 't132098'）ので、それで自治体を特定する。
"""

from __future__ import annotations

import json
from urllib.parse import urlencode

from ..fetch import Fetcher
from .model import Candidate, FileLink, guess_format
from .municipalities import MunicipalityIndex
from .scoring import THRESHOLD, score

QUERIES = ("議員名簿", "議員 一覧", "議会議員")
ROWS = 100


def discover(fetcher: Fetcher, site: dict, index: MunicipalityIndex, today: str, log=print) -> list[Candidate]:
    base = site["base_url"].rstrip("/")
    seen: dict[str, Candidate] = {}
    for q in QUERIES:
        start = 0
        while True:
            url = f"{base}/api/3/action/package_search?" + urlencode({"q": q, "rows": ROWS, "start": start})
            result = json.loads(fetcher.get(url).content)["result"]
            for pkg in result["results"]:
                c = _to_candidate(pkg, site, index, today)
                if c and c.スコア >= THRESHOLD:
                    seen[c.ページURL] = c
            start += ROWS
            if start >= result["count"] or start >= 1000:
                break
    log(f"  {site['name']}: {len(seen)}件")
    return list(seen.values())


def _to_candidate(pkg: dict, site: dict, index: MunicipalityIndex, today: str) -> Candidate | None:
    org = pkg.get("organization") or {}
    code = index.from_digits(org.get("name", "")) or index.from_name(org.get("title", ""), site.get("pref"))
    if not code:
        return None
    pref, name = index.name(code)
    files = [
        FileLink(url=r["url"], name=r.get("name") or "", format=guess_format(r["url"], r.get("format") or ""))
        for r in pkg.get("resources", [])
        if r.get("url")
    ]
    title = pkg.get("title") or pkg["name"]
    modified = (pkg.get("metadata_modified") or "")[:10]
    text = " ".join([title, *(f.name for f in files)])
    s, reasons = score(text, files, modified)
    return Candidate(
        団体コード=code, 都道府県=pref, 自治体=name, アダプタ="ckan", 掲載先=site["name"],
        タイトル=title, ページURL=f"{site['base_url'].rstrip('/')}/dataset/{pkg['name']}",
        ファイル=files, 更新日=modified, ライセンス=pkg.get("license_title") or "",
        スコア=s, 根拠=reasons, 発見日=today,
    )
