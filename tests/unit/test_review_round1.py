from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Self

import pytest
from scrapling.parser import Selector

from scraper.cli import main
from scraper.config import load_config
from scraper.extraction import extract_value
from scraper.fetching import effective_user_agent, fetch_page
from scraper.models import FieldSpec
from scraper.runner import run_job
from scraper.spiders.demo_spider import DemoSpider


def write_config(tmp_path: Path, body: str) -> Path:
    config_dir = tmp_path / "case"
    config_dir.mkdir(exist_ok=True)
    path = config_dir / "example.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def minimal_config(output: str = "output/items.csv", extra: str = "") -> str:
    return (
        "start_urls:\n"
        "  - http://127.0.0.1:8768/listing/page-1.html\n"
        "request:\n"
        "  headers:\n"
        "    User-Agent: DemoBot/1.0\n"
        "extract:\n"
        "  row_selector: .card\n"
        "  fields:\n"
        "    - name: title\n"
        "      css: '.title::text'\n"
        "output:\n"
        f"  path: {output}\n"
        f"{extra}"
    )


def test_robots_uses_configured_user_agent_case_insensitively(tmp_path: Path) -> None:
    path = write_config(
        tmp_path,
        minimal_config(
            extra=(
                "request:\n"
                "  headers:\n"
                "    user-agent: ReviewBot/2.0\n"
                "  respect_robots_txt: true\n"
            ),
        ),
    )
    assert effective_user_agent(load_config(path)) == "ReviewBot/2.0"


def test_runner_checks_initial_and_follow_urls_with_effective_user_agent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = load_config(Path("config/example.yaml"))
    config.request.headers = {"user-agent": "ReviewBot/2.0"}
    config.output.path = tmp_path / "output" / "items.csv"
    config.output.safe_root = tmp_path / "output"
    checked: list[tuple[str, str]] = []

    class FakeRobotsPolicy:
        def ensure_allowed(self, url: str, user_agent: str) -> None:
            checked.append((url, user_agent))

    pages = {
        "http://127.0.0.1:8768/listing/page-1.html": (
            "<html><body><article class='card'></article>"
            "<a class='next' href='/listing/page-2.html'>Next</a></body></html>"
        ),
        "http://127.0.0.1:8768/listing/page-2.html": (
            "<html><body><article class='card'></article></body></html>"
        ),
    }

    class FakeFetchContext:
        def __init__(self, cfg) -> None:
            self.cfg = cfg

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def fetch(self, url: str) -> Selector:
            return Selector(pages[url], url=url)

    monkeypatch.setattr("scraper.runner.RobotsPolicy", FakeRobotsPolicy)
    monkeypatch.setattr("scraper.runner.FetchContext", FakeFetchContext)
    monkeypatch.setattr("scraper.spiders.demo_spider.extract_rows", lambda page, cfg, url: [])

    run_job(config)

    assert checked == [
        ("http://127.0.0.1:8768/listing/page-1.html", "ReviewBot/2.0"),
        ("http://127.0.0.1:8768/listing/page-2.html", "ReviewBot/2.0"),
    ]


def test_dynamic_fetcher_receives_extra_headers_and_useragent(monkeypatch: pytest.MonkeyPatch) -> None:
    config = load_config(Path("config/example.yaml"))
    config.fetcher.mode = "dynamic"
    config.session.reuse = False
    config.request.headers = {"User-Agent": "DemoBot/1.0", "X-Trace": "trace-id"}
    captured: dict[str, Any] = {}

    def fake_fetch(url: str, **kwargs: Any) -> Selector:
        captured["url"] = url
        captured.update(kwargs)
        return Selector("<html></html>", url=url)

    monkeypatch.setattr("scraper.fetching.DynamicFetcher.fetch", fake_fetch)
    fetch_page(config, "http://127.0.0.1:8768/listing/page-1.html")

    assert captured["useragent"] == "DemoBot/1.0"
    assert captured["extra_headers"] == {"X-Trace": "trace-id"}
    assert captured["google_search"] is False
    assert callable(captured["page_setup"])
    assert "headers" not in captured


class RecordingSelector:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def css(self, selector: str, **kwargs: object) -> RecordingSelection:
        self.calls.append({"selector": selector, **kwargs})
        return RecordingSelection()


class RecordingSelection:
    def get(self, default: str | None = None) -> str:
        return "value"


def test_adaptive_flags_are_threaded_to_extraction_helper() -> None:
    selector = RecordingSelector()
    assert (
        extract_value(
            selector,  # type: ignore[arg-type]
            FieldSpec(name="title", css=".title::text"),
            adaptive_enabled=False,
            adaptive_auto_save=True,
        )
        == "value"
    )
    assert selector.calls == [
        {"selector": ".title::text", "adaptive": False, "auto_save": True}
    ]


