# giin-collector

自治体が公開している議員名簿のオープンデータを集め、自治体ごとの共通形式CSVとしてリポジトリに蓄積するツール。

## 使い方

```sh
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'   # uv があれば uv sync でも可

.venv/bin/giin sync-lg-list          # デジタル庁の自治体一覧 → data/master/lg_list.csv
.venv/bin/giin discover              # 共同カタログから名簿の候補を探す → data/candidates/
.venv/bin/giin discover html --pref 兵庫県   # 自治体の自前サイトを巡回（時間がかかる）
.venv/bin/giin review list           # 未確認の候補を一覧
.venv/bin/giin review show <id>      # 候補の詳細（ファイル一覧）
.venv/bin/giin review approve <id>   # 試し取得して台帳に登録
.venv/bin/giin review reject <id> --reason "過去任期"
.venv/bin/giin run                   # 台帳の全ソースを取得して共通形式CSVを作る
.venv/bin/giin run --only 151009     # 団体コードで絞る
.venv/bin/giin run --force           # 原本に変更がなくても作り直す
.venv/bin/giin rebuild               # 通信せず、取得済みの原本キャッシュから作り直す
.venv/bin/pytest
```

`run` は原本が変わったとき（304 Not Modified でもなく SHA256 も違うとき）だけCSVを書き換える。
そのため git の差分がそのまま議員の異動履歴になる。結果は `reports/latest.md` にも出る。

## データの置き場所

| パス | 中身 | コミット |
|---|---|---|
| `data/master/lg_list.csv` | 団体マスタ（デジタル庁一覧を整形） | する |
| `data/candidates/{団体コード}.json` | 名簿の候補と確認結果（未確認/承認/却下） | する |
| `data/registry/sources.csv` | 承認済みの名簿ソース台帳（人が管理） | する |
| `data/members/{都道府県}/{団体コード}_{自治体}.csv` | 共通形式の議員名簿 | する |
| `data/members/_meta/{団体コード}.json` | 出典URL・SHA256・取得日時・使用/除外した列 | する |
| `mappings/{mapping_id}.toml` | 列名の自動対応が効かない自治体の個別定義 | する |
| `.cache/raw/` | 取得した原本 | **しない** |
| `legacy/` | 手作業で集めた旧ファイル | **しない** |

## 共通形式

`団体コード, 自治体名, 議席番号, 氏名, 氏名よみ, 会派, 政党, 役職, 当選回数, 選挙区, 任期開始, 任期満了, 出典URL, 出典データ時点, 取得日`

- UTF-8（BOMなし）、改行 LF。
- 氏名は空白をすべて除く（「松　隈　紀　文」→「松隈紀文」）。よみはひらがなにそろえ、空白は半角1つにする。
- **住所・電話・FAX・生年月日・年齢などは出力しない。** 上の列だけを出力する allowlist 方式なので、原本に新しい個人情報の列が増えても漏れない。
  何を捨てたかは `_meta/*.json` の「除外した列」に見出しだけを記録する。
- 原本ファイル（個人情報を含みうる）はコミットしない。

## ソースの追加手順

### 候補探しから登録する（通常）

1. `giin discover` で候補を探す。
   - 既定では共同カタログだけを検索する。数分で終わる。
   - 自治体の自前サイトも探すときは `giin discover html --pref 〇〇県` を実行する。1自治体あたり最大20ページを巡回する。
2. `giin review list` で候補を点数の高い順に確認する。気になるものは `giin review show <id>` で見る。
3. 現職議員の名簿なら `giin review approve <id>` で承認する。
   - 実際にファイルを試し取得し、人数・使用した列・除外した列を表示する。
   - 問題がなければ `sources.csv` に登録される（`状態=未確認`）。
   - ファイル名に数字が入る場合は、`リンクパターン` も自動で設定される。
4. `giin run --only <団体コード>` で共通形式CSVを作る。内容を確かめたら、`sources.csv` の `状態` を `現職` に直す。
5. 違うもの（過去の任期、選挙データなど）は `giin review reject <id> --reason ...` で却下する。却下した候補は、再び探しても未確認に戻らない。

| アダプタ | 対象 | 方法 |
|---|---|---|
| `ckan` | BODIK（ODCS 参加自治体）、東京都カタログ | CKAN API。組織名の団体コードで自治体を特定 |
| `dataeye` | 埼玉県・宮城県・広島県・岩手県 | キーワード検索 → 点数の高いものだけ詳細ページを開く |
| `shirasagi` | 北海道 harp | キーワード検索。Crawl-delay 60秒を守る |
| `html` | 自治体の自前サイト | オープンデータページから同一ホスト内を巡回 |

対象サイトは `config.toml` の `[[discover.*]]` に追加できる。

自動では見つからないもの（手で登録する）:
- 静岡県カタログ: robots.txt が検索ページを禁止しているため、自動検索の対象外にしている。
- 川西市など、オープンデータの一覧が robots.txt で禁止された CGI（`/cgi-opd/` など）にある自治体: 自前サイト巡回でも辿れない。
- 北海道 harp で、リソースが自治体HPのページ（HTML）へのリンクになっているもの（例: 釧路町）: 機械可読ファイルがないため候補にしない。

`review list` は、台帳に登録済みのURLと同じ候補を表示しない（`--all` で表示する）。

### 手で登録する

1. `data/registry/sources.csv` に1行追加する。
   - `ページURL` + `リンクパターン`（正規表現）を書くと、実行のたびにページから最新ファイルを探す。
   - 見つからないときは `ファイルURL` を使う。
   - `形式` は `csv` / `xlsx` / `xls` / `linkdata`。
   - `有効` を `0` にすると対象外になる。
2. `giin run --only <団体コード>` を実行し、`_meta/<団体コード>.json` の「使用した列」「原本に無い項目」を確認する。
3. 列が対応付かなかった場合は、`mappings/<id>.toml` を作って `mapping_id` に書く。

```toml
[columns]
氏名 = ["議員名"]
役職 = ["正副議長", "三役"]
```

## 取得のマナー

- 同じホストへのリクエストは1秒以上の間隔をあける。
- robots.txt を守る。`*` や `$` のワイルドカードと `Crawl-delay` にも対応している。
  たとえば三島市（LinkData）は `/download/` が禁止されているため、`有効=0` にしている。
- 条件付きGET（ETag / Last-Modified）を使う。
- 設定は `config.toml` にある。

## 今後の予定

- GitHub Actions での週1回の実行と、変更があった場合のPR作成。
- 公約ウォッチへの連携: `exporters/base.py` の `Exporter` を実装して `propose_local_members` に取込案を渡す。
