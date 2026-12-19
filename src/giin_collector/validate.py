"""正規化結果の検査。問題は止めずに警告として報告する."""

from __future__ import annotations

from collections import Counter

from .normalize.schema import MEMBER_FIELDS

# 前回からの行数の変化がこの割合を超えたら警告（改選・取り違えの検知）
ROW_CHANGE_THRESHOLD = 0.3


def validate(members: list[dict[str, str]], previous_count: int | None) -> list[str]:
    warnings: list[str] = []
    if not members:
        return ["議員が0人です（原本の取り違えや形式変更の可能性）"]

    dupes = [n for n, c in Counter(m["氏名"] for m in members).items() if c > 1]
    if dupes:
        warnings.append(f"氏名の重複: {', '.join(dupes)}")

    bad = [m["当選回数"] for m in members if m["当選回数"] and not m["当選回数"].isdigit()]
    if bad:
        warnings.append(f"当選回数が数字ではない値: {', '.join(sorted(set(bad)))}")

    if previous_count:
        change = abs(len(members) - previous_count) / previous_count
        if change > ROW_CHANGE_THRESHOLD:
            warnings.append(f"人数が大きく変化: {previous_count} → {len(members)}")

    if len(members) < 5:
        warnings.append(f"人数が少なすぎます: {len(members)}人")
    return warnings


def empty_fields(members: list[dict[str, str]]) -> list[str]:
    """全員分が空の項目（原本に無い項目）."""
    return [f for f in MEMBER_FIELDS if not any(m[f] for m in members)]
