from __future__ import annotations

import logging
import time
from collections import deque
from urllib.parse import urlsplit

from scraper.export import dedupe_rows, normalize_row, write_csv
from scraper.extraction import extract_next_urls, extract_rows
from scraper.fetching import fetch_page
from scraper.models import CrawlSummary, ScraplingConfig
from scraper.robots import RobotsPolicy

LOGGER = logging.getLogger(__name__)


def run_job(config: ScraplingConfig) -> CrawlSummary:
    policy = RobotsPolicy()
    rows: list[dict[str, str]] = []
    fetched = 0
    visited: set[str] = set()
    queue: deque[tuple[str, int]] = deque((url, 0) for url in config.start_urls)
    allowed_origins = {_origin(url) for url in config.start_urls}

    while queue and fetched < config.limits.max_pages and len(rows) < config.limits.max_items:
        url, depth = queue.popleft()
        if url in visited or depth > config.limits.max_depth or _origin(url) not in allowed_origins:
            continue
        if config.request.respect_robots_txt:
            policy.ensure_allowed(url, "*")
        if fetched:
            time.sleep(config.throttle.delay_seconds)
        page = fetch_page(config, url)
        fetched += 1
        visited.add(url)
        LOGGER.info("fetched %s", url)

        for raw in extract_rows(page, config, url):
            rows.append(normalize_row(raw))
            if len(rows) >= config.limits.max_items:
                break

        if fetched >= config.limits.max_pages or len(rows) >= config.limits.max_items:
            break

        for next_url in extract_next_urls(page, config, url):
            if next_url not in visited and _origin(next_url) in allowed_origins:
                if config.request.respect_robots_txt:
                    policy.ensure_allowed(next_url, "*")
                queue.append((next_url, depth + 1))

    unique_rows = dedupe_rows(rows, config.output.dedupe_keys)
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
