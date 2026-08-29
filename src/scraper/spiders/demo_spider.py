from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from scrapling.spiders import Request, Response, Spider

from scraper.extraction import extract_rows
from scraper.models import ScraplingConfig


class DemoSpider(Spider):
    name = "demo"
    start_urls: list[str] = ["http://127.0.0.1:8768/listing/page-1.html"]  # noqa: RUF012

    def __init__(self, config: ScraplingConfig | None = None) -> None:
        super().__init__()
        self.config = config
        if config is not None:
            self.start_urls = config.start_urls

    async def parse(
        self, response: Response
    ) -> AsyncGenerator[dict[str, Any] | Request | None, None]:
        if self.config is not None:
            for row in extract_rows(response, self.config, response.url):
                yield row
            return
        yield {
            "title": response.css(".title::text").get(default="").strip(),
            "price": response.css(".price::text").get(default="").strip(),
        }
