"""原本の表 → 標準スキーマの行."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..readers import Table
from .mapping import resolve_columns
from .schema import MEMBER_FIELDS, STANDARD_COLUMNS
from .text import clean, clean_kana, clean_name, clean_number, normalize_header

_CLEANERS = {
    "氏名": clean_name,
    "氏名よみ": clean_kana,
    "当選回数": clean_number,
    "議席番号": clean_number,
}


@dataclass(frozen=True)
class Context:
    """台帳と取得処理から渡す、全行に共通の値."""

    団体コード: str
    自治体名: str
    任期開始: str = ""
    任期満了: str = ""
    出典URL: str = ""
    出典データ時点: str = ""
    取得日: str = ""


HEADER_SCAN_ROWS = 15


def locate_header(table: Table, override: dict[str, list[str]] | None = None) -> Table:
    """見出し行を探す.

    Excel 由来の名簿は先頭に「〇〇市議会議員名簿」「令和5年5月15日現在」などの表題行が
    あることが多い。先頭から数行を調べ、氏名の列を含み、標準列に対応付く列が最も多い行を
    見出しとみなす。
    """
    rows = [table.headers, *table.rows]
    best: tuple[int, int] | None = None  # (対応付いた列数, 行番号)
    for i, row in enumerate(rows[:HEADER_SCAN_ROWS]):
        columns = resolve_columns(row, override)
        if "氏名" in columns and (best is None or len(columns) > best[0]):
            best = (len(columns), i)
    if best is None or best[1] == 0:
        return table
    i = best[1]
    return Table(headers=rows[i], rows=rows[i + 1:])


# 列見出しそのものが役職名で、値は「○」などの印になっている列
ROLE_MARKER_HEADERS = ("議長", "副議長")
_KANA_ONLY = re.compile(r"^[\u3041-\u309f\u30a0-\u30ff\s\u3000ー・]+$")


def _shift_merged_columns(table: Table, columns: dict[str, list[int]]) -> dict[str, list[int]]:
    """結合セルの見出しで値が右隣の列に入っている場合（見出し「氏　名」が2列分）に右へずらす."""
    n = max(len(table.rows), 1)
    shifted = {}
    for field, idx in columns.items():
        new_idx = []
        for i in idx:
            filled = sum(1 for r in table.rows if i < len(r) and r[i].strip())
            j = i + 1
            right = sum(1 for r in table.rows if j < len(r) and r[j].strip()) if j < len(table.headers) else 0
            # 見出しの列は半分未満しか埋まっておらず、見出しのない右隣の列がその倍以上埋まっている
            if (
                filled < n * 0.5
                and j < len(table.headers)
                and not table.headers[j].strip()
                and right >= max(2 * filled, n * 0.5)
            ):
                new_idx.append(j)
            else:
                new_idx.append(i)
        shifted[field] = new_idx
    return shifted


def _merge_reading_rows(records: list[dict[str, str]]) -> list[dict[str, str]]:
    """よみが別の行（議席「①」+ かな）、氏名がその次の行（議席「1」+ 漢字）にある名簿を1行にまとめる."""
    merged: list[dict[str, str]] = []
    i = 0
    while i < len(records):
        cur = records[i]
        nxt = records[i + 1] if i + 1 < len(records) else None
        if (
            nxt is not None
            and cur["議席番号"]
            and cur["議席番号"] == nxt["議席番号"]
            and _KANA_ONLY.match(cur["氏名"])
            and not _KANA_ONLY.match(nxt["氏名"])
            and not nxt["氏名よみ"]
        ):
            nxt = {**nxt, "氏名よみ": clean_kana(cur["氏名"])}
            merged.append(nxt)
            i += 2
            continue
        merged.append(cur)
        i += 1
    return merged


def normalize_table(
    table: Table, ctx: Context, override: dict[str, list[str]] | None = None
) -> list[dict[str, str]]:
    table = locate_header(table, override)
    columns = resolve_columns(table.headers, override)
    if "氏名" not in columns:
        raise ValueError(f"氏名の列が見つかりません。見出し: {table.headers}")
    columns = _shift_merged_columns(table, columns)
    normalized_headers = [normalize_header(h) for h in table.headers]
    markers = [(i, h) for i, h in enumerate(normalized_headers) if h in ROLE_MARKER_HEADERS]

    records: list[dict[str, str]] = []
    for row in table.rows:
        record = {c: "" for c in STANDARD_COLUMNS}
        record.update(vars(ctx))
        for field in MEMBER_FIELDS:
            cleaner = _CLEANERS.get(field, clean)
            values = [cleaner(row[i]) for i in columns.get(field, []) if i < len(row)]
            if field == "役職":
                values += [h for i, h in markers if i < len(row) and clean(row[i])]
            record[field] = "・".join(dict.fromkeys(v for v in values if v))
        if record["氏名"]:
            records.append(record)
    # よみの列がない名簿だけを対象にする（よみ列があれば、かなだけの氏名も本名として扱う）
    if "氏名よみ" not in columns:
        records = _merge_reading_rows(records)
    return records
