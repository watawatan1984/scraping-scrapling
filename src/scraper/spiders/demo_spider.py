from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from scrapling.spiders import Request, Response, Spider


class DemoSpider(Spider):
    name = "demo"
    start_urls: list[str] = ["http://127.0.0.1:8768/listing/page-1.html"]  # noqa: RUF012

    async def parse(
        self, response: Response
    ) -> AsyncGenerator[dict[str, Any] | Request | None, None]:
        yield {
            "title": response.css(".title::text").get(default="").strip(),
            "price": response.css(".price::text").get(default="").strip(),
        }
