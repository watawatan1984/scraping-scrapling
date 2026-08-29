from __future__ import annotations

import asyncio
import time
from types import TracebackType
from typing import Any, Self, TypeAlias, cast

from scrapling.fetchers import DynamicFetcher, DynamicSession, Fetcher, FetcherSession
from scrapling.parser import Selector

from scraper.models import ScraplingConfig

FetcherType: TypeAlias = type[Fetcher] | type[DynamicFetcher]


def choose_fetcher(config: ScraplingConfig) -> FetcherType:
    if config.fetcher.mode == "dynamic":
        return DynamicFetcher
    return Fetcher


def effective_user_agent(config: ScraplingConfig) -> str:
    for key, value in (config.request.headers or {}).items():
        if key.lower() == "user-agent":
            return value
    return "*"


def fetch_page(config: ScraplingConfig, url: str) -> Selector:
    with FetchContext(config) as fetcher:
        return fetcher.fetch(url)


class FetchContext:
    def __init__(self, config: ScraplingConfig) -> None:
        self.config = config
        self._loop: asyncio.AbstractEventLoop | None = None
        self._static_manager: Any = None
        self._static_session: Any = None
        self._dynamic_manager: Any = None
        self._dynamic_session: Any = None

    def __enter__(self) -> Self:
        if self.config.fetcher.mode == "http" and self.config.session.reuse:
            self._loop = asyncio.new_event_loop()
            self._static_manager = FetcherSession(**_static_kwargs(self.config))
            self._static_session = self._loop.run_until_complete(
                self._static_manager.__aenter__()
            )
        elif self.config.fetcher.mode == "dynamic" and self.config.session.reuse:
            self._dynamic_manager = DynamicSession(**_dynamic_kwargs(self.config))
            self._dynamic_session = self._dynamic_manager.__enter__()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._static_manager is not None and self._loop is not None:
            self._loop.run_until_complete(
                self._static_manager.__aexit__(exc_type, exc, traceback)
            )
            self._loop.close()
        if self._dynamic_manager is not None:
            self._dynamic_manager.__exit__(exc_type, exc, traceback)

    def fetch(self, url: str) -> Selector:
        last_error: Exception | None = None
        attempts = self.config.retry.max_retries + 1
        for attempt in range(attempts):
            if attempt:
                time.sleep(self.config.retry.backoff_seconds * attempt)
            try:
                if self.config.fetcher.mode == "dynamic":
                    return self._fetch_dynamic(url)
                return self._fetch_static(url)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
        if last_error is None:
            raise RuntimeError(f"failed to fetch {url}")
        raise RuntimeError(f"failed to fetch {url}: {last_error}") from last_error

    def _fetch_static(self, url: str) -> Selector:
        if self._static_session is None:
            return cast(Selector, Fetcher.get(url, **_static_kwargs(self.config)))
        if self._loop is None:
            raise RuntimeError("static session loop is not initialized")
        return cast(Selector, self._loop.run_until_complete(self._static_session.get(url)))

    def _fetch_dynamic(self, url: str) -> Selector:
        if self._dynamic_session is None:
            return cast(Selector, DynamicFetcher.fetch(url, **_dynamic_kwargs(self.config)))
        return cast(Selector, self._dynamic_session.fetch(url))


def _static_kwargs(config: ScraplingConfig) -> dict[str, Any]:
    return {
        "timeout": config.request.timeout_seconds,
        "headers": config.request.headers or {},
        "retries": 0,
        "retry_delay": 0,
        "selector_config": {"adaptive": config.adaptive.enabled},
    }


def _dynamic_kwargs(config: ScraplingConfig) -> dict[str, Any]:
    headers = dict(config.request.headers or {})
    kwargs: dict[str, Any] = {
        "headless": config.fetcher.headless,
        "timeout": int(config.request.timeout_seconds * 1000),
        "selector_config": {"adaptive": config.adaptive.enabled},
        "retries": 1,
        "retry_delay": 0,
    }
    user_agent = _pop_header(headers, "user-agent")
    if user_agent:
        kwargs["useragent"] = user_agent
    if headers:
        kwargs["extra_headers"] = headers
    if config.session.load_persisted:
        if config.session.path is None:
            raise ValueError("session.path is required when load_persisted is true")
        kwargs["user_data_dir"] = str(config.session.path)
    return kwargs


def _pop_header(headers: dict[str, str], wanted: str) -> str | None:
    for key in list(headers):
        if key.lower() == wanted:
            return headers.pop(key)
    return None
