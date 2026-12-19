"""giin discover の本体."""

from __future__ import annotations

import datetime as dt
from collections import Counter
from urllib.parse import urlsplit

from ..config import Config
from ..fetch import Fetcher
from . import ckan, dataeye, html_crawl, shirasagi
from .model import STATUS_REJECTED, Candidate, CandidateStore
from .municipalities import MunicipalityIndex

PORTAL_ADAPTERS = {"ckan": ckan, "dataeye": dataeye, "shirasagi": shirasagi}
ALL_ADAPTERS = (*PORTAL_ADAPTERS, "html")
URL_COLUMNS = ("オープンデータページURL", "掲載サイトURL1", "掲載サイトURL2", "掲載サイトURL3")


def _today() -> str:
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat()


def run_portals(
    fetcher: Fetcher, cfg: Config, index: MunicipalityIndex, adapters: list[str],
    pref: str | None, codes: set[str] | None, log=print,
) -> tuple[list[Candidate], set[str]]:
    """戻り値: (候補, 検索を完了した掲載先)。--pref/--only で絞った場合は掲載先を返さない（他県の候補を消さないため）."""
    found: list[Candidate] = []
    searched: set[str] = set()
    for kind in adapters:
        if kind not in PORTAL_ADAPTERS:
            continue
        for site in cfg.discover.get(kind, []):
            if pref and site.get("pref") and site["pref"] != pref:
                continue
            log(f"[{kind}] {site['name']}")
            try:
                found += PORTAL_ADAPTERS[kind].discover(fetcher, site, index, _today(), log)
                searched.add(site["name"])
            except Exception as e:  # 1サイトの失敗で全体を止めない
                log(f"  失敗: {type(e).__name__}: {e}")
    if pref or codes:
        return [c for c in found if (not pref or c.都道府県 == pref) and (not codes or c.団体コード in codes)], set()
    return found, searched


def html_targets(
    master: dict[str, dict[str, str]], cfg: Config, store: CandidateStore,
    registered: set[str], pref: str | None, codes: set[str] | None, include_done: bool,
) -> list[tuple[str, str]]:
    """自前サイト巡回の対象 (団体コード, 起点URL)."""
    threshold = int(cfg.discover.get("html", {}).get("shared_host_threshold", 3))
    host_count = Counter(
        urlsplit(row[c]).netloc for row in master.values() for c in URL_COLUMNS if row[c].startswith("http")
    )
    portal_hosts = {
        urlsplit(site["base_url"]).netloc for kind in PORTAL_ADAPTERS for site in cfg.discover.get(kind, [])
    }
    targets = []
    for code, row in master.items():
        if pref and row["都道府県"] != pref:
            continue
        if codes and code not in codes:
            continue
        if not include_done and (
            code in registered or any(c.状態 != STATUS_REJECTED for c in store.load(code))
        ):
            continue
        for col in URL_COLUMNS:
            url = row[col]
            host = urlsplit(url).netloc
            if url.startswith("http") and host_count[host] <= threshold and host not in portal_hosts:
                targets.append((code, url))
                break
    return targets


def run_html(
    fetcher: Fetcher, cfg: Config, index: MunicipalityIndex, targets: list[tuple[str, str]], log=print,
) -> list[Candidate]:
    max_pages = int(cfg.discover.get("html", {}).get("max_pages", html_crawl.DEFAULT_MAX_PAGES))
    found: list[Candidate] = []
    for i, (code, url) in enumerate(targets, 1):
        pref, name = index.name(code)
        items = html_crawl.discover_one(fetcher, code, pref, name, url, _today(), max_pages)
        log(f"[html {i}/{len(targets)}] {code} {pref}{name}: 候補{len(items)}件")
        found += items
    return found
