from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Literal, cast

import yaml

from scraper.models import (
    AdaptiveSpec,
    FetcherSpec,
    FieldSpec,
    LimitSpec,
    LoggingSpec,
    OutputSpec,
    RequestSpec,
    RetrySpec,
    ScraplingConfig,
    SessionSpec,
    TargetSpec,
    ThrottleSpec,
)

LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
ENV_REF = re.compile(r"^env:([A-Za-z_][A-Za-z0-9_]*)$")
SESSION_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
SENSITIVE_HEADER_NAMES = {
    "authorization",
    "cookie",
    "proxy-authorization",
    "x-api-key",
    "api-key",
    "apikey",
    "x-auth-token",
}


def load_config(path: Path) -> ScraplingConfig:
    with path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    if not isinstance(raw, dict):
        raise TypeError("configuration root must be a mapping")
    return validate_config(raw, base_dir=_project_root_for_config(path))


def validate_config(raw: dict[str, object], base_dir: Path | None = None) -> ScraplingConfig:
    resolved_base_dir = (base_dir or Path.cwd()).resolve()
    start_urls = _string_list(raw.get("start_urls"), "start_urls")
    if not start_urls:
        raise ValueError("start_urls must contain at least one URL")

    request_raw = _mapping(raw.get("request"), "request", required=False)
    limits_raw = _mapping(raw.get("limits"), "limits", required=False)
    fetcher_raw = _mapping(raw.get("fetcher"), "fetcher", required=False)
    adaptive_raw = _mapping(raw.get("adaptive"), "adaptive", required=False)
    session_raw = _mapping(raw.get("session"), "session", required=False)
    extract_raw = _mapping(raw.get("extract"), "extract")
    output_raw = _mapping(raw.get("output"), "output")
    logging_raw = _mapping(raw.get("logging"), "logging", required=False)

    headers = _resolve_header_refs(_mapping(request_raw.get("headers"), "request.headers", False))
    mode = str(fetcher_raw.get("mode", "http"))
    if mode not in {"http", "dynamic"}:
        raise ValueError("fetcher.mode must be 'http' or 'dynamic'")
    typed_mode = cast(Literal["http", "dynamic"], mode)

    level = str(logging_raw.get("level", "INFO")).upper()
    if level not in LOG_LEVELS:
        raise ValueError(f"unsupported logging.level: {level}")

    fields_raw = _list(extract_raw.get("fields"), "extract.fields")
    fields = [_field_spec(item, index) for index, item in enumerate(fields_raw)]
    if not fields:
        raise ValueError("extract.fields must contain at least one field")

    output_path = output_raw.get("path")
    if not isinstance(output_path, str) or not output_path:
        raise ValueError("output.path must be a non-empty string")
    output_safe_root = (resolved_base_dir / "output").resolve()
    resolved_output_path = _contained_output_path(output_path, output_safe_root)

    session_name = _optional_string(session_raw.get("name"), "session.name")
    if session_name and not SESSION_NAME.fullmatch(session_name):
        raise ValueError("session.name must contain only letters, digits, dot, underscore, or dash")
    session_path = _session_path(session_raw, resolved_base_dir, session_name)
    adaptive_storage_path = _adaptive_storage_path(adaptive_raw, resolved_base_dir)

    max_retries = _as_int(request_raw.get("max_retries", 3), "request.max_retries")
    backoff_seconds = _as_float(
        request_raw.get("backoff_seconds", 0.5), "request.backoff_seconds"
    )
    delay_seconds = _as_float(request_raw.get("delay_seconds", 0.25), "request.delay_seconds")
    if max_retries < 0:
        raise ValueError("request.max_retries must be >= 0")
    if backoff_seconds < 0 or delay_seconds < 0:
        raise ValueError("request delay/backoff values must be >= 0")

    return ScraplingConfig(
        start_urls=start_urls,
        request=RequestSpec(
            timeout_seconds=_as_float(
                request_raw.get("timeout_seconds", 15.0), "request.timeout_seconds"
            ),
            headers=headers,
            respect_robots_txt=_as_bool(
                request_raw.get("respect_robots_txt", True), "request.respect_robots_txt"
            ),
        ),
        limits=LimitSpec(
            max_pages=_as_int(limits_raw.get("max_pages", 3), "limits.max_pages"),
            max_items=_as_int(limits_raw.get("max_items", 50), "limits.max_items"),
            max_depth=_as_int(limits_raw.get("max_depth", 2), "limits.max_depth"),
        ),
        fetcher=FetcherSpec(
            mode=typed_mode,
            headless=_as_bool(fetcher_raw.get("headless", True), "fetcher.headless"),
        ),
        adaptive=AdaptiveSpec(
            enabled=_as_bool(adaptive_raw.get("enabled", True), "adaptive.enabled"),
            auto_save=_as_bool(adaptive_raw.get("auto_save", True), "adaptive.auto_save"),
            storage_path=adaptive_storage_path,
        ),
        session=SessionSpec(
            reuse=_as_bool(session_raw.get("reuse", True), "session.reuse"),
            load_persisted=_as_bool(
                session_raw.get("load_persisted", False), "session.load_persisted"
            ),
            name=session_name,
            path=session_path,
        ),
        throttle=ThrottleSpec(delay_seconds=delay_seconds),
        retry=RetrySpec(max_retries=max_retries, backoff_seconds=backoff_seconds),
        extract=TargetSpec(
            row_selector=str(extract_raw.get("row_selector", "")),
            fields=fields,
            next_page_css=_optional_string(extract_raw.get("next_page_css"), "extract.next_page_css")
            or "a.next::attr(href)",
            detail_link_css=_optional_string(
                extract_raw.get("detail_link_css"), "extract.detail_link_css"
            ),
        ),
        output=OutputSpec(
            path=resolved_output_path,
            safe_root=output_safe_root,
            encoding=str(output_raw.get("encoding", "utf-8-sig")),
            include_header=_as_bool(output_raw.get("include_header", True), "output.include_header"),
            field_order=_string_list(output_raw.get("field_order"), "output.field_order", False),
            dedupe_keys=_string_list(output_raw.get("dedupe_keys"), "output.dedupe_keys", False),
        ),
        logging=LoggingSpec(
            level=level,
            format=str(
                logging_raw.get("format", "%(asctime)s %(levelname)s %(name)s %(message)s")
            ),
        ),
    )


