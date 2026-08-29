from __future__ import annotations

from typing import Any
from urllib.parse import urljoin

from scrapling.parser import Selector

from scraper.models import FieldSpec, ScraplingConfig


def extract_value(selector: Selector, field: FieldSpec, base_url: str | None = None) -> str | None:
    selected = _select(selector, field)
    values = _values(selected, field)
    if not values:
        if field.required:
            raise ValueError(f"required field missing: {field.name}")
        return field.default if field.default else None

    if field.multiple:
        value = field.join_with.join(values)
    else:
        value = values[0]
    if base_url and (
        field.kind == "url" or field.attr == "href" or field.css and "::attr(href)" in field.css
    ):
        value = urljoin(base_url, value)
    return value.strip()


def extract_rows(page: Selector, config: ScraplingConfig, url: str) -> list[dict[str, str | None]]:
    rows: list[dict[str, str | None]] = []
    for row_selector in page.css(config.extract.row_selector):
        row: dict[str, str | None] = {}
        for field in config.extract.fields:
            row[field.name] = extract_value(row_selector, field, url)
        rows.append(row)
    return rows


def extract_next_urls(page: Selector, config: ScraplingConfig, url: str) -> list[str]:
    if not config.extract.next_page_css:
        return []
    values = page.css(config.extract.next_page_css).getall()
    return [urljoin(url, value.strip()) for value in values if value and value.strip()]


def _select(selector: Selector, field: FieldSpec) -> Any:
    if field.css:
        return selector.css(field.css, adaptive=True, auto_save=False)
    if field.xpath:
        return selector.xpath(field.xpath, adaptive=True, auto_save=False)
    raise ValueError(f"field has no selector: {field.name}")


def _values(selected: Any, field: FieldSpec) -> list[str]:
    if field.attr:
        values = selected.attrib.get(field.attr)
        if values is None:
            return []
        return [str(values).strip()]
    if field.multiple:
        raw_values = selected.getall()
    else:
        value = selected.get(default=None)
        raw_values = [] if value is None else [value]
    return [str(value).strip() for value in raw_values if str(value).strip()]
