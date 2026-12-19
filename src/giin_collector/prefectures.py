"""都道府県コード（団体コード先頭2桁）と名称."""

PREFECTURES = [
    "北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県",
    "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県",
    "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県", "岐阜県",
    "静岡県", "愛知県", "三重県", "滋賀県", "京都府", "大阪府", "兵庫県",
    "奈良県", "和歌山県", "鳥取県", "島根県", "岡山県", "広島県", "山口県",
    "徳島県", "香川県", "愛媛県", "高知県", "福岡県", "佐賀県", "長崎県",
    "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県",
]


def normalize_code(code: str | int) -> str:
    """団体コードを先頭ゼロ付き6桁の文字列にする（Excel等で落ちたゼロを補う）."""
    s = str(code).strip()
    if not s.isdigit() or len(s) > 6:
        raise ValueError(f"団体コードが不正です: {code!r}")
    return s.zfill(6)


def prefecture_of(code: str) -> str:
    return PREFECTURES[int(normalize_code(code)[:2]) - 1]


def split_name(code: str, full_name: str) -> tuple[str, str]:
    """「北海道札幌市」→ ("北海道", "札幌市")。都道府県自体は自治体名も同じにする."""
    pref = prefecture_of(code)
    if full_name == pref:
        return pref, pref
    if full_name.startswith(pref):
        return pref, full_name[len(pref):]
    return pref, full_name
