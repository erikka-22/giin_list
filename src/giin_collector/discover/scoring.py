"""候補が「現職議員の名簿」らしいかの点数付け."""

from __future__ import annotations

import datetime as dt
import re

from .model import FileLink

THRESHOLD = 40  # これ未満の候補は保存しない

_STRONG = re.compile(r"議員(名簿|一覧|名鑑)")
_MEMBER = re.compile(r"議員")
_ROSTER = re.compile(r"名簿|一覧|氏名|会派")
# 名簿以外の議会・選挙関連データ
_NEGATIVE = {
    "選挙": 35, "投票": 30, "候補者": 30, "開票": 30, "統計": 30, "報酬": 30,
    "政務活動費": 30, "会議録": 30, "議事": 20, "出席": 20, "請願": 30, "陳情": 30,
    "傍聴": 30, "職員": 30, "寄附": 30, "資産": 30, "歴代": 25, "定数": 25,
    # 人数や構成の統計（「会派別議員数」「年齢別議員数」など）
    "議員数": 45, "年齢": 35, "構成": 20, "任期満了": 30, "統計書": 30,
}
_OLD = re.compile(r"過去|旧|前期")


def score(text: str, files: list[FileLink], modified: str = "", today: dt.date | None = None) -> tuple[int, list[str]]:
    """text はタイトルやリンク文字列など。戻り値: (点数, 根拠)."""
    s, reasons = 0, []
    if _STRONG.search(text):
        s += 50
        reasons.append("「議員名簿」等の語")
    elif _MEMBER.search(text) and _ROSTER.search(text):
        s += 35
        reasons.append("「議員」と名簿系の語")
    elif _MEMBER.search(text):
        s += 15
        reasons.append("「議員」の語")

    for word, penalty in _NEGATIVE.items():
        if word in text:
            s -= penalty
            reasons.append(f"「{word}」で減点")
    if _OLD.search(text):
        s -= 15
        reasons.append("過去分の可能性")

    if any(f.readable for f in files):
        s += 15
        reasons.append("機械可読ファイルあり")
    elif files:
        s -= 10
        reasons.append("PDF等のみ")
    else:
        s -= 15
        reasons.append("ファイルなし")

    if modified:
        try:
            age = ((today or dt.date.today()) - dt.date.fromisoformat(modified[:10])).days
            if age <= 730:
                s += 10
                reasons.append("2年以内に更新")
            elif age > 365 * 5:
                s -= 10
                reasons.append("5年以上更新なし")
        except ValueError:
            pass
    return s, reasons
