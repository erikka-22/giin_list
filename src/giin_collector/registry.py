"""承認済みソース台帳 data/registry/sources.csv."""

from __future__ import annotations

import csv
from dataclasses import dataclass, fields
from pathlib import Path

from .prefectures import normalize_code

COLUMNS = [
    "団体コード", "都道府県", "自治体", "区分", "掲載先", "データセット名",
    "ページURL", "ファイルURL", "リンクパターン", "形式", "状態",
    "任期開始", "任期満了", "データ時点", "ライセンス", "mapping_id", "有効", "備考",
]


@dataclass
class Source:
    団体コード: str
    都道府県: str
    自治体: str
    区分: str = ""
    掲載先: str = ""
    データセット名: str = ""
    # データセットの紹介ページ。リンクパターンと組み合わせて最新ファイルURLを再解決する
    ページURL: str = ""
    # 原本ファイルの直リンク。リンクパターンでの解決に失敗したときの既定値
    ファイルURL: str = ""
    # ページURL内のリンクから原本を探す正規表現（ファイル名に日付が入る場合など）
    リンクパターン: str = ""
    形式: str = "csv"
    状態: str = "現職"
    任期開始: str = ""
    任期満了: str = ""
    データ時点: str = ""
    ライセンス: str = ""
    mapping_id: str = ""
    有効: str = "1"
    備考: str = ""

    @property
    def enabled(self) -> bool:
        return self.有効.strip() in ("1", "true", "TRUE", "yes")


assert [f.name for f in fields(Source)] == COLUMNS


def load_sources(path: Path) -> list[Source]:
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        missing = set(COLUMNS) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: 列が足りません: {sorted(missing)}")
        sources = [
            Source(**{k: (row.get(k) or "").strip() for k in COLUMNS}) for row in reader
        ]
    for s in sources:
        s.団体コード = normalize_code(s.団体コード)
        if not (s.ファイルURL or (s.ページURL and s.リンクパターン)):
            raise ValueError(f"{s.団体コード} {s.自治体}: ファイルURL か ページURL+リンクパターン が必要です")
    enabled_codes = [s.団体コード for s in sources if s.enabled]
    dupes = {c for c in enabled_codes if enabled_codes.count(c) > 1}
    if dupes:
        raise ValueError(f"有効なソースが1自治体に複数あります: {sorted(dupes)}")
    return sources


def save_sources(path: Path, sources: list[Source]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for s in sorted(sources, key=lambda s: s.団体コード):
            w.writerow(vars(s))