def _field_spec(item: object, index: int) -> FieldSpec:
    raw = _mapping(item, f"extract.fields[{index}]")
    name = raw.get("name")
    if not isinstance(name, str) or not name:
        raise ValueError(f"extract.fields[{index}].name must be a non-empty string")
    css = _optional_string(raw.get("css"), f"extract.fields[{index}].css")
    xpath = _optional_string(raw.get("xpath"), f"extract.fields[{index}].xpath")
    if not css and not xpath:
        raise ValueError(f"extract.fields[{index}] must set css or xpath")
    return FieldSpec(
        name=name,
        css=css,
        xpath=xpath,
        kind=str(raw.get("kind", "text")),
        attr=_optional_string(raw.get("attr"), f"extract.fields[{index}].attr"),
        default=str(raw.get("default", "")),
        required=_as_bool(raw.get("required", False), f"extract.fields[{index}].required"),
        multiple=_as_bool(raw.get("multiple", False), f"extract.fields[{index}].multiple"),
        join_with=str(raw.get("join_with", " ")),
    )


def _resolve_header_refs(raw: dict[str, object]) -> dict[str, str]:
    resolved: dict[str, str] = {}
    for key, value in raw.items():
        if not isinstance(key, str):
            raise TypeError("request.headers keys must be strings")
        if not isinstance(value, str):
            raise TypeError(f"request.headers.{key} must be a string")
        if _is_sensitive_header(key) and not value.startswith("env:"):
            raise ValueError(f"request.headers.{key} must use env:VARIABLE_NAME")
        resolved[key] = _resolve_env_ref(value, f"request.headers.{key}")
    return resolved


