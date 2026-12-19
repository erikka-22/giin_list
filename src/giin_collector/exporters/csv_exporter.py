from __future__ import annotations

import csv
from pathlib import Path

from ..normalize.schema import STANDARD_COLUMNS
from ..registry import Source


def member_csv_path(members_dir: Path, source: Source) -> Path:
    return members_dir / source.都道府県 / f"{source.団体コード}_{source.自治体}.csv"


class CsvExporter:
    """data/members/{都道府県}/{団体コード}_{自治体}.csv に UTF-8（BOMなし）・LF で書く."""

    def __init__(self, members_dir: Path) -> None:
        self.members_dir = members_dir

    def export(self, source: Source, members: list[dict[str, str]]) -> str:
        path = member_csv_path(self.members_dir, source)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as f:
            # extrasaction="raise": 標準スキーマ外の列が紛れ込んだら止める（個人情報の漏れ防止）
            w = csv.DictWriter(f, fieldnames=STANDARD_COLUMNS, lineterminator="\n", extrasaction="raise")
            w.writeheader()
            w.writerows(members)
        return str(path)
