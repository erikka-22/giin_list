"""robots.txt の解釈.

標準ライブラリの urllib.robotparser は `*` や `$` のワイルドカードを解釈しないため
（例: `Disallow: /dataset/*?*` が素通りになる）、RFC 9309 に沿った最小限の実装を持つ。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass
class _Group:
    agents: list[str] = field(default_factory=list)
    rules: list[tuple[bool, str]] = field(default_factory=list)  # (allow, pattern)
    crawl_delay: float | None = None


def _compile(pattern: str) -> re.Pattern[str]:
    anchored = pattern.endswith("$")
    body = re.escape(pattern.rstrip("$")).replace(r"\*", ".*")
    return re.compile(body + ("$" if anchored else ""))


class Robots:
    def __init__(self, text: str, user_agent: str) -> None:
        groups: list[_Group] = []
        current: _Group | None = None
        last_was_agent = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (s.strip() for s in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if not last_was_agent or current is None:
                    current = _Group()
                    groups.append(current)
                current.agents.append(value.lower())
                last_was_agent = True
                continue
            last_was_agent = False
            if current is None:
                continue
            if key in ("allow", "disallow") and value:
                current.rules.append((key == "allow", value))
            elif key == "crawl-delay":
                try:
                    current.crawl_delay = float(value)
                except ValueError:
                    pass

        ua = user_agent.lower()
        specific = [g for g in groups if any(a != "*" and a in ua for a in g.agents)]
        chosen = specific or [g for g in groups if "*" in g.agents]
        self._rules = [(allow, p, _compile(p)) for g in chosen for allow, p in g.rules]
        delays = [g.crawl_delay for g in chosen if g.crawl_delay is not None]
        self.crawl_delay: float | None = max(delays) if delays else None

    def can_fetch(self, url: str) -> bool:
        parts = urlsplit(url)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        best: tuple[int, bool] | None = None  # 最長一致、同じ長さなら Allow 優先
        for allow, pattern, regex in self._rules:
            if regex.match(path):
                key = (len(pattern), allow)
                if best is None or key > best:
                    best = key
        return True if best is None else best[1]