def _optional_env_string(value: object, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string")
    return _resolve_env_ref(value, name)


def _resolve_env_ref(value: str, name: str) -> str:
    if value.startswith("env:"):
        match = ENV_REF.fullmatch(value)
        if match is None:
            raise ValueError(f"{name} must use exact env:VARIABLE_NAME syntax")
        variable = match.group(1)
        if variable not in os.environ:
            raise ValueError(f"{name} references missing environment variable {variable}")
        return os.environ[variable]
    return value


def _session_path(
    raw: dict[str, object], base_dir: Path, session_name: str | None
) -> Path | None:
    load_persisted = _as_bool(raw.get("load_persisted", False), "session.load_persisted")
    configured_path = raw.get("path")
    sessions_root = (base_dir / "sessions").resolve()
    if configured_path is not None:
        if not isinstance(configured_path, str):
            raise TypeError("session.path must be a string")
        if not configured_path.startswith("env:"):
            raise ValueError("session.path must use env:VARIABLE_NAME")
        resolved = Path(_resolve_env_ref(configured_path, "session.path")).resolve()
        _ensure_under(resolved, sessions_root, "session.path")
        return resolved
    if not load_persisted:
        return None
    name = session_name or "default"
    return (sessions_root / name).resolve()


def _adaptive_storage_path(raw: dict[str, object], base_dir: Path) -> Path:
    configured_path = raw.get("storage_path")
    storage_root = (base_dir / ".scrapling").resolve()
    if configured_path is None:
        resolved = storage_root / "adaptive.sqlite3"
    else:
        if not isinstance(configured_path, str) or not configured_path:
            raise ValueError("adaptive.storage_path must be a non-empty string")
        path = Path(configured_path)
        resolved = path.resolve() if path.is_absolute() else (base_dir / path).resolve()
    _ensure_under(resolved, storage_root, "adaptive.storage_path")
    if resolved.exists() and resolved.is_dir():
        raise ValueError("adaptive.storage_path points to a directory")
    return resolved


def _contained_output_path(raw_path: str, safe_root: Path) -> Path:
    path = Path(raw_path)
    resolved = path.resolve() if path.is_absolute() else (safe_root.parent / path).resolve()
    _ensure_under(resolved, safe_root, "output.path")
    if resolved.exists() and resolved.is_dir():
        raise ValueError("output.path points to a directory")
    return resolved


def _project_root_for_config(path: Path) -> Path:
    for candidate in (path.parent, *path.parent.parents):
        if (candidate / "pyproject.toml").is_file():
            return candidate
    return path.parent


def _ensure_under(path: Path, root: Path, name: str) -> None:
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"{name} must stay under {root}") from exc


def _is_sensitive_header(name: str) -> bool:
    lowered = name.lower()
    return lowered in SENSITIVE_HEADER_NAMES or "api-key" in lowered or "token" in lowered


def _mapping(value: object, name: str, required: bool = True) -> dict[str, object]:
    if value is None and not required:
        return {}
    if not isinstance(value, dict):
        raise TypeError(f"{name} must be a mapping")
    return dict(value)


def _list(value: object, name: str) -> list[object]:
    if not isinstance(value, list):
        raise TypeError(f"{name} must be a list")
    return value


def _string_list(value: object, name: str, required: bool = True) -> list[str]:
    if value is None and not required:
        return []
    items = _list(value, name)
    if not all(isinstance(item, str) for item in items):
        raise ValueError(f"{name} must contain only strings")
    return [str(item) for item in items]


def _optional_string(value: object, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string")
    return value


def _as_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer")
    return value


def _as_float(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"{name} must be a number")
    return float(value)


def _as_bool(value: object, name: str) -> bool:
    if not isinstance(value, bool):
        raise TypeError(f"{name} must be a boolean")
    return value
