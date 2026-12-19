"""出力先の拡張点.

今は CsvExporter のみ。将来、公約ウォッチの propose_local_members に取込案を
渡す KoyakuWatchExporter などを同じインターフェースで追加する。
"""

from __future__ import annotations

from typing import Protocol

from ..registry import Source


class Exporter(Protocol):
    def export(self, source: Source, members: list[dict[str, str]]) -> str:
        """出力し、出力先（パスやURL）を返す."""
        ...
