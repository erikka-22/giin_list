"""各自治体の原本と同じ列構成・文字コードの架空データで、読込〜正規化を確かめる."""

import csv
import io

import pytest

from giin_collector.exporters.csv_exporter import CsvExporter
from giin_collector.normalize import Context, normalize_table
from giin_collector.normalize.schema import STANDARD_COLUMNS
from giin_collector.readers import read_table
from giin_collector.registry import Source

CTX = Context(団体コード="999999", 自治体名="架空市", 取得日="2026-12-19")
PERSONAL = ["住所", "電話", "郵便番号", "生年月日", "FAX", "ＦＡＸ", "年齢"]


def normalize(text: str, fmt: str = "csv", encoding: str = "utf-8"):
    return normalize_table(read_table(text.encode(encoding), fmt), CTX)


def test_iwaki_style_cp932_with_personal_columns():
    text = (
        "議席番号,氏名,よみ,党派,所属会派,正副議長,郵便番号,住所,電話,ＦＡＸ,生年月日,当選回数（回）,年齢\n"
        "1,山田太郎,ﾔﾏﾀﾞﾀﾛｳ,無所属,架空会,議長,9990000,架空町1,0000000000,0000000000,1960/1/1,３,66\n"
    )
    [m] = normalize(text, encoding="cp932")
    assert m["氏名"] == "山田太郎"
    assert m["氏名よみ"] == "やまだたろう"  # 半角カナ → ひらがな
    assert m["政党"] == "無所属"
    assert m["会派"] == "架空会"
    assert m["役職"] == "議長"
    assert m["当選回数"] == "3"  # 全角数字・単位付き見出し
    assert set(m) == set(STANDARD_COLUMNS)
    assert "架空町1" not in m.values() and "1960/1/1" not in m.values()


def test_kawanishi_style_spaced_names_and_dash_placeholder():
    text = (
        "議席番号,氏名,ふりがな,生年月日,当選回数,連絡先住所,連絡先電話番号２,所属会派,所属政党\n"
        "1,松　隈　紀　文,まつぐま　のりふみ,昭和46年4月20日,2,架空町,‐,架空会,‐\n"
    )
    [m] = normalize(text, encoding="cp932")
    assert m["氏名"] == "松隈紀文"
    assert m["氏名よみ"] == "まつぐま のりふみ"
    assert m["政党"] == ""  # 「‐」は空とみなす


def test_mihara_style_bom_and_kimoku():
    text = "﻿_id,議席番号,名前,ふりがな,所属会派,期目\n1,1,生駒 玲子,いこま れいこ,会派A,2\n"
    [m] = normalize(text)
    assert (m["議席番号"], m["氏名"], m["当選回数"]) == ("1", "生駒玲子", "2")


def test_sapporo_style_spaced_header():
    text = "氏　　　名,ふりがな,所属会派,所属会派役職,当選回数,令和8年12月9日現在\n和田　勝也,わだ　かつや,会派B,副会計,1,\n"
    [m] = normalize(text)
    assert (m["氏名"], m["会派"], m["役職"]) == ("和田勝也", "会派B", "")


def test_nagaoka_style_roles_and_niigata_style_district():
    [m] = normalize("氏名,三役,会派\n丸山　広司,監査委員（議会選出）,会派C\n")
    assert m["役職"] == "監査委員（議会選出）"
    [m] = normalize("会派,氏名,選出区,住所,自宅電話番号\n翔政会,佐藤幸雄,西区,架空町,000\n")
    assert m["選挙区"] == "西区"


def test_shimada_style_kana_header():
    [m] = normalize("名前,名前（かな）,郵便番号,住所,電話番号,当選回数,所属会派\n天野　弘,あまの　ひろし,000,架空,000,2,会派D\n", encoding="cp932")
    assert (m["氏名"], m["氏名よみ"], m["当選回数"]) == ("天野弘", "あまの ひろし", "2")


