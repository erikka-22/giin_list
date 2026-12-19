"""LinkData.org の「LINK」形式 TSV.

`#property` 行が列名、データ行は先頭に主語（行ID）列が付く。
"""

from __future__ import annotations

from . import Table


def read_linkdata(text: str) -> Table:
    headers: list[str] | None = None
    rows: list[list[str]] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if line.startswith("#"):
            parts = line.split("\t")
            if parts[0] == "#property":
                # URI の列名は末尾（# か / の後ろ）だけを使う
                names = [p.rsplit("#", 1)[-1].rsplit("/", 1)[-1] for p in parts[1:]]
                headers = ["_subject", *names]
            continue
        rows.append(line.split("\t"))
    if headers is None:
        raise ValueError("LinkData 形式の #property 行が見つかりません")
    return Table(headers=headers, rows=rows)
