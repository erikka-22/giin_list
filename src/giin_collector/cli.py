"""コマンドライン: giin sync-lg-list | discover | review | run | rebuild."""

from __future__ import annotations

import argparse
import sys

from . import config
from .exporters.csv_exporter import CsvExporter
from .fetch import Fetcher
from .master import load_master, parse_lg_list, write_master
from .pipeline import Outcome, rebuild_from_cache, run_source, write_report
from .prefectures import normalize_code
from .registry import load_sources
from . import review as rv
from .discover import runner
from .discover.model import STATUS_APPROVED, STATUS_NEW, STATUS_REJECTED, CandidateStore
from .discover.municipalities import MunicipalityIndex

STATUS_MARK = {"updated": "更新", "unchanged": "変更なし", "error": "エラー"}


def cmd_sync_lg_list(args: argparse.Namespace) -> int:
    cfg = config.load_config()
    with Fetcher(cfg.http) as fetcher:
        data = fetcher.get(cfg.lg_list_url).content
    rows = parse_lg_list(data)
    write_master(config.MASTER_CSV, rows)
    prefs = sum(1 for r in rows if r["団体コード"][2:5] == "000")
    print(f"{config.MASTER_CSV.relative_to(config.ROOT)}: {len(rows)}団体（都道府県 {prefs}、市区町村 {len(rows) - prefs}）")
    return 0


def _select(args: argparse.Namespace):
    sources = [s for s in load_sources(config.REGISTRY_CSV) if s.enabled]
    if args.only:
        wanted = {normalize_code(c) for c in args.only}
        sources = [s for s in sources if s.団体コード in wanted]
    master = load_master(config.MASTER_CSV)
    for s in sources:
        if master and s.団体コード not in master:
            print(f"注意: {s.団体コード} {s.自治体} は団体マスタにありません", file=sys.stderr)
    return sources


def _finish(outcomes: list[Outcome]) -> int:
    for o in outcomes:
        line = f"[{STATUS_MARK[o.status]}] {o.source.団体コード} {o.source.都道府県}{o.source.自治体}: {o.count}人"
        if o.message:
            line += f" ({o.message})"
        print(line)
        for w in o.warnings:
            print(f"    警告: {w}")
    report = config.REPORTS_DIR / "latest.md"
    write_report(outcomes, report)
    print(f"レポート: {report.relative_to(config.ROOT)}")
    return 1 if any(o.status == "error" for o in outcomes) else 0


def cmd_run(args: argparse.Namespace) -> int:
    cfg = config.load_config()
    exporters = [CsvExporter(config.MEMBERS_DIR)]
    with Fetcher(cfg.http) as fetcher:
        outcomes = [run_source(fetcher, s, exporters, force=args.force) for s in _select(args)]
    return _finish(outcomes)


def cmd_rebuild(args: argparse.Namespace) -> int:
    exporters = [CsvExporter(config.MEMBERS_DIR)]
    return _finish([rebuild_from_cache(s, exporters) for s in _select(args)])


def _need_master() -> dict:
    master = load_master(config.MASTER_CSV)
    if not master:
        raise SystemExit("団体マスタがありません。先に `giin sync-lg-list` を実行してください")
    return master


def cmd_discover(args: argparse.Namespace) -> int:
    cfg = config.load_config()
    master = _need_master()
    index = MunicipalityIndex(master)
    store = CandidateStore(config.CANDIDATES_DIR)
    codes = {normalize_code(c) for c in args.only} if args.only else None
    adapters = runner.ALL_ADAPTERS if "all" in args.adapters else args.adapters
    registered = {s.団体コード for s in load_sources(config.REGISTRY_CSV) if s.enabled}

    with Fetcher(cfg.http) as fetcher:
        found, searched = runner.run_portals(fetcher, cfg, index, list(adapters), args.pref, codes)
        new, updated = store.merge(found, searched)
        print(f"共同カタログ: 新規{new}件 / 既存更新{updated}件")
        if "html" in adapters:
            targets = runner.html_targets(master, cfg, store, registered, args.pref, codes, args.include_done)
            if args.limit:
                targets = targets[: args.limit]
            if not targets:
                print("自前サイト巡回: 対象なし（--pref / --only で絞るか --include-done を指定）")
            else:
                print(f"自前サイト巡回: {len(targets)}自治体")
                # 1自治体ずつ保存し、途中で止めても結果が残るようにする
                for code, url in targets:
                    found_one = runner.run_html(fetcher, cfg, index, [(code, url)])
                    _, name = index.name(code)
                    store.merge(found_one, {f"{name}ホームページ"}, codes={code})
    print("確認: giin review list")
    return 0


def _fmt_files(c) -> str:
    return " ".join(sorted({f.format.upper() or "?" for f in c.ファイル})) or "ファイルなし"


