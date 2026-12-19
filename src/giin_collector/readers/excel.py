from __future__ import annotations

import io

from openpyxl import load_workbook

from . import Table


def read_xlsx(data: bytes) -> Table:
    """最初のシートを読む。最初の空でない行を見出しとみなす."""
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = [
        ["" if v is None else str(v) for v in row]
        for row in ws.iter_rows(values_only=True)
        if any(v not in (None, "") for v in row)
    ]
    if not rows:
        return Table([], [])
    return Table(headers=rows[0], rows=rows[1:])


def read_xls(data: bytes) -> Table:
    """旧形式 .xls の最初のシート."""
    import xlrd

    book = xlrd.open_workbook(file_contents=data)
    sheet = book.sheet_by_index(0)
    rows = []
    for r in range(sheet.nrows):
        values = []
        for v in sheet.row_values(r):
            # 数値セルは 3.0 のように読まれるため整数なら整数表記にする
            if isinstance(v, float) and v.is_integer():
                v = int(v)
            values.append("" if v is None else str(v))
        if any(x.strip() for x in values):
            rows.append(values)
    if not rows:
        return Table([], [])
    return Table(headers=rows[0], rows=rows[1:])
