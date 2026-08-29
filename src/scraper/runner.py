from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import AsyncIterable
from typing import Any
from urllib.parse import urlsplit

from scraper.export import dedupe_rows, normalize_row, write_csv
from scraper.extraction import extract_next_urls
from scraper.fetching import FetchContext, effective_user_agent
from scraper.models import CrawlSummary, ScraplingConfig
from scraper.robots import RobotsPolicy
from scraper.spiders.demo_spider import DemoSpider

LOGGER = logging.getLogger(__name__)


def run_job(config: ScraplingConfig) -> CrawlSummary:
    policy = RobotsPolicy()
    spider = DemoSpider(config)
    user_agent = effective_user_agent(config)
    rows: list[dict[str, str]] = []
    fetched = 0
    visited: set[str] = set()
    queue: deque[tuple[str, int]] = deque((url, 0) for url in config.start_urls)
    allowed_origins = {_origin(url) for url in config.start_urls}

    with FetchContext(config) as fetcher:
        while queue and fetched < config.limits.max_pages and len(rows) < config.limits.max_items:
            url, depth = queue.popleft()
            if url in visited or depth > config.limits.max_depth or _origin(url) not in allowed_origins:
                continue
            if config.request.respect_robots_txt:
                policy.ensure_allowed(url, user_agent)
            if fetched:
                time.sleep(config.throttle.delay_seconds)
            page = fetcher.fetch(url)
            fetched += 1
            visited.add(url)
            LOGGER.info("fetched %s", url)

            for raw in _parse_page(spider, page):
                rows.append(normalize_row(raw))
                if len(rows) >= config.limits.max_items:
                    break

            if fetched >= config.limits.max_pages or len(rows) >= config.limits.max_items:
                break

            for next_url in extract_next_urls(page, config, url):
                if next_url not in visited and _origin(next_url) in allowed_origins:
                    queue.append((next_url, depth + 1))

    unique_rows = dedupe_rows(rows, config.output.dedupe_keys)
    _ensure_output_path(config)
    write_csv(
        unique_rows,
        config.output.path,
        config.output.encoding,
        config.output.field_order,
        config.output.include_header,
    )
    return CrawlSummary(
        pages_fetched=fetched,
        rows_extracted=len(rows),
        rows_written=len(unique_rows),
        output_path=config.output.path,
    )


def _origin(url: str) -> str:
    split = urlsplit(url)
    return f"{split.scheme}://{split.netloc}"


def _parse_page(spider: DemoSpider, page: object) -> list[dict[str, str | None]]:
    return asyncio.run(_collect_async(spider.parse(page)))  # type: ignore[arg-type]


async def _collect_async(rows: AsyncIterable[dict[str, Any] | object]) -> list[dict[str, str | None]]:
    collected: list[dict[str, str | None]] = []
    async for row in rows:
        if isinstance(row, dict):
            collected.append({str(key): _string_or_none(value) for key, value in row.items()})
    return collected


def _string_or_none(value: object) -> str | None:
    if value is None:
        return None
    return str(value)


def _ensure_output_path(config: ScraplingConfig) -> None:
    try:
        config.output.path.resolve().relative_to(config.output.safe_root.resolve())
    except ValueError as exc:
        raise ValueError(f"output.path must stay under {config.output.safe_root}") from exc
    if config.output.path.exists() and config.output.path.is_dir():
        raise ValueError("output.path points to a directory")
