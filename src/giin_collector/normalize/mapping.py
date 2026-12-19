"""原本の列名 → 標準スキーマの列 の対応付け.

よくある列名は ALIASES で自動対応し、例外だけ mappings/{mapping_id}.toml で上書きする。

mappings/example.toml:
    [columns]
    氏名 = ["議員名"]
    役職 = ["正副議長", "三役"]
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from .schema import MEMBER_FIELDS, MULTI_VALUE_FIELDS
from .text import normalize_header

# 値は normalize_header 済みの表記で書く（全角括弧は半角になる）
ALIASES: dict[str, list[str]] = {
    "議席番号": ["議席番号", "議席", "議席No"],
    "氏名": ["氏名", "名前", "議員名", "議員氏名", "name_kanji"],
    "氏名よみ": ["氏名よみ", "よみ", "よみがな", "ふりがな", "フリガナ", "氏名(ふりがな)",
              "氏名(よみ)", "名前(かな)", "名前(ふりがな)", "かな", "カナ", "name_kana"],
    "会派": ["会派", "所属会派", "会派名"],
    "政党": ["政党", "党派", "所属政党", "所属党派", "memberOfTheParty"],
    "役職": ["役職", "正副議長", "三役", "議会役職"],
    "当選回数": ["当選回数", "当選回数(回)", "期数", "期目", "elected"],
    "選挙区": ["選挙区", "選出区"],
}


def load_override(mapping_id: str, mappings_dir: Path) -> dict[str, list[str]]:
    if not mapping_id:
        return {}
    path = mappings_dir / f"{mapping_id}.toml"
    with path.open("rb") as f:
        columns = tomllib.load(f).get("columns", {})
    unknown = set(columns) - set(MEMBER_FIELDS)
    if unknown:
        raise ValueError(f"{path}: 標準スキーマにない列です: {sorted(unknown)}")
    return {k: [v] if isinstance(v, str) else list(v) for k, v in columns.items()}


def resolve_columns(
    headers: list[str], override: dict[str, list[str]] | None = None
) -> dict[str, list[int]]:
    """標準列ごとに、値を取る原本列のインデックスを返す."""
    normalized = [normalize_header(h) for h in headers]
    result: dict[str, list[int]] = {}
    for field in MEMBER_FIELDS:
        candidates = [normalize_header(c) for c in (override or {}).get(field, ALIASES[field])]
        idx = [i for i, h in enumerate(normalized) if h in candidates]
        if not idx:
            continue
        result[field] = idx if field in MULTI_VALUE_FIELDS else idx[:1]
    return result
