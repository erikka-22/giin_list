"""団体マスタを使った自治体の特定."""

from __future__ import annotations

import re

from ..prefectures import PREFECTURES


class MunicipalityIndex:
    def __init__(self, master: dict[str, dict[str, str]]) -> None:
        self.by_code = master
        self.by_code5 = {code[:5]: code for code in master}
        self.by_pref: dict[str, dict[str, str]] = {}
        for code, row in master.items():
            self.by_pref.setdefault(row["都道府県"], {})[row["自治体名"]] = code

    def name(self, code: str) -> tuple[str, str]:
        row = self.by_code[code]
        return row["都道府県"], row["自治体名"]

    def from_digits(self, text: str) -> str | None:
        """'282197' や 't132098' のような組織名から団体コードを得る."""
        m = re.search(r"(\d{6}|\d{5})", text)
        if not m:
            return None
        digits = m.group(1)
        if len(digits) == 6 and digits in self.by_code:
            return digits
        return self.by_code5.get(digits[:5])

    def find_in_text(self, text: str, pref: str | None = None) -> str | None:
        """文中に現れる自治体名のうち最も長いもの（同名自治体があるため都道府県で絞る）."""
        prefs = [pref] if pref else PREFECTURES
        best: tuple[int, str] | None = None
        for p in prefs:
            for name, code in self.by_pref.get(p, {}).items():
                if name and name in text and (best is None or len(name) > best[0]):
                    best = (len(name), code)
        if best is None and not pref:
            return None
        return best[1] if best else None

    def from_name(self, name: str, pref: str | None = None) -> str | None:
        name = name.strip()
        if pref:
            return self.by_pref.get(pref, {}).get(name)
        hits = [codes[name] for codes in self.by_pref.values() if name in codes]
        return hits[0] if len(hits) == 1 else None
