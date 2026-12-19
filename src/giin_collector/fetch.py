"""HTTP取得: ホスト単位のレート制限、robots.txt 遵守、条件付きGET、ファイルURLの再解決."""

from __future__ import annotations

import html
import re
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

from .config import HttpConfig
from .robots import Robots

_HREF = re.compile(r"""(?:href|src)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)


class RobotsDisallowed(Exception):
    pass


@dataclass
class FetchResult:
    url: str
    status: int
    content: bytes
    etag: str = ""
    last_modified: str = ""
    content_type: str = ""

    @property
    def not_modified(self) -> bool:
        return self.status == 304


class Fetcher:
    def __init__(self, cfg: HttpConfig) -> None:
        self.cfg = cfg
        self.client = httpx.Client(
            headers={"User-Agent": cfg.user_agent},
            timeout=cfg.timeout_seconds,
            follow_redirects=True,
        )
        self._last_access: dict[str, float] = {}
        self._robots: dict[str, Robots | None] = {}

    def close(self) -> None:
        self.client.close()

    def __enter__(self) -> Fetcher:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _interval(self, host: str) -> float:
        """設定の間隔と robots.txt の Crawl-delay の大きい方."""
        robots = next((r for b, r in self._robots.items() if urlsplit(b).netloc == host and r), None)
        delay = robots.crawl_delay if robots and robots.crawl_delay else 0.0
        return max(self.cfg.min_interval_seconds, delay)

    def _wait(self, host: str) -> None:
        last = self._last_access.get(host)
        if last is not None:
            delay = self._interval(host) - (time.monotonic() - last)
            if delay > 0:
                time.sleep(delay)
        self._last_access[host] = time.monotonic()

    def _allowed(self, url: str) -> bool:
        if not self.cfg.respect_robots_txt:
            return True
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if base not in self._robots:
            robots: Robots | None = None
            try:
                self._wait(parts.netloc)
                r = self.client.get(f"{base}/robots.txt")
                if r.status_code == 200 and "text/html" not in r.headers.get("content-type", ""):
                    robots = Robots(r.text, self.cfg.user_agent)
            except httpx.HTTPError:
                robots = None  # robots.txt が取れない場合は制限なしとみなす
            self._robots[base] = robots
        robots = self._robots[base]
        return robots is None or robots.can_fetch(url)

    def get(self, url: str, etag: str = "", last_modified: str = "") -> FetchResult:
        if not self._allowed(url):
            raise RobotsDisallowed(url)
        headers = {}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified
        self._wait(urlsplit(url).netloc)
        r = self.client.get(url, headers=headers)
        if r.status_code != 304:
            r.raise_for_status()
        return FetchResult(
            url=str(r.url),
            status=r.status_code,
            content=r.content if r.status_code != 304 else b"",
            etag=r.headers.get("etag", ""),
            last_modified=r.headers.get("last-modified", ""),
            content_type=r.headers.get("content-type", ""),
        )

    def resolve_file_url(self, page_url: str, pattern: str) -> str | None:
        """ページ内のリンクから pattern に一致する最初の原本URLを返す."""
        page = self.get(page_url)
        return find_link(page.content.decode("utf-8", errors="replace"), page.url, pattern)


def find_link(page_html: str, base_url: str, pattern: str) -> str | None:
    regex = re.compile(pattern)
    for href in _HREF.findall(page_html):
        href = html.unescape(href)
        if regex.search(href):
            return urljoin(base_url, href)
    return None
