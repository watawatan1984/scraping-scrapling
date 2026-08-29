from __future__ import annotations

import contextlib
import http.server
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Self

import pytest
from scrapling.parser import Selector

from scraper.config import load_config, validate_config
from scraper.fetching import FetchContext, fetch_page
from scraper.runner import run_job
from tests.helpers.demo_site_server import ReusableTCPServer


@contextlib.contextmanager
def cookie_site() -> Iterator[str]:
    class CookieHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/robots.txt":
                self._send(200, "User-agent: *\nAllow: /\n")
                return
            if self.path == "/listing/page-1.html":
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Set-Cookie", "round2=ok; Path=/")
                self.end_headers()
                self.wfile.write(
                    b"<html><body><article class='card'><a href='/details/1'>"
                    b"<span class='title'>Cookie One</span></a>"
                    b"<span class='price'>$1</span></article>"
                    b"<a class='next' href='/listing/page-2.html'>Next</a></body></html>"
                )
                return
            if self.path == "/listing/page-2.html":
                if self.headers.get("Cookie") != "round2=ok":
                    self._send(403, "missing cookie")
                    return
                self._send(
                    200,
                    "<html><body><article class='card'><a href='/details/2'>"
                    "<span class='title'>Cookie Two</span></a>"
                    "<span class='price'>$2</span></article></body></html>",
                )
                return
            self._send(404, "not found")

        def log_message(self, format: str, *args: object) -> None:
            return

        def _send(self, status: int, body: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))

    server = ReusableTCPServer(("127.0.0.1", 0), CookieHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_http_session_reuse_shares_cookies_across_follow_pages(tmp_path: Path) -> None:
    with cookie_site() as base_url:
        config = validate_config(
            {
                "start_urls": [f"{base_url}/listing/page-1.html"],
                "request": {"respect_robots_txt": True, "delay_seconds": 0.0},
                "limits": {"max_pages": 2},
                "session": {"reuse": True},
                "extract": {
                    "row_selector": ".card",
                    "fields": [
                        {"name": "title", "css": ".title::text"},
                        {"name": "price", "css": ".price::text"},
                    ],
                },
                "output": {"path": "output/items.csv", "field_order": ["title", "price"]},
            },
            base_dir=tmp_path,
        )

        summary = run_job(config)

    assert summary.rows_written == 2
    assert "Cookie Two,$2" in config.output.path.read_text(encoding="utf-8-sig")


def test_dynamic_reuse_session_is_created_once_for_multiple_fetches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = load_config(Path("config/example.yaml"))
    config.fetcher.mode = "dynamic"
    config.session.reuse = True
    config.session.load_persisted = False
    created: list[dict[str, Any]] = []
    fetched: list[str] = []

    class FakeDynamicSession:
        def __init__(self, **kwargs: Any) -> None:
            created.append(kwargs)

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def fetch(self, url: str, **kwargs: Any) -> Selector:
            fetched.append(url)
            return Selector("<html></html>", url=url)

    monkeypatch.setattr("scraper.fetching.DynamicSession", FakeDynamicSession)

    with FetchContext(config) as fetcher:
        fetcher.fetch("http://127.0.0.1:8768/listing/page-1.html")
        fetcher.fetch("http://127.0.0.1:8768/listing/page-2.html")

    assert len(created) == 1
    assert created[0]["google_search"] is False
    assert callable(created[0]["page_setup"])
    assert fetched == [
        "http://127.0.0.1:8768/listing/page-1.html",
        "http://127.0.0.1:8768/listing/page-2.html",
    ]


def test_dynamic_retry_is_owned_by_outer_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    config = load_config(Path("config/example.yaml"))
    config.fetcher.mode = "dynamic"
    config.session.reuse = False
    config.retry.max_retries = 0
    attempts: list[dict[str, Any]] = []
    sleeps: list[float] = []

    def failing_fetch(url: str, **kwargs: Any) -> Selector:
        attempts.append(kwargs)
        raise OSError("boom")

    monkeypatch.setattr("scraper.fetching.DynamicFetcher.fetch", failing_fetch)
    monkeypatch.setattr("scraper.fetching.time.sleep", sleeps.append)

    with pytest.raises(RuntimeError, match="boom"):
        fetch_page(config, "http://127.0.0.1:8768/listing/page-1.html")

    assert len(attempts) == 1
    assert attempts[0]["retries"] == 1
    assert attempts[0]["retry_delay"] == 0
    assert sleeps == []


def test_outer_retry_backoff_boundaries_for_dynamic(monkeypatch: pytest.MonkeyPatch) -> None:
    config = load_config(Path("config/example.yaml"))
    config.fetcher.mode = "dynamic"
    config.session.reuse = False
    config.retry.max_retries = 2
    config.retry.backoff_seconds = 0.25
    attempts = 0
    sleeps: list[float] = []

    def flaky_fetch(url: str, **kwargs: Any) -> Selector:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise OSError("temporary")
        return Selector("<html></html>", url=url)

    monkeypatch.setattr("scraper.fetching.DynamicFetcher.fetch", flaky_fetch)
    monkeypatch.setattr("scraper.fetching.time.sleep", sleeps.append)

    fetch_page(config, "http://127.0.0.1:8768/listing/page-1.html")

    assert attempts == 3
    assert sleeps == [0.25, 0.5]


def test_bundled_example_output_resolves_to_repo_output_not_config_output() -> None:
    config = load_config(Path("config/example.yaml"))
    repo_root = Path.cwd().resolve()
    assert config.output.path == repo_root / "output" / "items.csv"
    assert config.output.safe_root == repo_root / "output"
    assert "config\\output" not in str(config.output.path)


def test_validate_config_accepts_explicit_project_base_root(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    project_root.mkdir()
    config = validate_config(
        {
            "start_urls": ["http://127.0.0.1:8768/listing/page-1.html"],
            "extract": {
                "row_selector": ".card",
                "fields": [{"name": "title", "css": ".title::text"}],
            },
            "output": {"path": "output/items.csv"},
        },
        base_dir=project_root,
    )

    assert config.output.path == project_root / "output" / "items.csv"
    assert config.output.safe_root == project_root / "output"
