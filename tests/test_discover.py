import datetime as dt

from giin_collector.discover import dataeye, shirasagi
from giin_collector.discover.html_util import anchors
from giin_collector.discover.model import (
    STATUS_REJECTED, Candidate, CandidateStore, FileLink, guess_format,
)
from giin_collector.discover.municipalities import MunicipalityIndex
from giin_collector.discover.scoring import THRESHOLD, score
from giin_collector.fetch import FetchResult
from giin_collector.review import suggest_link_pattern
from giin_collector.robots import Robots

TODAY = dt.date(2026, 12, 19)
CSV = [FileLink(url="x.csv", format="csv")]

MASTER = {
    code: {"団体コード": code, "都道府県": pref, "自治体名": name}
    for code, pref, name in [
        ("010006", "北海道", "北海道"), ("011002", "北海道", "札幌市"), ("016667", "北海道", "釧路町"),
        ("132098", "東京都", "町田市"), ("132063", "東京都", "府中市"), ("342076", "広島県", "府中市"),
        ("342041", "広島県", "三原市"), ("282197", "兵庫県", "三田市"),
    ]
}


# ---- robots.txt ----
def test_robots_wildcards_and_crawl_delay():
    r = Robots(
        "User-agent: *\nDisallow: /dataset/*?*\nDisallow: /dataset/search/\nAllow: /dataset/search/ok$\n"
        "Crawl-delay: 10\n\nUser-agent: Googlebot\nDisallow: /\n",
        "Mozilla/5.0 (compatible; giin-collector/0.1)",
    )
    assert r.can_fetch("https://x/dataset/abc")
    assert not r.can_fetch("https://x/dataset/abc?page=2")
    assert not r.can_fetch("https://x/dataset/search/?s[keyword]=a")
    assert r.can_fetch("https://x/dataset/search/ok")
    assert r.crawl_delay == 10


def test_robots_specific_agent_group_wins():
    r = Robots("User-agent: *\nDisallow:\n\nUser-agent: giin-collector\nDisallow: /private\n", "giin-collector/0.1")
    assert not r.can_fetch("https://x/private/a")
    assert r.can_fetch("https://x/public")


# ---- scoring ----
def test_score_roster_beats_election_data():
    roster, _ = score("三田市議会議員名簿", CSV, "2026-01-01", TODAY)
    election, _ = score("市議会議員選挙の記録", CSV, "2026-01-01", TODAY)
    stats, _ = score("【三郷市】みさと統計書（議員数）", CSV, "", TODAY)
    assert roster >= THRESHOLD > election
    assert stats < THRESHOLD


def test_score_pdf_only_and_old():
    pdf, reasons = score("議員名簿", [FileLink(url="x.pdf", format="pdf")], "2015-01-01", TODAY)
    csv_, _ = score("議員名簿", CSV, "2015-01-01", TODAY)
    assert pdf < csv_ and "PDF等のみ" in reasons and "5年以上更新なし" in reasons


# ---- municipality index ----
def test_municipality_index():
    idx = MunicipalityIndex(MASTER)
    assert idx.from_digits("282197") == "282197"
    assert idx.from_digits("t132098") == "132098"  # 5桁 → チェックディジット付き6桁
    assert idx.find_in_text("三原市_議員名簿", "広島県") == "342041"
    assert idx.find_in_text("府中市議会議員名簿", "東京都") == "132063"
    assert idx.from_name("府中市") is None  # 同名自治体は都道府県なしでは決めない
    assert idx.find_in_text("北海道議会議員名簿", "北海道") == "010006"


# ---- link pattern ----
def test_suggest_link_pattern():
    assert suggest_link_pattern("https://x/od-20261027assembly_list.csv") == r"od\-\d+assembly_list\.csv$"
    assert suggest_link_pattern("https://x/giinmeibo_20241223.csv") == r"giinmeibo_\d+\.csv$"
    assert suggest_link_pattern("https://x/resource_download/13581") == ""
    assert suggest_link_pattern("https://x/download/20261209.csv") == ""


def test_guess_format():
    assert guess_format("https://x/a.CSV") == "csv"
    assert guess_format("https://x/resource_download/1", "XLSX") == "xlsx"
    assert guess_format("https://x/a.txt") == "linkdata"


# ---- candidate store ----
def _cand(url="https://x/dataset/1", score_=60):
    return Candidate(
        団体コード="342041", 都道府県="広島県", 自治体="三原市", アダプタ="dataeye", 掲載先="x",
        タイトル="議員名簿", ページURL=url, ファイル=[FileLink("https://x/a.csv", "a", "csv")], スコア=score_,
    )


def test_store_merge_keeps_human_decision(tmp_path):
    store = CandidateStore(tmp_path)
    assert store.merge([_cand()]) == (1, 0)
    c = store.find(_cand().id[:4])
    c.状態, c.メモ = STATUS_REJECTED, "過去任期"
    store.update(c)
    assert store.merge([_cand(score_=80)]) == (0, 1)
    [again] = store.load("342041")
    assert (again.状態, again.メモ, again.スコア) == (STATUS_REJECTED, "過去任期", 80)
    assert again.best_file().format == "csv"


