from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal


@dataclass(slots=True)
class FieldSpec:
    name: str
    css: str | None = None
    xpath: str | None = None
    kind: str = "text"
    attr: str | None = None
    default: str = ""
    required: bool = False
    multiple: bool = False
    join_with: str = " "


@dataclass(slots=True)
class TargetSpec:
    row_selector: str
    fields: list[FieldSpec]
    next_page_css: str | None = "a.next::attr(href)"
    detail_link_css: str | None = None


@dataclass(slots=True)
class FetcherSpec:
    mode: Literal["http", "dynamic"] = "http"
    headless: bool = True


@dataclass(slots=True)
class AdaptiveSpec:
    enabled: bool = True
    auto_save: bool = True
    storage_path: Path | None = None


@dataclass(slots=True)
class SessionSpec:
    reuse: bool = True
    load_persisted: bool = False
    name: str | None = None
    path: Path | None = None


@dataclass(slots=True)
class ThrottleSpec:
    delay_seconds: float = 0.25


@dataclass(slots=True)
class RetrySpec:
    max_retries: int = 3
    backoff_seconds: float = 0.5


@dataclass(slots=True)
class RequestSpec:
    timeout_seconds: float = 15.0
    headers: dict[str, str] | None = None
    respect_robots_txt: bool = True


@dataclass(slots=True)
class LimitSpec:
    max_pages: int = 3
    max_items: int = 50
    max_depth: int = 2


@dataclass(slots=True)
class OutputSpec:
    path: Path
    safe_root: Path
    encoding: str = "utf-8-sig"
    include_header: bool = True
    field_order: list[str] | None = None
    dedupe_keys: list[str] | None = None


@dataclass(slots=True)
class LoggingSpec:
    level: str = "INFO"
    format: str = "%(asctime)s %(levelname)s %(name)s %(message)s"


@dataclass(slots=True)
class CrawlSummary:
    pages_fetched: int
    rows_extracted: int
    rows_written: int
    output_path: Path


@dataclass(slots=True)
class ScraplingConfig:
    start_urls: list[str]
    request: RequestSpec
    limits: LimitSpec
    fetcher: FetcherSpec
    adaptive: AdaptiveSpec
    session: SessionSpec
    throttle: ThrottleSpec
    retry: RetrySpec
    extract: TargetSpec
    output: OutputSpec
    logging: LoggingSpec
