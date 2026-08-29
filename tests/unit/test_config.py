from pathlib import Path

from scraper.config import load_config


def test_load_config_defaults_csv_encoding(tmp_path: Path) -> None:
    path = tmp_path / "example.yaml"
    path.write_text(
        "start_urls:\n"
        "  - http://127.0.0.1:8768/listing/page-1.html\n"
        "request:\n"
        "  delay_seconds: 0.1\n"
        "limits:\n"
        "  max_pages: 2\n"
        "extract:\n"
        "  row_selector: .card\n"
        "  fields:\n"
        "    - name: title\n"
        "      css: '#p1::text'\n"
        "output:\n"
        "  path: output/items.csv\n",
        encoding="utf-8",
    )
    config = load_config(path)
    assert config.output.encoding == "utf-8-sig"
    assert config.logging.level == "INFO"


def test_load_config_resolves_exact_env_refs(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCRAPER_USER_AGENT", "DemoBot/1.0")
    path = tmp_path / "example.yaml"
    path.write_text(
        "start_urls:\n"
        "  - http://127.0.0.1:8768/listing/page-1.html\n"
        "request:\n"
        "  headers:\n"
        "    User-Agent: env:SCRAPER_USER_AGENT\n"
        "extract:\n"
        "  row_selector: .card\n"
        "  fields:\n"
        "    - name: title\n"
        "      css: '.title::text'\n"
        "output:\n"
        "  path: output/items.csv\n",
        encoding="utf-8",
    )
    config = load_config(path)
    assert config.request.headers == {"User-Agent": "DemoBot/1.0"}
    assert not any("env:" in value for value in config.request.headers.values())


def test_load_config_rejects_invalid_env_ref(tmp_path: Path) -> None:
    path = tmp_path / "example.yaml"
    path.write_text(
        "start_urls:\n"
        "  - http://127.0.0.1:8768/listing/page-1.html\n"
        "request:\n"
        "  headers:\n"
        "    User-Agent: env:bad-name\n"
        "extract:\n"
        "  row_selector: .card\n"
        "  fields:\n"
        "    - name: title\n"
        "      css: '.title::text'\n"
        "output:\n"
        "  path: output/items.csv\n",
        encoding="utf-8",
    )
    try:
        load_config(path)
    except ValueError as exc:
        assert "exact env:VARIABLE_NAME syntax" in str(exc)
    else:
        raise AssertionError("expected invalid env ref to fail")