# ---- HTML adapters (サイトの実際のマークアップを簡略化したもの) ----
class FakeFetcher:
    def __init__(self, pages):
        self.pages = pages
        self.requested = []

    def get(self, url, **_):
        self.requested.append(url)
        return FetchResult(url=url, status=200, content=self.pages.get(url, "").encode(), content_type="text/html")


def _item(url, title, label):
    return (f'<li><a href="{url}"><dl class="p-dataset-item"><dt>{title}</dt><dd></dd>'
            f'<dd><span class="p-label u-bgc-{label}">X</span></dd></dl></a></li>')


def test_dataeye_adapter():
    base = "https://hiroshima-opendata.dataeye.jp"
    listing = _item(f"{base}/datasets/4432", "三原市_議員名簿", "csv") + _item(f"{base}/datasets/9", "統計書", "xls")
    detail = (_item(f"{base}/resources/13581", "議員名簿（第６期）", "csv")
              + "<tr><td>組織</td><td> 三原市 </td></tr><tr><td>最終更新日</td><td>2026-03-30</td></tr>")
    fetcher = FakeFetcher({
        f"{base}/datasets?keyword=%E8%AD%B0%E5%93%A1%E5%90%8D%E7%B0%BF": listing,
        f"{base}/datasets/4432": detail,
    })
    site = {"name": "広島", "base_url": base, "pref": "広島県"}
    [c] = dataeye.discover(fetcher, site, MunicipalityIndex(MASTER), "2026-12-19", log=lambda *_: None)
    assert (c.団体コード, c.更新日) == ("342041", "2026-03-30")
    assert c.ファイル[0].url == f"{base}/resource_download/13581"
    assert f"{base}/datasets/9" not in fetcher.requested  # 低得点は詳細を開かない


def test_shirasagi_adapter():
    base = "https://www.harp.lg.jp/opendata"
    listing = ('<article><header><time datetime="2026-07-14">x</time><h2><a href="/opendata/dataset/1410.html">'
               '釧路町議会議員名簿【釧路町】</a></h2></header><span class="area">釧路町</span></article>')
    detail = '<a href="/opendata/dataset/1410/resource/5/giin.csv">議員名簿 CSV</a>'
    fetcher = FakeFetcher({
        f"{base}/dataset/search/?s%5Bkeyword%5D=%E8%AD%B0%E5%93%A1%E5%90%8D%E7%B0%BF": listing,
        f"{base}/dataset/1410.html": detail,
    })
    site = {"name": "北海道", "base_url": base, "pref": "北海道"}
    [c] = shirasagi.discover(fetcher, site, MunicipalityIndex(MASTER), "2026-12-19", log=lambda *_: None)
    assert c.団体コード == "016667"
    assert c.ファイル[0].url == "https://www.harp.lg.jp/opendata/dataset/1410/resource/5/giin.csv"


def test_anchors():
    html = '<a href="../a.csv">議員 <b>名簿</b></a><a href="mailto:x">m</a><a href="b.html#top"><img alt="議会"></a>'
    assert anchors(html, "https://x/p/q/index.html") == [
        ("https://x/p/a.csv", "議員 名簿"), ("https://x/p/q/b.html", "議会"),
    ]


def test_statistics_titles_fall_below_threshold():
    for title in ["会派別議員数", "(平成28年)会派別市議会議員数", "市議会議員の年齢構成",
                  "市町長及び市町議会議員の任期満了日一覧", "請願委員会審査結果一覧表（紹介議員）"]:
        assert score(title, CSV, "2026-01-01", TODAY)[0] < THRESHOLD, title
    # ファイルが無くても名簿らしければ残す（人がページを確認する）
    assert score("厚木市議会議員名簿", [], "2026-06-23", TODAY)[0] >= THRESHOLD


def test_store_prunes_unfound_new_candidates_only(tmp_path):
    store = CandidateStore(tmp_path)
    keep_rejected = _cand("https://x/dataset/2")
    store.merge([_cand("https://x/dataset/1"), keep_rejected])
    keep_rejected.状態 = STATUS_REJECTED
    store.update(keep_rejected)
    other_site = _cand("https://y/dataset/3")
    other_site.掲載先 = "y"
    store.merge([other_site])
    # サイト x を再検索して何も見つからなかった
    store.merge([], searched={"x"})
    ids = {c.ページURL for c in store.load("342041")}
    assert ids == {"https://x/dataset/2", "https://y/dataset/3"}
    # codes で範囲を絞ると他の自治体は消さない
    store.merge([], searched={"y"}, codes={"999999"})
    assert "https://y/dataset/3" in {c.ページURL for c in store.load("342041")}


def test_shirasagi_source_url_links():
    body = ('<a href="/opendata/dataset/1410/resource/3183/source-url">議員名簿 (CSV)</a>'
            '<a href="/opendata/dataset/1410/resource/3183/source-url">議員名簿 (CSV)</a>')
    [f] = shirasagi._files(body, "https://www.harp.lg.jp/opendata/dataset/1410.html")
    assert (f.url, f.format) == ("https://www.harp.lg.jp/opendata/dataset/1410/resource/3183/source-url", "csv")


def test_link_tier():
    from giin_collector.discover.html_crawl import link_tier
    assert link_tier("議員名簿") == 0
    assert link_tier("市議会") == 1
    assert link_tier("審議会・協議会") == 2
    assert link_tier("市議会議員選挙") == 2
    assert link_tier("行財政") == 2
    assert link_tier("ごみの出し方") is None
