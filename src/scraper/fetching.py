from __future__ import annotations

import time
from typing import TypeAlias

from scrapling.fetchers import DynamicFetcher, Fetcher
from scrapling.parser import Selector

from scraper.models import ScraplingConfig

FetcherType: TypeAlias = type[Fetcher] | type[DynamicFetcher]


def choose_fetcher(config: ScraplingConfig) -> FetcherType:
    if config.fetcher.mode == "dynamic":
        return DynamicFetcher
    return Fetcher


def fetch_page(config: ScraplingConfig, url: str) -> Selector:
    last_error: Exception | None = None
    attempts = config.retry.max_retries + 1
    for attempt in range(attempts):
        if attempt:
            time.sleep(config.retry.backoff_seconds * attempt)
        try:
            if config.fetcher.mode == "dynamic":
                response = DynamicFetcher.fetch(
                    url,
                    headless=config.fetcher.headless,
                    timeout=int(config.request.timeout_seconds * 1000),
                )
            else:
                response = Fetcher.get(
                    url,
                    timeout=config.request.timeout_seconds,
                    headers=config.request.headers or None,
                )
            return response
        except Exception as exc:  # noqa: BLE001
            last_error = exc
    if last_error is None:
        raise RuntimeError(f"failed to fetch {url}")
    raise RuntimeError(f"failed to fetch {url}: {last_error}") from last_error
