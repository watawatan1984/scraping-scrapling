from __future__ import annotations

import asyncio
import time
from types import TracebackType
from typing import Any, Self, TypeAlias, cast
from urllib.parse import urlsplit, urlunsplit

from scrapling.fetchers import DynamicFetcher, DynamicSession, Fetcher, FetcherSession
from scrapling.parser import Selector

from scraper.models import ScraplingConfig
from scraper.robots import RobotsPolicy

FetcherType: TypeAlias = type[Fetcher] | type[DynamicFetcher]
_INTERNAL_BROWSER_SCHEMES = {"about", "blob", "chrome", "chrome-extension", "data", "devtools", "javascript"}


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
        self._robots_policy = RobotsPolicy()
        self._user_agent = effective_user_agent(config)
        self._allowed_origins = {
            origin
            for origin in (_network_origin(url) for url in config.start_urls)
            if origin is not None
        }

    def __enter__(self) -> Self:
        if self.config.fetcher.mode == "http" and self.config.session.reuse:
            self._loop = asyncio.new_event_loop()
            self._static_manager = FetcherSession(**_static_kwargs(self.config))
            self._static_session = self._loop.run_until_complete(
                self._static_manager.__aenter__()
            )
        elif self.config.fetcher.mode == "dynamic" and self.config.session.reuse:
            self._dynamic_manager = DynamicSession(**self._dynamic_kwargs())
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
            return cast(Selector, Fetcher.get(url, **_static_kwargs(self.config, url)))
        if self._loop is None:
            raise RuntimeError("static session loop is not initialized")
        return cast(
            Selector,
            self._loop.run_until_complete(
                self._static_session.get(url, selector_config=_selector_config(self.config, url))
            ),
        )

    def _fetch_dynamic(self, url: str) -> Selector:
        if self._dynamic_session is None:
            return cast(Selector, DynamicFetcher.fetch(url, **self._dynamic_kwargs()))
        return cast(Selector, self._dynamic_session.fetch(url, selector_config=_selector_config(self.config, url)))

    def _dynamic_kwargs(self) -> dict[str, Any]:
        kwargs = _dynamic_kwargs(self.config)
        kwargs["page_setup"] = self._dynamic_page_setup
        return kwargs

    def _dynamic_page_setup(self, page: Any) -> None:
        page.route("**/*", self._route_dynamic_request)

    def _route_dynamic_request(self, route: Any, request: Any) -> None:
        if self._dynamic_subrequest_allowed(str(request.url)):
            route.continue_()
            return
        route.abort()

    def _dynamic_subrequest_allowed(self, url: str) -> bool:
        split = urlsplit(url)
        if split.scheme in _INTERNAL_BROWSER_SCHEMES:
            return True
        origin = _network_origin(url)
        if origin is None:
            return False
        if origin not in self._allowed_origins:
            return False
        if split.path == "/robots.txt":
            return True
        if not self.config.request.respect_robots_txt:
            return True
        return self._robots_policy.allowed(url, self._user_agent)


def _static_kwargs(config: ScraplingConfig, url: str | None = None) -> dict[str, Any]:
    return {
        "timeout": config.request.timeout_seconds,
        "headers": config.request.headers or {},
        "stealthy_headers": False,
        "retries": 0,
        "retry_delay": 0,
        "selector_config": _selector_config(config, url),
    }


def _dynamic_kwargs(config: ScraplingConfig) -> dict[str, Any]:
    headers = dict(config.request.headers or {})
    kwargs: dict[str, Any] = {
        "headless": config.fetcher.headless,
        "timeout": int(config.request.timeout_seconds * 1000),
        "selector_config": _selector_config(config),
        "retries": 1,
        "retry_delay": 0,
        "google_search": False,
        "network_idle": False,
        "wait": 0,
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


def _selector_config(config: ScraplingConfig, url: str | None = None) -> dict[str, Any]:
    if not config.adaptive.enabled or not config.adaptive.auto_save:
        return {"adaptive": False}
    if config.adaptive.storage_path is None:
        raise ValueError("adaptive.storage_path is required when adaptive auto_save is true")
    config.adaptive.storage_path.parent.mkdir(parents=True, exist_ok=True)
    return {
        "adaptive": True,
        "storage_args": {"storage_file": str(config.adaptive.storage_path), "url": url or ""},
    }


def _network_origin(url: str) -> str | None:
    split = urlsplit(url)
    if split.scheme not in {"http", "https"} or not split.netloc:
        return None
    return urlunsplit((split.scheme, split.netloc, "", "", ""))


def _pop_header(headers: dict[str, str], wanted: str) -> str | None:
    for key in list(headers):
        if key.lower() == wanted:
            return headers.pop(key)
    return None
