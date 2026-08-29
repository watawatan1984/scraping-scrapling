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

