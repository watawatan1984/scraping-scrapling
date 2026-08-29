# scraping-scrapling

## これはボイラープレートです

これは Scrapling を使う Python 3.11+ 向けの scraping boilerplate です。`src/scraper` の CLI、YAML設定、Fetcher/DynamicFetcher、Selector、Spider、CSV出力、安全境界をひとまとまりで試せます。第三者サイトを前提にしたE2Eではなく、同梱のローカルデモサイトを使って実クロールを確認します。

## 30分で動かす

fresh clone 相当のディレクトリで、Windows PowerShell から次を実行します。

```powershell
Set-Location 'C:\Users\wata\Documents\New project\scraping-scrapling'
python -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\scrapling.exe install
.\.venv\Scripts\python -m scraper --config config/example.yaml --dry-run
```

別ターミナルでローカルサイトを起動し、実クロールします。

```powershell
Set-Location 'C:\Users\wata\Documents\New project\scraping-scrapling'
.\.venv\Scripts\python -m http.server 8768 -d tests/fixtures/demo_site
```

```powershell
.\.venv\Scripts\python -m scraper --config config/example.yaml
Get-Content -LiteralPath output/items.csv -Encoding UTF8
```

期待されるCSVは `examples/expected/results.csv` と同じ列順です。BOM付き `utf-8-sig` なのでExcelでも開きやすい形式です。

## YAMLの編集箇所

`config/example.yaml` の主な編集箇所は次です。

- `start_urls`: 同一origin内で開始するURL。
- `request.timeout_seconds`: 1リクエストの待ち時間上限。
- `request.delay_seconds`: ページ間の待機秒数。
- `request.max_retries` / `request.backoff_seconds`: 失敗時の再試行回数とbackoff。
- `request.headers`: 通常ヘッダー。`Authorization`、cookie、API key、token類は `env:VARIABLE_NAME` だけを許可します。
- `request.respect_robots_txt`: 既定は `true`。自分が管理するローカル/検証環境以外で無効化しないでください。
- `limits.max_pages` / `limits.max_items` / `limits.max_depth`: 取りすぎを防ぐ停止条件。
- `fetcher.mode`: `http` または `dynamic`。
- `adaptive.enabled` / `adaptive.auto_save`: Selector の adaptive recovery。
- `session.reuse`: 実行中のCookie/session再利用。
- `session.load_persisted` / `session.path`: 保存済みブラウザプロファイルの opt-in。`session.path` は `env:SCRAPER_SESSION_PATH` のように指定し、repo内の `sessions/` 配下だけを許可します。
- `extract.row_selector` / `extract.fields`: 行と列のSelector。`css`、`xpath`、`multiple`、`join_with`、`default`、`required` を編集します。
- `output.path` / `output.encoding` / `output.field_order` / `output.dedupe_keys`: 出力先、文字コード、列順、重複除外キー。
- `logging.level`: `INFO` など。ログはstderrへ出ます。

## FetcherとDynamicFetcher

既定の `fetcher.mode: http` は Scrapling の `Fetcher` を使います。静的HTMLやローカルデモのようなページに向いています。

`fetcher.mode: dynamic` は Scrapling の `DynamicFetcher` を使い、JavaScript実行が必要なページ向けです。Scrapling の Chromium / Google Chrome 経路として扱い、Safari や Firefox automation 対応は主張しません。ブラウザ依存を入れるため、初回に `scrapling install` を実行してください。DynamicFetcherではtop-level pageだけでなくブラウザsubrequestもsame-originかつrobots許可済みのURLだけ継続し、外部originやrobotsで拒否されたsubrequestはabortします。

## Selectorとadaptive recovery

抽出は `Selector` の CSS/XPath を使います。`adaptive.enabled: true` では、Scrapling の adaptive recovery により、軽いDOM変更に対して過去の取得手掛かりを使った復元を試します。`adaptive.auto_save: true` はローカル検証用の既定で、保存先はrepo内の `.scrapling/adaptive.sqlite3` です。`adaptive.auto_save: false` では永続storageを作りません。セレクタが意味的に変わった場合は、YAMLの `extract.fields` を更新してください。

