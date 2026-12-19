"""バイト列 → 文字列の復号（BOM・UTF-8・Shift_JIS系の自動判定）."""

from __future__ import annotations

import charset_normalizer


def decode_bytes(data: bytes) -> str:
    """自治体CSVによくある文字コードを順に試して復号する.

    UTF-8 は誤判定がほぼ起きないので最初に厳密に試す。次に日本の自治体で
    最も多い cp932（Shift_JIS の Windows 拡張）を試し、どちらでもなければ
    charset-normalizer の推定に任せる。
    """
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8")
    for enc in ("utf-8", "cp932"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    best = charset_normalizer.from_bytes(data).best()
    if best is None:
        raise ValueError("文字コードを判定できませんでした")
    return str(best)
