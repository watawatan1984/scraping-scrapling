from pathlib import Path

from scrapling.fetchers import DynamicFetcher, Fetcher
from scrapling.parser import Selector

from scraper.config import load_config
from scraper.fetching import choose_fetcher, fetch_page


def test_choose_fetcher_uses_http_by_default() -> None:
    config = load_config(Path("config/example.yaml"))
    assert choose_fetcher(config) is Fetcher


def test_choose_fetcher_prefers_dynamic_when_enabled() -> None:
    config = load_config(Path("config/example.yaml"))
    config.fetcher.mode = "dynamic"
    assert choose_fetcher(config) is DynamicFetcher


def test_fetch_page_retries_with_backoff(monkeypatch) -> None:
    config = load_config(Path("config/example.yaml"))
    config.session.reuse = False
    config.retry.max_retries = 1
    config.retry.backoff_seconds = 0.25
    attempts = 0
    sleeps: list[float] = []

    def fake_get(url: str, **kwargs) -> Selector:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise OSError("temporary")
        return Selector("<html><body>ok</body></html>", url=url)

    monkeypatch.setattr("scraper.fetching.Fetcher.get", fake_get)
    monkeypatch.setattr("scraper.fetching.time.sleep", sleeps.append)

    page = fetch_page(config, "http://127.0.0.1:8768/listing/page-1.html")

    assert page.css("body::text").get(default="") == "ok"
    assert attempts == 2
    assert sleeps == [0.25]
