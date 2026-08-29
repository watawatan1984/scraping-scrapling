from __future__ import annotations

import csv
from collections.abc import Sequence
from pathlib import Path


def normalize_row(raw: dict[str, str | None]) -> dict[str, str]:
    return {key: value or "" for key, value in raw.items()}


def dedupe_rows(
    rows: Sequence[dict[str, str]],
    dedupe_keys: Sequence[str] | None,
) -> list[dict[str, str]]:
    if not dedupe_keys:
        return list(rows)
    seen: set[tuple[str, ...]] = set()
    unique: list[dict[str, str]] = []
    for row in rows:
        key = tuple(row.get(item, "") for item in dedupe_keys)
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    return unique


def write_csv(
    rows: Sequence[dict[str, str]],
    path: Path,
    encoding: str,
    field_order: Sequence[str] | None = None,
    include_header: bool = True,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(field_order or _infer_fields(rows))
    with path.open("w", encoding=encoding, newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        if include_header:
            writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})
    return path


def _infer_fields(rows: Sequence[dict[str, str]]) -> list[str]:
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    return fields