def test_runner_threads_adaptive_flags(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    config = load_config(Path("config/example.yaml"))
    config.output.path = tmp_path / "output" / "items.csv"
    config.output.safe_root = tmp_path / "output"
    config.request.respect_robots_txt = False
    config.adaptive.enabled = False
    config.adaptive.auto_save = True
    calls: list[tuple[bool, bool]] = []

    def fake_extract_rows(page: Selector, cfg, url: str):
        calls.append((cfg.adaptive.enabled, cfg.adaptive.auto_save))
        return []

    class FakeFetchContext:
        def __init__(self, cfg) -> None:
            self.cfg = cfg

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def fetch(self, url: str) -> Selector:
            return Selector("<html></html>", url=url)

    monkeypatch.setattr("scraper.runner.FetchContext", FakeFetchContext)
    monkeypatch.setattr("scraper.spiders.demo_spider.extract_rows", fake_extract_rows)
    monkeypatch.setattr("scraper.runner.extract_next_urls", lambda page, config, url: [])

    run_job(config)

    assert calls == [(False, True)]


def test_http_session_reuse_uses_fetcher_session(monkeypatch: pytest.MonkeyPatch) -> None:
    config = load_config(Path("config/example.yaml"))
    config.session.reuse = True
    captured: dict[str, Any] = {}

    class FakeSession:
        def __init__(self, **kwargs: Any) -> None:
            captured["init"] = kwargs

        async def __aenter__(self) -> Self:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def get(self, url: str, **kwargs: Any) -> Selector:
            captured["get"] = kwargs
            return Selector("<html></html>", url=url)

    monkeypatch.setattr("scraper.fetching.FetcherSession", FakeSession)
    fetch_page(config, "http://127.0.0.1:8768/listing/page-1.html")

    assert captured["init"]["headers"] == {}
    assert captured["init"]["timeout"] == 15.0
    assert captured["init"]["stealthy_headers"] is False
    assert captured["init"]["selector_config"]["adaptive"] is True
    storage_file = Path(captured["init"]["selector_config"]["storage_args"]["storage_file"])
    assert storage_file.is_absolute()
    assert storage_file.parts[-2:] == (".scrapling", "adaptive.sqlite3")
    assert storage_file.parent == Path("config").resolve().parent / ".scrapling"
    assert captured["get"]["selector_config"]["adaptive"] is True
    assert captured["get"]["selector_config"]["storage_args"]["url"] == (
        "http://127.0.0.1:8768/listing/page-1.html"
    )


def test_dynamic_persisted_session_uses_contained_user_data_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    session_root = tmp_path / "case" / "sessions" / "profile-a"
    monkeypatch.setenv("SCRAPER_SESSION_PATH", str(session_root))
    path = write_config(
        tmp_path,
        minimal_config(
            extra=(
                "fetcher:\n"
                "  mode: dynamic\n"
                "session:\n"
                "  reuse: true\n"
                "  load_persisted: true\n"
                "  path: env:SCRAPER_SESSION_PATH\n"
            ),
        ),
    )
    config = load_config(path)
    captured: dict[str, Any] = {}

    class FakeDynamicSession:
        def __init__(self, **kwargs: Any) -> None:
            captured.update(kwargs)

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def fetch(self, url: str, **kwargs: Any) -> Selector:
            captured["fetch"] = kwargs
            return Selector("<html></html>", url=url)

    monkeypatch.setattr("scraper.fetching.DynamicSession", FakeDynamicSession)

    fetch_page(config, "http://127.0.0.1:8768/listing/page-1.html")

    assert captured["user_data_dir"] == str(session_root)
    assert captured["google_search"] is False
    assert captured["fetch"]["selector_config"]["adaptive"] is True


def test_runner_uses_demo_spider_parse_in_production_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = load_config(Path("config/example.yaml"))
    config.start_urls = ["http://127.0.0.1:8768/listing/page-1.html"]
    config.request.respect_robots_txt = False
    config.output.path = tmp_path / "output" / "items.csv"
    config.output.safe_root = tmp_path / "output"
    called: list[str] = []

    async def fake_parse(self: DemoSpider, response: Selector):
        called.append(response.url)
        yield {"title": "A", "price": "$1", "href": "http://127.0.0.1/item"}

    class FakeFetchContext:
        def __init__(self, cfg) -> None:
            self.cfg = cfg

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def fetch(self, url: str) -> Selector:
            return Selector("<html></html>", url=url)

    monkeypatch.setattr("scraper.runner.FetchContext", FakeFetchContext)
    monkeypatch.setattr("scraper.runner.extract_next_urls", lambda page, config, url: [])
    monkeypatch.setattr(DemoSpider, "parse", fake_parse)

    summary = run_job(config)

    assert summary.rows_written == 1
    assert called == ["http://127.0.0.1:8768/listing/page-1.html"]


def test_output_path_must_stay_under_config_output_root(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="output.path must stay under"):
        load_config(write_config(tmp_path, minimal_config(output="../items.csv")))

    with pytest.raises(ValueError, match="output.path must stay under"):
        load_config(write_config(tmp_path, minimal_config(output=str(tmp_path / "outside.csv"))))


def test_existing_output_directory_is_protected(tmp_path: Path) -> None:
    path = write_config(tmp_path, minimal_config(output="output"))
    (path.parent / "output").mkdir()
    with pytest.raises(ValueError, match="output.path points to a directory"):
        load_config(path)


def test_sensitive_header_literals_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="must use env:VARIABLE_NAME"):
        load_config(
            write_config(
                tmp_path,
                minimal_config(
                    extra=(
                        "request:\n"
                        "  headers:\n"
                        "    Authorization: Bearer literal-secret\n"
                    ),
                ),
            )
        )


