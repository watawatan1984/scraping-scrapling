from pathlib import Path

from scraper.config import load_config
from scraper.runner import run_job


def test_run_job_matches_tracked_expected_csv(tmp_path: Path, demo_site_url: str) -> None:
    output_path = tmp_path / "output" / "items.csv"
    config = load_config(Path("config/example.yaml"))
    config.start_urls = [f"{demo_site_url}/listing/page-1.html"]
    config.output.path = output_path
    config.output.safe_root = output_path.parent
    summary = run_job(config)
    assert summary.rows_written == 2
    assert output_path.read_bytes() == Path("examples/expected/results.csv").read_bytes()


def test_run_job_obeys_limits(tmp_path: Path, demo_site_url: str) -> None:
    config = load_config(Path("config/example.yaml"))
    config.start_urls = [f"{demo_site_url}/listing/page-1.html"]
    config.output.path = tmp_path / "items.csv"
    config.output.safe_root = tmp_path
    config.limits.max_pages = 1
    summary = run_job(config)
    assert summary.pages_fetched == 1
    assert summary.rows_written == 1
