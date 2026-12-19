import pytest

from giin_collector.encoding import decode_bytes
from giin_collector.fetch import find_link
from giin_collector.master import parse_lg_list
from giin_collector.normalize.text import clean_number, to_iso_date
from giin_collector.prefectures import normalize_code, split_name
from giin_collector.validate import validate


@pytest.mark.parametrize(
    "value,expected",
    [("令和7年5月29日", "2025-05-29"), ("平成元年1月8日", "1989-01-08"),
     ("2026/3/30", "2026-03-30"), ("2026-12-09", "2026-12-09"), ("不明", "")],
)
def test_to_iso_date(value, expected):
    assert to_iso_date(value) == expected


def test_clean_number():
    assert clean_number("４回") == "4"
    assert clean_number("3期目") == "3"
    assert clean_number("新人") == "新人"


def test_decode_bytes():
    assert decode_bytes("議員".encode("cp932")) == "議員"
    assert decode_bytes("﻿議員".encode("utf-8")) == "議員"


def test_codes_and_names():
    assert normalize_code(11002) == "011002"
    assert split_name("011002", "北海道札幌市") == ("北海道", "札幌市")
    assert split_name("010006", "北海道") == ("北海道", "北海道")


def test_find_link():
    html = '<a href="od-giinmeibo.files/od-20261027assembly_list.csv">CSV</a><a href="x.pdf">'
    url = find_link(html, "https://example.jp/a/od-giinmeibo.html", r"assembly_list\.csv$")
    assert url == "https://example.jp/a/od-giinmeibo.files/od-20261027assembly_list.csv"
    assert find_link(html, "https://example.jp/", r"nothing") is None


def test_parse_lg_list():
    header = ("団体コード,団体名,自治体サイトのオープンデータページURL,オープンデータ掲載サイトのURL1,"
              "オープンデータ掲載サイトのURL1の名称,オープンデータ掲載サイトのURL1の概要,"
              "オープンデータ掲載サイトのURL2,オープンデータ掲載サイトのURL2の名称,オープンデータ掲載サイトのURL2の概要,"
              "オープンデータ掲載サイトのURL3,オープンデータ掲載サイトのURL3の名称,オープンデータ掲載サイトのURL3の概要,"
              "初回登録日,更新日,主な分類,API有無,ライセンス\n")
    row = "11002,北海道札幌市,http://example.jp/,,,,,,,,,,,2025/10/31,,無,CC-BY\n"
    [r] = parse_lg_list((header + row).encode("cp932"))
    assert (r["団体コード"], r["都道府県"], r["自治体名"]) == ("011002", "北海道", "札幌市")


def test_validate():
    m = lambda name, n="1": {"氏名": name, "当選回数": n}  # noqa: E731
    assert validate([], None)
    ws = validate([m("山田"), m("山田"), m("佐藤", "新人")] + [m(f"x{i}") for i in range(5)], 20)
    assert any("重複" in w for w in ws)
    assert any("数字ではない" in w for w in ws)
    assert any("大きく変化" in w for w in ws)
