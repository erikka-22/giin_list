"""設定とリポジトリ内のパス."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
MASTER_CSV = DATA_DIR / "master" / "lg_list.csv"
CANDIDATES_DIR = DATA_DIR / "candidates"
REGISTRY_CSV = DATA_DIR / "registry" / "sources.csv"
MEMBERS_DIR = DATA_DIR / "members"
META_DIR = MEMBERS_DIR / "_meta"
MAPPINGS_DIR = ROOT / "mappings"
REPORTS_DIR = ROOT / "reports"
# 原本のキャッシュ。個人情報を含みうるため .gitignore 済み
RAW_CACHE_DIR = ROOT / ".cache" / "raw"


@dataclass(frozen=True)
class HttpConfig:
    user_agent: str
    timeout_seconds: float
    min_interval_seconds: float
    respect_robots_txt: bool


@dataclass(frozen=True)
class Config:
    lg_list_url: str
    http: HttpConfig
    discover: dict = field(default_factory=dict)


def load_config(path: Path | None = None) -> Config:
    path = path or ROOT / "config.toml"
    with path.open("rb") as f:
        raw = tomllib.load(f)
    http = raw.get("http", {})
    return Config(
        lg_list_url=raw["lg_list_url"],
        http=HttpConfig(
            user_agent=http.get("user_agent", "Mozilla/5.0 (compatible; giin-collector)"),
            timeout_seconds=float(http.get("timeout_seconds", 30)),
            min_interval_seconds=float(http.get("min_interval_seconds", 1.0)),
            respect_robots_txt=bool(http.get("respect_robots_txt", True)),
        ),
        discover=raw.get("discover", {}),
    )
