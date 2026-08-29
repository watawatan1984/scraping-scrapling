from __future__ import annotations

import asyncio
import time
from typing import Any, TypeAlias, cast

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
    last_error: Exception | None = None
    attempts = config.retry.max_retries + 1
    for attempt in range(attempts):
        if attempt:
            time.sleep(config.retry.backoff_seconds * attempt)
        try:
            if config.fetcher.mode == "dynamic":
                response = _fetch_dynamic(config, url)
            else:
                response = _fetch_static(config, url)
            return response
        except Exception as exc:  # noqa: BLE001
            last_error = exc
    if last_error is None:
        raise RuntimeError(f"failed to fetch {url}")
    raise RuntimeError(f"failed to fetch {url}: {last_error}") from last_error


def _fetch_static(config: ScraplingConfig, url: str) -> Selector:
    kwargs = _static_kwargs(config)
    if not config.session.reuse:
        return Fetcher.get(url, **kwargs)
    return asyncio.run(_fetch_static_with_session(url, kwargs))


async def _fetch_static_with_session(url: str, kwargs: dict[str, Any]) -> Selector:
    async with FetcherSession(**kwargs) as session:
        return await session.get(url)


def _fetch_dynamic(config: ScraplingConfig, url: str) -> Selector:
    kwargs = _dynamic_kwargs(config)
    if config.session.reuse and config.session.load_persisted:
        with DynamicSession(**kwargs) as session:
            return cast(Selector, session.fetch(url))
    return DynamicFetcher.fetch(url, **kwargs)


def _static_kwargs(config: ScraplingConfig) -> dict[str, Any]:
    return {
        "timeout": config.request.timeout_seconds,
        "headers": config.request.headers or {},
        "retries": 0,
        "selector_config": {"adaptive": config.adaptive.enabled},
    }


def _dynamic_kwargs(config: ScraplingConfig) -> dict[str, Any]:
    headers = dict(config.request.headers or {})
    kwargs: dict[str, Any] = {
        "headless": config.fetcher.headless,
        "timeout": int(config.request.timeout_seconds * 1000),
        "selector_config": {"adaptive": config.adaptive.enabled},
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