def test_linkdata_tsv():
    text = (
        "#LINK\n#lang\tja\n"
        "#property\thttp://www.w3.org/2000/01/rdf-schema#label\tname_en\tname_kanji\tname_kana\tpostalCode\taddress\telected\tmemberOfTheParty\n"
        "#object_type_xsd\tstring:ja\n"
        "1\t沈　久美\tKumi Chin\t沈　久美\tちん　くみ\t000-0000\t架空\t1\t自民\n"
    )
    [m] = normalize(text, fmt="linkdata")
    assert (m["氏名"], m["氏名よみ"], m["当選回数"], m["政党"]) == ("沈久美", "ちん くみ", "1", "自民")


def test_rows_without_name_are_skipped():
    assert normalize("氏名,会派\n,会派A\n山田,会派B\n")[0]["氏名"] == "山田"
    assert len(normalize("氏名,会派\n,会派A\n山田,会派B\n")) == 1


def test_missing_name_column_raises():
    with pytest.raises(ValueError, match="氏名"):
        normalize("会派,住所\nA,B\n")


def test_override_mapping():
    table = read_table("議員名,会派\n山田,A\n".encode(), "csv")
    [m] = normalize_table(table, CTX, {"氏名": ["議員名"]})
    assert m["氏名"] == "山田"


def test_csv_exporter_writes_only_standard_columns(tmp_path):
    members = normalize("氏名,住所,電話\n山田,架空町,000\n")
    src = Source(団体コード="999999", 都道府県="架空県", 自治体="架空市")
    path = CsvExporter(tmp_path).export(src, members)
    content = open(path, encoding="utf-8").read()
    assert path.endswith("架空県/999999_架空市.csv")
    assert next(csv.reader(io.StringIO(content))) == STANDARD_COLUMNS
    assert "架空町" not in content
    assert not content.startswith("﻿") and "\r\n" not in content


def test_title_rows_above_header_are_skipped():
    text = (
        "生駒市議会議員名簿〔議席順〕,,,,令和5年5月15日現在\n"
        ",,,,\n"
        "議席番号,氏名,ふりがな,会派名,当選回数\n"
        "1,山田　太郎,やまだ　たろう,会派A,2\n"
    )
    [m] = normalize(text)
    assert (m["議席番号"], m["氏名"], m["会派"], m["当選回数"]) == ("1", "山田太郎", "会派A", "2")


def test_csv_reader_keeps_header_detection_with_note_column():
    text = ",任期 2026.3.9～2030.3.8,,※住所の地区名以下を記載していない場合があります\n議席,氏名,ふりがな,住所\n1,佐藤花子,さとう はなこ,架空町\n"
    [m] = normalize(text)
    assert (m["議席番号"], m["氏名"]) == ("1", "佐藤花子")
    assert "架空町" not in m.values()


def test_reading_on_separate_row_is_merged():
    text = (
        "議席,氏名,電話番号\n"
        "①,たかすぎ　ちよこ,\n"
        "1,髙杉　千代子,000\n"
        "②,はしもと　ひろあつ,\n"
        "2,橋本　宏淳,000\n"
    )
    members = normalize(text)
    assert [(m["議席番号"], m["氏名"], m["氏名よみ"]) for m in members] == [
        ("1", "髙杉千代子", "たかすぎちよこ"), ("2", "橋本宏淳", "はしもとひろあつ"),
    ]


def test_hiragana_names_with_reading_column_are_not_merged():
    text = "議席,氏名,ふりがな\n1,あおい　ひろみ,あおい　ひろみ\n1,荒井　勇雄,あらい　いさお\n"
    assert len(normalize(text)) == 2


def test_merged_header_cell_shifts_to_right_column():
    text = (
        "議席,氏　　名,,住　所\n"
        "1,◎,岡　義明,架空\n"
        "2,〇,那須　亜美,架空\n"
        "3,,森下　貴史,架空\n"
        "4,,中家　悦生,架空\n"
        "5,,杉本　博美,架空\n"
        "6,,溝口　千歳,架空\n"
    )
    members = normalize(text)
    assert [m["氏名"] for m in members][:3] == ["岡義明", "那須亜美", "森下貴史"]
    assert len(members) == 6


def test_role_marker_columns():
    text = "議席番号,氏名,ふりがな,議長,副議長,会派名\n1,山田　一,やまだ はじめ,○,,A\n2,佐藤　二,さとう じろう,,○,B\n3,鈴木　三,すずき さぶろう,,,C\n"
    assert [m["役職"] for m in normalize(text)] == ["議長", "副議長", ""]