## Spiderクロールと停止条件

`DemoSpider` は `start_urls` から始め、`extract.next_page_css` のリンクを追います。runner は same-origin だけを許可し、`limits.max_pages`、`limits.max_items`、`limits.max_depth` で停止します。別origin、既訪問URL、深さ超過のURLは捨てます。

## robots.txt・セッション・スロットル・Retry

`request.respect_robots_txt` は既定で有効です。無効化しても利用規約、robots、アクセス制御を無視してよい意味にはなりません。

`session.reuse: true` では1回の実行中だけCookie/sessionを再利用します。保存済みprofileを読む場合は `session.load_persisted: true` と `session.path: env:SCRAPER_SESSION_PATH` を明示します。秘密情報、Cookie、profile、取得データは `.gitignore` の対象です。

Scraplingのstealth由来の既定挙動は安全側に寄せています。HTTP Fetcher/FetcherSessionは `stealthy_headers: false`、DynamicFetcher/DynamicSessionは `google_search: false` を明示し、Scrapling既定のGoogle Refererを付けません。

`request.delay_seconds`、`request.max_retries`、`request.backoff_seconds` は相手先と自分の実行環境を守るための必須設定です。大量取得、短いsleep、無制限retryはこのboilerplateの想定外です。

## ログ・Screenshot・CSVでのデバッグ

ログは `%(asctime)s %(levelname)s %(name)s %(message)s` 形式でstderrに出ます。`logging.level: DEBUG` はローカル検証でだけ使ってください。CSVは `output.path` 配下に閉じ込められ、既定は `output/items.csv` です。adaptive storage、session/profile、CSV outputはいずれもGit ignore対象です。

DynamicFetcherの表示崩れを調べる場合は、Scrapling/ブラウザ側の screenshot 機能や手動ブラウザ確認を使います。ただし screenshot、storage state、profile はコミットしません。CSVの列順やBOMは `examples/expected/results.csv` と突き合わせます。

## スリープと待機

`delay_seconds` はページ間のsleep、`backoff_seconds` は失敗時retryの待機です。動的ページでは描画完了まで待つ必要がありますが、待機を増やす前にSelector、ネットワーク状態、robots判定、ページ数上限を確認してください。

## 安全上の非目標

このrepoは StealthyFetcher、proxy rotation、CAPTCHA 回避、access-control bypass、ログイン突破、課金壁回避、rate-limit回避を実装しません。env secret は設定解決にだけ使い、標準出力、ログ、CSVへ出しません。利用規約、robots.txt、サイト所有者の意図を守る範囲で使ってください。

## トラブルシューティング

- `scrapling install` が未実行: DynamicFetcherがブラウザを起動できません。`.venv\Scripts\scrapling.exe install` を実行します。
- `configuration error`: YAMLの型、env参照、出力先、ログレベルを確認します。
- `robots.txt disallows`: 対象URLのrobots設定です。自分の管理サイトでない限り無効化しません。
- CSVが空: `extract.row_selector` と `extract.fields` が対象HTMLに合っているか、ローカルサーバが `http://127.0.0.1:8768` で動いているか確認します。
- 文字化け: 既定は `utf-8-sig` です。通常のUTF-8が必要な処理だけ `output.encoding: utf-8` に変えます。
- 出力できない: `output.path` はrepoの `output/` 配下だけです。既存ディレクトリをファイルとして指定しないでください。

## 関連するscraping-xxxリポジトリ

- [Selenium版](https://github.com/watawatan1984/scraping-selenium)
- [Playwright版](https://github.com/watawatan1984/scraping-playwright)
- [Scrapy版](https://github.com/watawatan1984/scraping-scrapy)
- [Scrapling版](https://github.com/watawatan1984/scraping-scrapling)
