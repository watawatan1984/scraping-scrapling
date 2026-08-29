# scraping-scrapling

## This is a Boilerplate

This is a Python 3.11+ scraping boilerplate for Scrapling. It includes a `src/scraper` CLI, YAML configuration, Fetcher/DynamicFetcher selection, Selector extraction, Spider crawling, CSV output, and safety boundaries. It verifies a real crawl against the bundled local demo site instead of depending on third-party websites.

## Run It in 30 Minutes

From a fresh-clone equivalent directory on Windows PowerShell:

```powershell
Set-Location 'C:\Users\wata\Documents\New project\scraping-scrapling'
python -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\scrapling.exe install
.\.venv\Scripts\python -m scraper --config config/example.yaml --dry-run
```

Start the local demo site in a second terminal, then run the real crawl:

```powershell
Set-Location 'C:\Users\wata\Documents\New project\scraping-scrapling'
.\.venv\Scripts\python -m http.server 8768 -d tests/fixtures/demo_site
```

```powershell
.\.venv\Scripts\python -m scraper --config config/example.yaml
Get-Content -LiteralPath output/items.csv -Encoding UTF8
```

The CSV should match the column order in `examples/expected/results.csv`. The default encoding is Excel-friendly `utf-8-sig`.

## What to Edit in YAML

Edit `config/example.yaml` through these keys:

- `start_urls`: starting URLs inside one origin.
- `request.timeout_seconds`: per-request timeout.
- `request.delay_seconds`: delay between pages.
- `request.max_retries` / `request.backoff_seconds`: retry count and backoff.
- `request.headers`: ordinary headers. `Authorization`, cookies, API keys, and tokens must use exact `env:VARIABLE_NAME` references.
- `request.respect_robots_txt`: defaults to `true`. Disable it only for sites you control.
- `limits.max_pages` / `limits.max_items` / `limits.max_depth`: bounded crawl stop conditions.
- `fetcher.mode`: `http` or `dynamic`.
- `adaptive.enabled` / `adaptive.auto_save`: Selector adaptive recovery.
- `session.reuse`: in-run cookie/session reuse.
- `session.load_persisted` / `session.path`: opt-in persisted browser profile. Use `session.path: env:SCRAPER_SESSION_PATH`; only paths under this repo's `sessions/` directory are accepted.
- `extract.row_selector` / `extract.fields`: row and field selectors. Configure `css`, `xpath`, `multiple`, `join_with`, `default`, and `required`.
- `output.path` / `output.encoding` / `output.field_order` / `output.dedupe_keys`: output containment, encoding, column order, and dedupe keys.
- `logging.level`: `INFO` and other supported Python log levels. Logs go to stderr.

## Fetcher and DynamicFetcher

The default `fetcher.mode: http` uses Scrapling `Fetcher`. It fits static HTML and the local demo site.

`fetcher.mode: dynamic` uses Scrapling `DynamicFetcher` for pages that need JavaScript rendering. Treat it as Scrapling's Chromium / Google Chrome path; do not present it as Safari or Firefox automation. Run `scrapling install` once to install browser dependencies. DynamicFetcher continues browser subrequests only when they are same-origin and robots-allowed; cross-origin or robots-denied subrequests are aborted.

## Selector and Adaptive Recovery

Extraction uses Scrapling `Selector` with CSS or XPath. With `adaptive.enabled: true`, Scrapling adaptive recovery can try to recover from small DOM changes using previously saved hints. `adaptive.auto_save: true` is the local-demo default and stores data at `.scrapling/adaptive.sqlite3` inside the repo. `adaptive.auto_save: false` creates no persistent storage. If the page meaning changes, update `extract.fields` in YAML.

## Spider Crawling and Stop Conditions

`DemoSpider` starts from `start_urls` and follows `extract.next_page_css`. The runner only follows same-origin URLs and stops at `limits.max_pages`, `limits.max_items`, and `limits.max_depth`. Cross-origin URLs, already visited URLs, and over-depth URLs are skipped.

## robots.txt, Sessions, Throttle, and Retry

`request.respect_robots_txt` is on by default. Turning it off does not override terms of service, robots directives, or access controls.

`session.reuse: true` reuses cookies/session state only within the current run. Persisted profile loading is opt-in with `session.load_persisted: true` and `session.path: env:SCRAPER_SESSION_PATH`. Secrets, cookies, profiles, sessions, and crawl output are ignored by Git.

Scrapling stealth defaults are explicitly disabled where this boilerplate uses them: HTTP Fetcher/FetcherSession sends `stealthy_headers: false`, and DynamicFetcher/DynamicSession sends `google_search: false`, so Scrapling's default Google Referer is not added.

`request.delay_seconds`, `request.max_retries`, and `request.backoff_seconds` are required operating controls. This boilerplate is not designed for bulk scraping, very short sleeps, or unbounded retries.

## Debugging with Logs, Screenshots, and CSV

Logs use `%(asctime)s %(levelname)s %(name)s %(message)s` and go to stderr. Use `logging.level: DEBUG` only for local debugging. CSV output is contained under `output/`; the default is `output/items.csv`. Adaptive storage, sessions/profiles, and CSV output are all ignored by Git.

For DynamicFetcher rendering issues, use Scrapling/browser screenshot support or manual browser inspection. Do not commit screenshots, storage state, profiles, or captured data. Compare CSV columns and BOM behavior with `examples/expected/results.csv`.

## Sleep and Waiting

`delay_seconds` is the page-to-page sleep. `backoff_seconds` controls retry waiting after failures. Dynamic pages may also require render waits, but check selectors, network state, robots decisions, and crawl limits before increasing waits.

## Safety Non-Goals

This repository does not implement StealthyFetcher, proxy rotation, CAPTCHA bypass, access-control bypass, login bypass, paywall bypass, or rate-limit evasion. Env secrets are only resolved for configuration and must not be printed to stdout, logs, or CSV. Use it only in compliance with terms of service, robots.txt, and the site owner's intent.

## Troubleshooting

- `scrapling install` was not run: DynamicFetcher cannot launch a browser. Run `.\.venv\Scripts\scrapling.exe install`.
- `configuration error`: check YAML types, env references, output containment, and log level.
- `robots.txt disallows`: respect the target site's robots policy unless you control the site.
- Empty CSV: confirm `extract.row_selector`, `extract.fields`, and the local server at `http://127.0.0.1:8768`.
- Garbled text: the default is `utf-8-sig`. Use `output.encoding: utf-8` only when a downstream tool expects plain UTF-8.
- Cannot write output: `output.path` must stay under this repo's `output/` directory and cannot point to an existing directory.

## Related scraping-xxx Repositories

- [Selenium version](https://github.com/watawatan1984/scraping-selenium)
- [Playwright version](https://github.com/watawatan1984/scraping-playwright)
- [Scrapy version](https://github.com/watawatan1984/scraping-scrapy)
- [Scrapling version](https://github.com/watawatan1984/scraping-scrapling)
