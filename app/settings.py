from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml  # type: ignore
except ModuleNotFoundError:  # pragma: no cover
    yaml = None


BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = BASE_DIR / "config"
DATA_DIR = BASE_DIR / "data"
LOG_DIR = DATA_DIR / "logs"
REPORT_DIR = DATA_DIR / "reports"
OFFSET_FILE = DATA_DIR / "read_offsets.json"


@dataclass
class SMTPConfig:
    host: str = ""
    port: int = 25
    username: str = ""
    password: str = ""
    sender: str = ""
    recipients: list[str] = field(default_factory=list)
    use_tls: bool = False


@dataclass
class WebhookConfig:
    enabled: bool = False
    url: str = ""
    timeout: int = 5


@dataclass
class MultilineConfig:
    enabled: bool = True
    start_pattern: str = r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}"
    max_lines: int = 200


@dataclass
class AppConfig:
    log_dir: Path = LOG_DIR
    report_dir: Path = REPORT_DIR
    offset_file: Path = OFFSET_FILE
    include_patterns: list[str] = field(default_factory=lambda: ["*.log"])
    exclude_patterns: list[str] = field(default_factory=lambda: ["*.gz", "*.tmp", "*.zip"])
    keywords: list[str] = field(default_factory=lambda: ["error", "timeout", "exception"])
    report_filename_prefix: str = "daily_report"
    smtp: SMTPConfig = field(default_factory=SMTPConfig)
    webhook: WebhookConfig = field(default_factory=WebhookConfig)
    multiline: MultilineConfig = field(default_factory=MultilineConfig)


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    if yaml is not None:
        data = yaml.safe_load(text) or {}
        if not isinstance(data, dict):
            raise ValueError(f"Invalid YAML structure in {path}")
        return data
    return _simple_yaml_load(text)


def _parse_scalar(value: str) -> Any:
    lowered = value.lower()
    if lowered in {"true", "false"}:
        return lowered == "true"
    if lowered in {"null", "none"}:
        return None
    if value == "[]":
        return []
    if value == "{}":
        return {}
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    try:
        if "." in value:
            return float(value)
        return int(value)
    except ValueError:
        return value


def _simple_yaml_load(text: str) -> dict[str, Any]:
    root: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(-1, root)]
    lines = text.splitlines()

    for index, raw_line in enumerate(lines):
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue

        indent = len(raw_line) - len(raw_line.lstrip(" "))
        line = raw_line.strip()

        while stack and indent <= stack[-1][0]:
            stack.pop()

        parent = stack[-1][1]

        if line.startswith("- "):
            if not isinstance(parent, list):
                raise ValueError("Invalid YAML list structure")
            item_content = line[2:].strip()
            if not item_content:
                item: Any = {}
                parent.append(item)
                stack.append((indent, item))
            elif ":" in item_content:
                key, value = item_content.split(":", 1)
                item = {key.strip(): _parse_scalar(value.strip()) if value.strip() else {}}
                parent.append(item)
                if value.strip() == "":
                    stack.append((indent, item[key.strip()]))
                else:
                    stack.append((indent, item))
            else:
                parent.append(_parse_scalar(item_content))
            continue

        if ":" not in line:
            raise ValueError(f"Invalid YAML line: {raw_line}")

        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()

        if value == "":
            next_container: Any = [] if _next_non_empty_is_list(lines, index, indent) else {}
            if isinstance(parent, dict):
                parent[key] = next_container
            else:
                raise ValueError("Invalid YAML mapping structure")
            stack.append((indent, next_container))
        else:
            if not isinstance(parent, dict):
                raise ValueError("Invalid YAML scalar structure")
            parent[key] = _parse_scalar(value)

    return root


def _next_non_empty_is_list(lines: list[str], current_index: int, current_indent: int) -> bool:
    for line in lines[current_index + 1 :]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent <= current_indent:
            return False
        return line.strip().startswith("- ")
    return False


def load_app_config(path: Path | None = None) -> AppConfig:
    path = path or (CONFIG_DIR / "app.yaml")
    data = _load_yaml(path)

    smtp_data = data.get("smtp", {})
    webhook_data = data.get("webhook", {})
    multiline_data = data.get("multiline", {})

    config = AppConfig(
        log_dir=Path(data.get("log_dir", LOG_DIR)),
        report_dir=Path(data.get("report_dir", REPORT_DIR)),
        offset_file=Path(data.get("offset_file", OFFSET_FILE)),
        include_patterns=list(data.get("include_patterns", ["*.log"])),
        exclude_patterns=list(data.get("exclude_patterns", ["*.gz", "*.tmp", "*.zip"])),
        keywords=data.get("keywords", ["error", "timeout", "exception"]),
        report_filename_prefix=data.get("report_filename_prefix", "daily_report"),
        smtp=SMTPConfig(
            host=smtp_data.get("host", ""),
            port=int(smtp_data.get("port", 25)),
            username=smtp_data.get("username", ""),
            password=smtp_data.get("password", ""),
            sender=smtp_data.get("sender", ""),
            recipients=list(smtp_data.get("recipients", [])),
            use_tls=bool(smtp_data.get("use_tls", False)),
        ),
        webhook=WebhookConfig(
            enabled=bool(webhook_data.get("enabled", False)),
            url=webhook_data.get("url", ""),
            timeout=int(webhook_data.get("timeout", 5)),
        ),
        multiline=MultilineConfig(
            enabled=bool(multiline_data.get("enabled", True)),
            start_pattern=multiline_data.get(
                "start_pattern",
                r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}",
            ),
            max_lines=int(multiline_data.get("max_lines", 200)),
        ),
    )

    config.log_dir.mkdir(parents=True, exist_ok=True)
    config.report_dir.mkdir(parents=True, exist_ok=True)
    config.offset_file.parent.mkdir(parents=True, exist_ok=True)
    return config


def load_rules(path: Path | None = None) -> list[dict[str, Any]]:
    path = path or (CONFIG_DIR / "rules.yaml")
    data = _load_yaml(path)
    rules = data.get("rules", [])
    if not isinstance(rules, list):
        raise ValueError(f"rules must be a list in {path}")
    return rules
