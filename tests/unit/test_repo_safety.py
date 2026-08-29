from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

FORBIDDEN_PATHS = re.compile(
    r"(^|/)(\.env(\..*)?|.*(cookie|cookies|profile|profiles|token|tokens|secret|secrets|credential|credentials).*)$",
    re.IGNORECASE,
)
SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(api[_-]?key|secret|token|password|cookie|session|bearer)\b\s*[:=]\s*['\"][^'\"]{12,}['\"]"
)
SCANNED_SUFFIXES = {".py", ".toml", ".yml", ".yaml", ".ini", ".json"}
JAPANESE_README_HEADINGS = [
    "これはボイラープレートです",
    "30分で動かす",
    "YAMLの編集箇所",
    "FetcherとDynamicFetcher",
    "Selectorとadaptive recovery",
    "Spiderクロールと停止条件",
    "robots.txt・セッション・スロットル・Retry",
    "ログ・Screenshot・CSVでのデバッグ",
    "スリープと待機",
    "安全上の非目標",
    "トラブルシューティング",
    "関連するscraping-xxxリポジトリ",
]
ENGLISH_README_HEADINGS = [
    "This is a Boilerplate",
    "Run It in 30 Minutes",
    "What to Edit in YAML",
    "Fetcher and DynamicFetcher",
    "Selector and Adaptive Recovery",
    "Spider Crawling and Stop Conditions",
    "robots.txt, Sessions, Throttle, and Retry",
    "Debugging with Logs, Screenshots, and CSV",
    "Sleep and Waiting",
    "Safety Non-Goals",
    "Troubleshooting",
    "Related scraping-xxx Repositories",
]
CI_COMMANDS = [
    "python -m ruff check .",
    "python -m mypy src/scraper",
    "pytest -q",
    "python -m scraper --config config/example.yaml --dry-run",
    "git diff --check",
]
EXPECTED_GITIGNORE = """\
.venv/
__pycache__/
*.py[cod]
.pytest_cache/
.ruff_cache/
.mypy_cache/
.coverage
htmlcov/
.env
.env.*
output/
.scrapling/
playwright/.auth/
cookies.json
storage_state.json
profiles/
sessions/
"""


def test_secret_patterns_are_not_present_in_tracked_paths_or_blobs() -> None:
    tracked = _tracked_files()
    assert not any(FORBIDDEN_PATHS.search(relpath) for relpath in tracked)
    _assert_no_secret_assignments("HEAD", _head_blob_texts())
    _assert_no_secret_assignments("index", _index_blob_texts())


def test_staged_only_secret_fixture_is_detected(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.invalid")
    _git(repo, "config", "user.name", "Test User")
    (repo / "clean.py").write_text("TOKEN_NAME = 'env:ONLY_REFERENCES'\n", encoding="utf-8")
    _git(repo, "add", "clean.py")
    _git(repo, "commit", "-m", "initial")

    staged = repo / "staged.py"
    staged.write_text("api_" + "key = '12345678901234567890'\n", encoding="utf-8")
    _git(repo, "add", "staged.py")

    texts = _index_blob_texts(repo)
    with pytest.raises(AssertionError):
        _assert_no_secret_assignments("index", texts)


def test_readme_mentions_benign_bottlenecks_and_exclusions() -> None:
    text = Path("README.md").read_text(encoding="utf-8")
    lowered = text.lower()
    assert "boilerplate" in lowered
    assert "scrapling install" in text
    assert "StealthyFetcher" in text
    assert "proxy rotation" in lowered
    assert "CAPTCHA" in text
    assert "access-control bypass" in lowered
    assert "Chromium" in text and "Chrome" in text
    assert "Safari" in text and "Firefox" in text
    for heading in JAPANESE_README_HEADINGS:
        assert f"## {heading}" in text


def test_english_readme_mirrors_safety_contract() -> None:
    text = Path("README.en.md").read_text(encoding="utf-8")
    lowered = text.lower()
    assert "boilerplate" in lowered
    assert "scrapling install" in text
    assert "stealthyfetcher" in lowered
    assert "proxy rotation" in lowered
    assert "captcha" in lowered
    assert "access-control bypass" in lowered
    assert "Chromium" in text and "Chrome" in text
    assert "Safari" in text and "Firefox" in text
    for heading in ENGLISH_README_HEADINGS:
        assert f"## {heading}" in text


def test_ci_workflow_uses_exact_local_gate_commands() -> None:
    workflow = Path(".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert re.search(r"^name:\s*ci$", workflow, re.MULTILINE)
    assert "actions/checkout@v4" in workflow
    assert "actions/setup-python@v5" in workflow
    assert "python-version: '3.11'" in workflow
    assert 'python -m pip install -e ".[dev]"' in workflow
    assert "scrapling install" in workflow
    positions = [workflow.index(command) for command in CI_COMMANDS]
    assert positions == sorted(positions)


def test_metadata_contract_files_are_exact() -> None:
    assert Path(".gitignore").read_text(encoding="utf-8") == EXPECTED_GITIGNORE
    license_text = Path("LICENSE").read_text(encoding="utf-8")
    assert license_text.startswith("MIT License\n\nCopyright (c) 2026 watawatan1984\n")


def test_example_config_matches_expected_csv_contract() -> None:
    config = Path("config/example.yaml").read_text(encoding="utf-8")
    expected = Path("examples/expected/results.csv").read_text(encoding="utf-8-sig")
    assert "encoding: utf-8-sig" in config
    assert "field_order: [title, price, href]" in config
    assert expected.splitlines() == [
        "title,price,href",
        "Alpha Widget,$10,http://127.0.0.1:8768/details/item-1.html",
        "Beta Widget,$20,http://127.0.0.1:8768/details/item-2.html",
    ]


def _tracked_files(repo: Path = Path(".")) -> list[str]:
    return _git(repo, "ls-files").splitlines()


def _head_blob_texts(repo: Path = Path(".")) -> list[tuple[str, str]]:
    try:
        files = _git(repo, "ls-tree", "-r", "--name-only", "HEAD").splitlines()
    except subprocess.CalledProcessError:
        return []
    return [
        (path, _git(repo, "show", f"HEAD:{path}"))
        for path in files
        if _should_scan(path)
    ]


def _index_blob_texts(repo: Path = Path(".")) -> list[tuple[str, str]]:
    files = _tracked_files(repo)
    return [
        (path, _git(repo, "show", f":{path}"))
        for path in files
        if _should_scan(path)
    ]


def _should_scan(path: str) -> bool:
    if path.startswith("README"):
        return False
    return Path(path).suffix in SCANNED_SUFFIXES


def _assert_no_secret_assignments(label: str, files: list[tuple[str, str]]) -> None:
    offenders = [
        f"{label}:{path}"
        for path, text in files
        if SECRET_ASSIGNMENT.search(text)
    ]
    assert offenders == []


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
