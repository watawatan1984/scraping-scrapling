from __future__ import annotations

import contextlib
import http.server
import threading
from collections.abc import Iterator
from pathlib import Path

from scraper.config import validate_config
from scraper.fetching import fetch_page
from tests.helpers.demo_site_server import ReusableTCPServer


@contextlib.contextmanager
def referer_site() -> Iterator[tuple[str, list[str | None]]]:
    referers: list[str | None] = []

    class RefererHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            referers.append(self.headers.get("Referer"))
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<html><body>ok</body></html>")

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ReusableTCPServer(("127.0.0.1", 0), RefererHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        yield f"http://{host}:{port}/page.html", referers
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_http_fetcher_does_not_send_scrapling_google_referer(tmp_path: Path) -> None:
    with referer_site() as (url, referers):
        config = validate_config(
            {
                "start_urls": [url],
                "request": {"respect_robots_txt": False},
                "session": {"reuse": False},
                "adaptive": {"enabled": False, "auto_save": False},
                "extract": {
                    "row_selector": ".card",
                    "fields": [{"name": "title", "css": ".title::text"}],
                },
                "output": {"path": "output/items.csv"},
            },
            base_dir=tmp_path,
        )

        fetch_page(config, url)

    assert not any(referer and "google.com" in referer.lower() for referer in referers)
