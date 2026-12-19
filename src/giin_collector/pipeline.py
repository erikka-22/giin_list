"""台帳の1ソースについて 取得 → 正規化 → 検査 → 出力 を行う."""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .exporters.base import Exporter
from .exporters.csv_exporter import member_csv_path
from .fetch import Fetcher
from .normalize import Context, locate_header, normalize_table
from .normalize.mapping import load_override, resolve_columns
from .readers import read_table
from .registry import Source
from .validate import empty_fields, validate

JST = dt.timezone(dt.timedelta(hours=9))


@dataclass
class Outcome:
    source: Source
    status: str  # updated / unchanged / error
    message: str = ""
    warnings: list[str] = field(default_factory=list)
    count: int = 0
    output: str = ""


def meta_path(source: Source) -> Path:
    return config.META_DIR / f"{source.団体コード}.json"


def raw_path(source: Source) -> Path:
    ext = {"linkdata": "txt", "excel": "xlsx"}.get(source.形式.lower(), source.形式.lower())
    return config.RAW_CACHE_DIR / f"{source.団体コード}.{ext}"


def load_meta(source: Source) -> dict:
    p = meta_path(source)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _previous_count(source: Source) -> int | None:
    p = member_csv_path(config.MEMBERS_DIR, source)
    if not p.exists():
        return None
    with p.open(encoding="utf-8", newline="") as f:
        return sum(1 for _ in csv.DictReader(f))


def _resolve_url(fetcher: Fetcher, source: Source) -> str:
    if source.ページURL and source.リンクパターン:
        try:
            url = fetcher.resolve_file_url(source.ページURL, source.リンクパターン)
            if url:
                return url
        except Exception:
            pass
        if not source.ファイルURL:
            raise RuntimeError("ページ内に リンクパターン に一致するリンクがありません")
    return source.ファイルURL


def build(
    source: Source,
    data: bytes,
    file_url: str,
    fetched_at: dt.datetime,
    exporters: list[Exporter],
    http_meta: dict | None = None,
) -> Outcome:
    """原本バイト列から共通形式を作って出力し、メタ情報を保存する."""
    override = load_override(source.mapping_id, config.MAPPINGS_DIR)
    table = locate_header(read_table(data, source.形式), override)
    ctx = Context(
        団体コード=source.団体コード,
        自治体名=source.自治体,
        任期開始=source.任期開始,
        任期満了=source.任期満了,
        出典URL=source.ページURL or file_url,
        出典データ時点=source.データ時点,
        取得日=fetched_at.date().isoformat(),
    )
    members = normalize_table(table, ctx, override)
    warnings = validate(members, _previous_count(source))
    outputs = [e.export(source, members) for e in exporters]

    used = {i for idx in resolve_columns(table.headers, override).values() for i in idx}
    meta = {
        "団体コード": source.団体コード,
        "自治体名": source.自治体,
        "ページURL": source.ページURL,
        "ファイルURL": file_url,
        "ライセンス": source.ライセンス,
        "sha256": hashlib.sha256(data).hexdigest(),
        "取得日時": fetched_at.isoformat(timespec="seconds"),
        "行数": len(members),
        # 見出しのみ記録（値は記録しない）。どの列を使い、どの列を捨てたかを確認するため
        "使用した列": [h for i, h in enumerate(table.headers) if i in used],
        "除外した列": [h for i, h in enumerate(table.headers) if i not in used],
        "原本に無い項目": empty_fields(members),
        "警告": warnings,
        **(http_meta or {}),
    }
    p = meta_path(source)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return Outcome(source, "updated", warnings=warnings, count=len(members), output=", ".join(outputs))


def run_source(
    fetcher: Fetcher, source: Source, exporters: list[Exporter], force: bool = False
) -> Outcome:
    try:
        meta = load_meta(source)
        file_url = _resolve_url(fetcher, source)
        output_exists = member_csv_path(config.MEMBERS_DIR, source).exists()
        same_url = meta.get("ファイルURL") == file_url
        conditional = same_url and output_exists and not force
        result = fetcher.get(
            file_url,
            etag=meta.get("etag", "") if conditional else "",
            last_modified=meta.get("last_modified", "") if conditional else "",
        )
        if result.not_modified:
            return Outcome(source, "unchanged", "304 Not Modified", count=meta.get("行数", 0))
        sha = hashlib.sha256(result.content).hexdigest()
        if sha == meta.get("sha256") and output_exists and not force:
            return Outcome(source, "unchanged", "原本に変更なし", count=meta.get("行数", 0))

        rp = raw_path(source)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_bytes(result.content)
        return build(
            source, result.content, file_url, dt.datetime.now(JST), exporters,
            {"etag": result.etag, "last_modified": result.last_modified},
        )
    except Exception as e:  # 1自治体の失敗で全体を止めない
        return Outcome(source, "error", f"{type(e).__name__}: {e}")


def rebuild_from_cache(source: Source, exporters: list[Exporter]) -> Outcome:
    """ネットワークを使わず、キャッシュ済みの原本から作り直す（マッピング調整用）."""
    try:
        rp = raw_path(source)
        if not rp.exists():
            return Outcome(source, "error", f"原本キャッシュがありません: {rp}")
        meta = load_meta(source)
        fetched_at = (
            dt.datetime.fromisoformat(meta["取得日時"]) if "取得日時" in meta else dt.datetime.now(JST)
        )
        http_meta = {k: meta[k] for k in ("etag", "last_modified") if k in meta}
        return build(
            source, rp.read_bytes(), meta.get("ファイルURL", source.ファイルURL),
            fetched_at, exporters, http_meta,
        )
    except Exception as e:
        return Outcome(source, "error", f"{type(e).__name__}: {e}")


def write_report(outcomes: list[Outcome], path: Path) -> None:
    lines = ["# 議員名簿 取得レポート", "", f"実行: {dt.datetime.now(JST):%Y-%m-%d %H:%M} JST", ""]
    lines += ["| 団体コード | 自治体 | 結果 | 人数 | 備考 |", "|---|---|---|---|---|"]
    for o in outcomes:
        note = "<br>".join(filter(None, [o.message, *o.warnings])).replace("|", "\\|")
        lines.append(f"| {o.source.団体コード} | {o.source.都道府県}{o.source.自治体} | {o.status} | {o.count} | {note} |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