def test_sensitive_header_env_missing_fails(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="missing environment variable"):
        load_config(
            write_config(
                tmp_path,
                minimal_config(
                    extra=(
                        "request:\n"
                        "  headers:\n"
                        "    X-API-Key: env:MISSING_REVIEW_KEY\n"
                    ),
                ),
            )
        )


def test_resolved_sensitive_header_is_not_printed_by_dry_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("SCRAPER_AUTHORIZATION", "Bearer resolved-secret-value")
    path = write_config(
        tmp_path,
        minimal_config(
            extra=(
                "request:\n"
                "  headers:\n"
                "    Authorization: env:SCRAPER_AUTHORIZATION\n"
            ),
        ),
    )

    assert main(["--config", str(path), "--dry-run"]) == 0
    captured = capsys.readouterr()
    assert "resolved-secret-value" not in captured.out
    assert "resolved-secret-value" not in captured.err


def test_literal_public_user_agent_is_allowed(tmp_path: Path) -> None:
    config = load_config(write_config(tmp_path, minimal_config()))
    assert config.request.headers == {"User-Agent": "DemoBot/1.0"}


def test_literal_session_path_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="session.path must use env:VARIABLE_NAME"):
        load_config(
            write_config(
                tmp_path,
                minimal_config(
                    extra=(
                        "session:\n"
                        "  load_persisted: true\n"
                        "  path: sessions/profile-a\n"
                    ),
                ),
            )
        )


def test_string_booleans_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(TypeError, match="request.respect_robots_txt must be a boolean"):
        load_config(
            write_config(
                tmp_path,
                minimal_config(
                    extra=(
                        "request:\n"
                        "  respect_robots_txt: \"false\"\n"
                    ),
                ),
            )
        )


@pytest.mark.parametrize(
    ("snippet", "message"),
    [
        ("fetcher:\n  headless: \"false\"\n", "fetcher.headless must be a boolean"),
        ("adaptive:\n  enabled: \"false\"\n", "adaptive.enabled must be a boolean"),
        ("adaptive:\n  auto_save: \"false\"\n", "adaptive.auto_save must be a boolean"),
        ("session:\n  reuse: \"false\"\n", "session.reuse must be a boolean"),
        ("session:\n  load_persisted: \"false\"\n", "session.load_persisted must be a boolean"),
        ("output:\n  path: output/items.csv\n  include_header: \"false\"\n", "output.include_header must be a boolean"),
        (
            (
                "extract:\n"
                "  row_selector: .card\n"
                "  fields:\n"
                "    - name: title\n"
                "      css: '.title::text'\n"
                "      required: \"false\"\n"
            ),
            "extract.fields[0].required must be a boolean",
        ),
        (
            (
                "extract:\n"
                "  row_selector: .card\n"
                "  fields:\n"
                "    - name: title\n"
                "      css: '.title::text'\n"
                "      multiple: \"false\"\n"
            ),
            "extract.fields[0].multiple must be a boolean",
        ),
    ],
)
def test_all_boolean_fields_reject_strings(tmp_path: Path, snippet: str, message: str) -> None:
    body = minimal_config(extra=snippet)
    with pytest.raises(TypeError, match=re.escape(message)):
        load_config(write_config(tmp_path, body))
