"""文字列の正規化."""

from __future__ import annotations

import re
import unicodedata

_WS = re.compile(r"[\s　]+")
# 「該当なし」を表す記号類
_EMPTY_MARKS = {"", "-", "‐", "－", "―", "ー", "−", "—", "なし", "無し"}
_ERAS = {"明治": 1867, "大正": 1911, "昭和": 1925, "平成": 1988, "令和": 2018}
_WAREKI = re.compile(r"(明治|大正|昭和|平成|令和)\s*(元|\d+)\s*年\s*(\d+)\s*月\s*(\d+)\s*日")
_SEIREKI = re.compile(r"(\d{4})\s*[-/年.]\s*(\d{1,2})\s*[-/月.]\s*(\d{1,2})")


def normalize_header(header: str) -> str:
    """見出しの表記ゆれを吸収する（全角→半角、空白除去）."""
    return _WS.sub("", unicodedata.normalize("NFKC", header))


def clean(value: str) -> str:
    v = _WS.sub(" ", value).strip()
    return "" if v in _EMPTY_MARKS else v


def clean_name(value: str) -> str:
    """氏名の空白をすべて除く.

    原本によって「松　隈　紀　文」のような字間スペースや、姓名間の全角/半角
    スペースが混在するため、照合しやすいよう空白なしに統一する。
    氏名の漢字は NFKC で変わる字（異体字の互換文字など）があるため NFKC は掛けない。
    """
    return _WS.sub("", clean(value))


def clean_kana(value: str) -> str:
    """よみをひらがなに統一し、空白は半角1つにまとめる."""
    v = unicodedata.normalize("NFKC", clean(value))  # 半角カナ → 全角カナ
    v = "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in v)
    return _WS.sub(" ", v).strip()


def clean_number(value: str) -> str:
    """「4回」「３期」などから数字だけを取り出す。数字がなければ元の値を残す."""
    v = unicodedata.normalize("NFKC", clean(value))
    m = re.fullmatch(r"第?(\d+)\s*(回|期|期目)?", v)
    return m.group(1) if m else v


def to_iso_date(value: str) -> str:
    """和暦・西暦の日付を YYYY-MM-DD にする。解釈できなければ空文字."""
    v = unicodedata.normalize("NFKC", value or "")
    m = _WAREKI.search(v)
    if m:
        era, y, mo, d = m.groups()
        year = _ERAS[era] + (1 if y == "元" else int(y))
        return f"{year:04d}-{int(mo):02d}-{int(d):02d}"
    m = _SEIREKI.search(v)
    if m:
        y, mo, d = m.groups()
        return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}"
    return ""