def cmd_review(args: argparse.Namespace) -> int:
    store = CandidateStore(config.CANDIDATES_DIR)
    if args.action == "list":
        sources = [s for s in load_sources(config.REGISTRY_CSV) if s.enabled]
        registered = {s.団体コード for s in sources}
        registered_urls = {u for s in sources for u in (s.ページURL, s.ファイルURL) if u}

        def already_registered(c) -> bool:
            return c.ページURL in registered_urls or any(f.url in registered_urls for f in c.ファイル)

        items = [
            c for c in store.load_all()
            if (args.all or (c.状態 == STATUS_NEW and not already_registered(c)))
            and (not args.pref or c.都道府県 == args.pref)
        ]
        items.sort(key=lambda c: (-c.スコア, c.団体コード))
        if not items:
            print("未確認の候補はありません")
        for c in items:
            mark = " [台帳登録済み]" if c.団体コード in registered and c.状態 == STATUS_NEW else ""
            print(f"{c.id}  {c.スコア:>3}点  {c.状態}  {c.団体コード} {c.都道府県}{c.自治体}  "
                  f"{c.タイトル}  ({_fmt_files(c)}, {c.更新日 or '更新日不明'}){mark}")
        print(f"\n{len(items)}件。詳細: giin review show <id> / 承認: giin review approve <id> / 却下: giin review reject <id>")
        return 0

    c = store.find(args.id)
    if c is None:
        print(f"候補が見つかりません: {args.id}", file=sys.stderr)
        return 1

    if args.action == "show":
        print(f"{c.id}  {c.状態}  {c.スコア}点（{'、'.join(c.根拠)}）")
        print(f"{c.団体コード} {c.都道府県}{c.自治体}  [{c.アダプタ}] {c.掲載先}")
        print(f"タイトル: {c.タイトル}\nページ: {c.ページURL}\n更新日: {c.更新日 or '不明'}  ライセンス: {c.ライセンス or '不明'}")
        best = c.best_file()
        for i, f in enumerate(c.ファイル):
            star = "*" if f is best else " "
            print(f" {star}[{i}] {f.format or '?':>8}  {f.name}  {f.url}")
        if c.メモ:
            print(f"メモ: {c.メモ}")
        return 0

    if args.action == "reject":
        rv.reject(store, c, args.reason or "")
        print(f"却下しました: {c.id} {c.自治体} {c.タイトル}")
        return 0

    # approve
    file = c.ファイル[args.file] if args.file is not None else c.best_file()
    if file is None:
        print("読み込める形式（CSV/XLSX/XLS）のファイルがありません。--file で番号を指定してください", file=sys.stderr)
        return 1
    if args.format:
        file.format = args.format
    if not args.no_check:
        cfg = config.load_config()
        print(f"試し取得: {file.url}")
        try:
            with Fetcher(cfg.http) as fetcher:
                t = rv.trial(fetcher, file)
        except Exception as e:
            print(f"取得・正規化できませんでした: {type(e).__name__}: {e}", file=sys.stderr)
            print("列名が合わない場合は mappings/ を用意してから --no-check で登録できます", file=sys.stderr)
            return 1
        print(f"  {t.count}人  例: {'、'.join(t.names)}")
        print(f"  使用した列: {', '.join(t.used)}")
        print(f"  除外した列: {', '.join(t.dropped) or 'なし'}")
        if t.count == 0:
            print("0人のため登録しません", file=sys.stderr)
            return 1
    try:
        source = rv.approve(store, config.REGISTRY_CSV, c, file, replace=args.replace)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    print(f"台帳に登録しました: {source.団体コード} {source.自治体}（リンクパターン: {source.リンクパターン or 'なし'}）")
    print(f"次: giin run --only {source.団体コード}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="giin", description="自治体の議員名簿を収集し共通形式CSVにする")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("sync-lg-list", help="デジタル庁の自治体一覧から団体マスタを更新").set_defaults(
        func=cmd_sync_lg_list
    )

    disc = sub.add_parser("discover", help="議員名簿の候補を探す（結果は data/candidates/）")
    disc.add_argument("adapters", nargs="*", default=["ckan", "dataeye", "shirasagi"],
                      choices=[*runner.ALL_ADAPTERS, "all"],
                      help="既定は共同カタログのみ。自前サイト巡回は html（時間がかかる）")
    disc.add_argument("--pref", help="都道府県で絞る（例: 北海道）")
    disc.add_argument("--only", nargs="+", metavar="団体コード")
    disc.add_argument("--limit", type=int, help="自前サイト巡回の自治体数の上限")
    disc.add_argument("--include-done", action="store_true",
                      help="台帳登録済み・候補ありの自治体も自前サイト巡回する")
    disc.set_defaults(func=cmd_discover)

    rev = sub.add_parser("review", help="候補の確認・承認・却下")
    rsub = rev.add_subparsers(dest="action", required=True)
    rl = rsub.add_parser("list", help="未確認の候補を一覧")
    rl.add_argument("--all", action="store_true", help="承認・却下済みも表示")
    rl.add_argument("--pref")
    rsub.add_parser("show", help="候補の詳細").add_argument("id")
    ra = rsub.add_parser("approve", help="試し取得して台帳に登録")
    ra.add_argument("id")
    ra.add_argument("--file", type=int, help="ファイル番号（show の [n]）。既定は CSV > XLSX > XLS の最初")
    ra.add_argument("--format", choices=["csv", "xlsx", "xls", "linkdata"], help="形式を上書き")
    ra.add_argument("--replace", action="store_true", help="既存の有効なソースを無効にして置き換える")
    ra.add_argument("--no-check", action="store_true", help="試し取得をしない")
    rj = rsub.add_parser("reject", help="却下（再発見しても未確認に戻らない）")
    rj.add_argument("id")
    rj.add_argument("--reason", help="却下理由のメモ")
    rev.set_defaults(func=cmd_review)

    run = sub.add_parser("run", help="台帳の原本を取得して共通形式CSVを作る")
    run.add_argument("--only", nargs="+", metavar="団体コード", help="対象を絞る")
    run.add_argument("--force", action="store_true", help="原本に変更がなくても作り直す")
    run.set_defaults(func=cmd_run)

    rebuild = sub.add_parser("rebuild", help="取得済みの原本キャッシュから作り直す（通信なし）")
    rebuild.add_argument("--only", nargs="+", metavar="団体コード")
    rebuild.set_defaults(func=cmd_rebuild)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
