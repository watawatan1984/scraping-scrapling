from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import yaml

from scraper.config import load_config


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="scraper")
    parser.add_argument("--config", required=True, help="Path to YAML scraper config.")
    parser.add_argument("--dry-run", action="store_true", help="Validate config without crawling.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        config = load_config(Path(args.config))
    except (OSError, TypeError, ValueError, yaml.YAMLError) as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2
    if args.dry_run:
        print(f"validated {len(config.extract.fields)} extract fields for {config.start_urls[0]}")
        return 0

    logging.basicConfig(level=config.logging.level, format=config.logging.format, stream=sys.stderr)
    from scraper.runner import run_job

    summary = run_job(config)
    print(f"{summary.rows_written} rows written to {summary.output_path}")
    return 0
