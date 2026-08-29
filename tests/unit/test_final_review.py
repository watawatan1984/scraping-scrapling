from __future__ import annotations

from pathlib import Path
from typing import Any

from scrapling.parser import Selector

from scraper.config import validate_config
from scraper.extraction import extract_value
from scraper.fetching import fetch_page
from scraper.models import FieldSpec


def _config(tmp_path: Path, extra: dict[str, object] | None = None):
    raw: dict[str, object] = {
        "start_urls": ["http://allowed.test/page.html"],
        "request": {"headers": {"User-Agent": "FinalBot/1.0"}},
        "fetcher": {"mode": "http"},
        "extract": {
            "row_selector": ".card",
            "fields": [{"name": "title", "css": ".title::text"}],
        },
        "output": {"path": "output/items.csv"},
    }
    if extra:
        raw.update(extra)
    config = validate_config(raw, base_dir=tmp_path)
    config.session.reuse = False
    return config


def test_http_fetcher_disables_stealthy_headers_and_uses_contained_adaptive_storage(
    monkeypatch, tmp_path: Path
) -> None:
    config = _config(tmp_path)
    captured: dict[str, Any] = {}

    def fake_get(url: str, **kwargs: Any) -> Selector:
        captured.update(kwargs)
        return Selector(
            "<html><body><span class='title'>Stored</span></body></html>",
            url=url,
            **kwargs["selector_config"],
        )

    monkeypatch.setattr("scraper.fetching.Fetcher.get", fake_get)

    page = fetch_page(config, "http://allowed.test/page.html")
    value = extract_value(
        page,
        FieldSpec(name="title", css=".title::text"),
        adaptive_enabled=config.adaptive.enabled,
        adaptive_auto_save=config.adaptive.auto_save,
    )

    assert value == "Stored"
    assert captured["stealthy_headers"] is False
    storage_file = Path(captured["selector_config"]["storage_args"]["storage_file"])
    assert storage_file == tmp_path / ".scrapling" / "adaptive.sqlite3"
    assert storage_file.exists()
    assert ".venv" not in storage_file.parts


def test_adaptive_auto_save_false_does_not_create_persistent_storage(
    monkeypatch, tmp_path: Path
) -> None:
    config = _config(tmp_path, {"adaptive": {"enabled": True, "auto_save": False}})
    captured: dict[str, Any] = {}

    def fake_get(url: str, **kwargs: Any) -> Selector:
        captured.update(kwargs)
        return Selector(
            "<html><body><span class='title'>No store</span></body></html>",
            url=url,
            **kwargs["selector_config"],
        )

    monkeypatch.setattr("scraper.fetching.Fetcher.get", fake_get)

    page = fetch_page(config, "http://allowed.test/page.html")
    assert (
        extract_value(
            page,
            FieldSpec(name="title", css=".title::text"),
            adaptive_enabled=config.adaptive.enabled,
            adaptive_auto_save=config.adaptive.auto_save,
        )
        == "No store"
    )

    assert captured["selector_config"] == {"adaptive": False}
    assert not (tmp_path / ".scrapling").exists()


def test_dynamic_fetcher_kwargs_disable_google_referer_and_route_subrequests(
    monkeypatch, tmp_path: Path
) -> None:
    config = _config(
        tmp_path,
        {
            "fetcher": {"mode": "dynamic"},
            "request": {
                "headers": {"User-Agent": "FinalBot/1.0", "X-Public": "yes"},
                "respect_robots_txt": True,
            },
        },
    )
    captured: dict[str, Any] = {}
    robot_checks: list[tuple[str, str]] = []

    class FakeRobotsPolicy:
        def allowed(self, url: str, user_agent: str) -> bool:
            robot_checks.append((url, user_agent))
            return not url.endswith("/blocked.js")

    class FakePage:
        def route(self, pattern: str, handler: Any) -> None:
            captured["pattern"] = pattern
            captured["handler"] = handler

    class FakeRequest:
        def __init__(self, url: str) -> None:
            self.url = url

    class FakeRoute:
        def __init__(self) -> None:
            self.decision: str | None = None

        def continue_(self) -> None:
            self.decision = "continue"

        def abort(self) -> None:
            self.decision = "abort"

    def fake_fetch(url: str, **kwargs: Any) -> Selector:
        captured.update(kwargs)
        kwargs["page_setup"](FakePage())
        return Selector("<html></html>", url=url)

    monkeypatch.setattr("scraper.fetching.RobotsPolicy", FakeRobotsPolicy)
    monkeypatch.setattr("scraper.fetching.DynamicFetcher.fetch", fake_fetch)

    fetch_page(config, "http://allowed.test/page.html")

    handler = captured["handler"]

    def decision(url: str) -> str | None:
        route = FakeRoute()
        handler(route, FakeRequest(url))
        return route.decision

    assert captured["google_search"] is False
    assert captured["network_idle"] is False
    assert captured["wait"] == 0
    assert captured["useragent"] == "FinalBot/1.0"
    assert captured["extra_headers"] == {"X-Public": "yes"}
    assert captured["pattern"] == "**/*"
    assert decision("data:text/plain,inline") == "continue"
    assert decision("http://allowed.test/robots.txt") == "continue"
    assert decision("http://allowed.test/favicon.ico") == "continue"
    assert decision("http://allowed.test/blocked.js") == "abort"
    assert decision("http://external.test/script.js") == "abort"
    assert decision("file:///C:/Users/wata/Documents/New%20project/secret.txt") == "abort"
    assert decision("ftp://allowed.test/file.txt") == "abort"
    assert decision("ws://allowed.test/socket") == "abort"
    assert decision("wss://allowed.test/socket") == "abort"
    assert robot_checks == [
        ("http://allowed.test/favicon.ico", "FinalBot/1.0"),
        ("http://allowed.test/blocked.js", "FinalBot/1.0"),
    ]


def test_adaptive_storage_path_is_contained_under_project_scrapling_root(tmp_path: Path) -> None:
    config = _config(tmp_path)
    assert config.adaptive.storage_path == tmp_path / ".scrapling" / "adaptive.sqlite3"

    for value in ("../adaptive.sqlite3", str(tmp_path.parent / "outside.sqlite3")):
        try:
            validate_config(
                {
                    "start_urls": ["http://allowed.test/page.html"],
                    "adaptive": {"storage_path": value},
                    "extract": {
                        "row_selector": ".card",
                        "fields": [{"name": "title", "css": ".title::text"}],
                    },
                    "output": {"path": "output/items.csv"},
                },
                base_dir=tmp_path,
            )
        except ValueError as exc:
            assert "adaptive.storage_path must stay under" in str(exc)
        else:  # pragma: no cover
            raise AssertionError(f"adaptive.storage_path accepted unsafe value {value!r}")
