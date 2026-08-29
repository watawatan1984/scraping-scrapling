from pathlib import Path

from scraper.export import normalize_row, write_csv


def test_normalize_row_replaces_none_with_empty_string() -> None:
    assert normalize_row({"title": "Alpha", "price": None}) == {"title": "Alpha", "price": ""}


def test_write_csv_uses_utf8_sig_and_header(tmp_path: Path) -> None:
    output = tmp_path / "nested" / "items.csv"
    write_csv([{"title": "Alpha", "price": "$10"}], output, "utf-8-sig", ["title", "price"])
    assert output.read_bytes().startswith(b"\xef\xbb\xbf")
    assert output.read_text(encoding="utf-8-sig").splitlines()[0] == "title,price"

