"""原本ファイルを (見出し, 行) の表に読み込む."""

from __future__ import annotations

from dataclasses import dataclass

from ..encoding import decode_bytes


@dataclass
class Table:
    headers: list[str]
    rows: list[list[str]]


SUPPORTED_FORMATS = ("csv", "xlsx", "xls", "linkdata")


def read_table(data: bytes, fmt: str) -> Table:
    fmt = fmt.strip().lower()
    if fmt == "csv":
        from .csv_reader import read_csv

        return read_csv(decode_bytes(data))
    if fmt == "linkdata":
        from .linkdata import read_linkdata

        return read_linkdata(decode_bytes(data))
    if fmt in ("xlsx", "excel"):
        from .excel import read_xlsx

        return read_xlsx(data)
    if fmt == "xls":
        from .excel import read_xls

        return read_xls(data)
    raise ValueError(f"未対応の形式です: {fmt}")
