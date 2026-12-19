from __future__ import annotations

import csv
import io

from . import Table


def read_csv(text: str) -> Table:
    rows = [r for r in csv.reader(io.StringIO(text)) if any(c.strip() for c in r)]
    if not rows:
        return Table([], [])
    return Table(headers=rows[0], rows=rows[1:])
