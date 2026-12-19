"""候補の確認: 一覧・詳細・承認（台帳へ登録）・却下."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from .discover.model import STATUS_APPROVED, STATUS_REJECTED, Candidate, CandidateStore, FileLink
from .fetch import Fetcher
from .normalize import Context, locate_header, normalize_table
from .normalize.mapping import resolve_columns
from .readers import SUPPORTED_FORMATS, read_table
from .registry import Source, load_sources, save_sources


def suggest_link_pattern(file_url: str) -> str:
    """ファイル名の日付などの数字を \\d+ にした正規表現（更新でファイル名が変わる自治体向け）.

    dataeye の resource_download/ID のようにファイル名がないものは空（ID固定で取得）。
    """
    filename = urlsplit(file_url).path.rsplit("/", 1)[-1]
    if not filename or "." not in filename:
        return ""
    stem, ext = filename.rsplit(".", 1)
    pattern = "".join(r"\d+" if part.isdigit() else re.escape(part) for part in re.split(r"(\d+)", stem))
    if not re.sub(r"\\d\+", "", pattern).strip("_-\\"):  # 数字だけのファイル名は手がかりにならない
        return ""
    return f"{pattern}\\.{re.escape(ext)}$"


@dataclass
class TrialResult:
    count: int
    names: list[str]
    used: list[str]
    dropped: list[str]


def trial(fetcher: Fetcher, file: FileLink) -> TrialResult:
    """承認前に実際に取得して正規化できるか試す（保存はしない）."""
    data = fetcher.get(file.url).content
    table = locate_header(read_table(data, file.format))
    members = normalize_table(table, Context(団体コード="", 自治体名=""))
    used_idx = {i for idx in resolve_columns(table.headers).values() for i in idx}
    return TrialResult(
        count=len(members),
        names=[m["氏名"] for m in members[:5]],
        used=[h for i, h in enumerate(table.headers) if i in used_idx],
        dropped=[h for i, h in enumerate(table.headers) if i not in used_idx],
    )


def to_source(c: Candidate, file: FileLink) -> Source:
    pattern = suggest_link_pattern(file.url)
    return Source(
        団体コード=c.団体コード, 都道府県=c.都道府県, 自治体=c.自治体,
        区分="自前サイト" if c.アダプタ == "html" else "共同カタログ",
        掲載先=c.掲載先, データセット名=c.タイトル, ページURL=c.ページURL, ファイルURL=file.url,
        リンクパターン=pattern, 形式=file.format, 状態="未確認", データ時点=c.更新日,
        ライセンス=c.ライセンス, 有効="1", 備考=f"候補 {c.id} から登録",
    )


def approve(
    store: CandidateStore, registry_path, candidate: Candidate, file: FileLink, replace: bool = False
) -> Source:
    if file.format not in SUPPORTED_FORMATS:
        raise ValueError(f"この形式は読み込めません: {file.format or '不明'}（{file.url}）")
    sources = load_sources(registry_path)
    current = [s for s in sources if s.団体コード == candidate.団体コード and s.enabled]
    if current and not replace:
        raise ValueError(
            f"{candidate.自治体} には有効なソースがすでにあります（{current[0].データセット名}）。"
            "置き換える場合は --replace を付けてください"
        )
    for s in current:
        s.有効 = "0"
        s.備考 = (s.備考 + f" / 候補 {candidate.id} に置き換え").strip(" /")
    source = to_source(candidate, file)
    save_sources(registry_path, [*sources, source])
    candidate.状態 = STATUS_APPROVED
    store.update(candidate)
    return source


def reject(store: CandidateStore, candidate: Candidate, reason: str = "") -> None:
    candidate.状態 = STATUS_REJECTED
    candidate.メモ = reason
    store.update(candidate)
