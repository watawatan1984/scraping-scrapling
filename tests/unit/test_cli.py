from pathlib import Path

from scraper.cli import main


def test_main_returns_usage_error_for_missing_config() -> None:
    assert main(["--config", "config/missing.yaml"]) == 2


def test_main_dry_run_validates_without_running_job(tmp_path: Path) -> None:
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
    assert main(["--config", str(path), "--dry-run"]) == 0

