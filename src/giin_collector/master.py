"""デジタル庁「オープンデータに取り組む地方公共団体の一覧」→ data/master/lg_list.csv."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from .encoding import decode_bytes
from .prefectures import normalize_code, split_name

# (出力列, 原本列)
COLUMN_MAP = [
    ("団体コード", "団体コード"),
    ("都道府県", None),
    ("自治体名", None),
    ("団体名", "団体名"),
    ("オープンデータページURL", "自治体サイトのオープンデータページURL"),
    ("掲載サイトURL1", "オープンデータ掲載サイトのURL1"),
    ("掲載サイト名称1", "オープンデータ掲載サイトのURL1の名称"),
    ("掲載サイトURL2", "オープンデータ掲載サイトのURL2"),
    ("掲載サイト名称2", "オープンデータ掲載サイトのURL2の名称"),
    ("掲載サイトURL3", "オープンデータ掲載サイトのURL3"),
    ("掲載サイト名称3", "オープンデータ掲載サイトのURL3の名称"),
    ("更新日", "更新日"),
    ("API有無", "API有無"),
    ("ライセンス", "ライセンス"),
]


def parse_lg_list(data: bytes) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(decode_bytes(data)))
    required = {src for _, src in COLUMN_MAP if src}
    missing = required - set(reader.fieldnames or [])
    if missing:
        raise ValueError(f"一覧CSVの列が想定と違います。足りない列: {sorted(missing)}")
    rows = []
    for raw in reader:
        if not (raw.get("団体コード") or "").strip():
            continue
        code = normalize_code(raw["団体コード"])
        pref, name = split_name(code, raw["団体名"].strip())
        row = {dst: (raw[src] or "").strip() if src else "" for dst, src in COLUMN_MAP}
        row.update(団体コード=code, 都道府県=pref, 自治体名=name)
        rows.append(row)
    rows.sort(key=lambda r: r["団体コード"])
    return rows


def write_master(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[c for c, _ in COLUMN_MAP], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def load_master(path: Path) -> dict[str, dict[str, str]]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        return {r["団体コード"]: r for r in csv.DictReader(f)}
