from __future__ import annotations

import contextlib
import http.server
import threading
from collections.abc import Iterator
from pathlib import Path

from scraper.config import validate_config
from scraper.runner import run_job
from tests.helpers.demo_site_server import ReusableTCPServer


@contextlib.contextmanager
def dynamic_policy_site() -> Iterator[tuple[str, list[tuple[str, str | None]], list[str]]]:
    external_hits: list[str] = []

    class ExternalHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            external_hits.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"window.externalHit = true;")

        def log_message(self, format: str, *args: object) -> None:
            return

    external = ReusableTCPServer(("127.0.0.1", 0), ExternalHandler)
    external_thread = threading.Thread(target=external.serve_forever, daemon=True)
    external_thread.start()
    external_host, external_port = external.server_address
    external_url = f"http://{external_host}:{external_port}/external.js"
    main_hits: list[tuple[str, str | None]] = []

    class MainHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            main_hits.append((self.path, self.headers.get("Referer")))
            if self.path == "/robots.txt":
                self._send("text/plain", "User-agent: *\nDisallow: /blocked/\n")
            elif self.path == "/page.html":
                self._send(
                    "text/html",
                    (
                        "<html><head>"
                        "<script src='/allowed.js'></script>"
                        "<script src='/blocked/blocked.js'></script>"
                        f"<script src='{external_url}'></script>"
                        "</head><body>"
                        "<img src='/allowed-image.png' alt='allowed'>"
                        "<article class='card'><span class='title'>Dynamic safe</span></article>"
                        "</body></html>"
                    ),
                )
            elif self.path in {"/allowed.js", "/allowed-image.png"}:
                self._send("application/javascript", "window.allowedHit = true;")
            elif self.path == "/blocked/blocked.js":
                self._send("application/javascript", "window.blockedHit = true;")
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

        def _send(self, content_type: str, body: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))

    main = ReusableTCPServer(("127.0.0.1", 0), MainHandler)
    main_thread = threading.Thread(target=main.serve_forever, daemon=True)
    main_thread.start()
    try:
        main_host, main_port = main.server_address
        yield f"http://{main_host}:{main_port}", main_hits, external_hits
    finally:
        main.shutdown()
        main.server_close()
        main_thread.join(timeout=2)
        external.shutdown()
        external.server_close()
        external_thread.join(timeout=2)


def test_dynamic_fetcher_blocks_cross_origin_and_robot_denied_subrequests(
    tmp_path: Path,
) -> None:
    with dynamic_policy_site() as (base_url, main_hits, external_hits):
        config = validate_config(
            {
                "start_urls": [f"{base_url}/page.html"],
                "request": {
                    "headers": {"User-Agent": "FinalDynamicBot/1.0"},
                    "respect_robots_txt": True,
                    "delay_seconds": 0.0,
                    "timeout_seconds": 10.0,
                },
                "limits": {"max_pages": 1, "max_items": 5},
                "fetcher": {"mode": "dynamic", "headless": True},
                "adaptive": {"enabled": False, "auto_save": False},
                "session": {"reuse": False},
                "extract": {
                    "row_selector": ".card",
                    "fields": [{"name": "title", "css": ".title::text"}],
                },
                "output": {"path": "output/items.csv", "field_order": ["title"]},
            },
            base_dir=tmp_path,
        )

        summary = run_job(config)

    requested_paths = [path for path, _referer in main_hits]
    referers = [referer for _path, referer in main_hits if referer]
    assert summary.rows_written == 1
    assert "/page.html" in requested_paths
    assert "/allowed.js" in requested_paths
    assert "/allowed-image.png" in requested_paths
    assert "/blocked/blocked.js" not in requested_paths
    assert external_hits == []
    assert not any("google.com" in referer.lower() for referer in referers)
