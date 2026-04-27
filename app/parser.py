from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

LEVELS = ("DEBUG", "INFO", "WARNING", "WARN", "ERROR", "CRITICAL")
LEVEL_PATTERN = "|".join(LEVELS)
LOG_PATTERN = re.compile(
    rf"""
    ^
    (?P<timestamp>\d{{4}}-\d{{2}}-\d{{2}}[T\s]\d{{2}}:\d{{2}}:\d{{2}})
    \s*
    (?:\[(?P<level1>{LEVEL_PATTERN})\]|(?P<level2>{LEVEL_PATTERN}))
    \s*
    (?:(?P<source>[\w.\-/]+)\s*[-:]\s*)?
    (?P<message>.*?)
    $
    """,
    re.IGNORECASE | re.VERBOSE | re.DOTALL,
)
EXCEPTION_PATTERN = re.compile(r"([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception|Timeout))")


@dataclass
class LogRecord:
    raw: str
    level: str
    message: str
    timestamp: datetime | None = None
    source: str = "unknown"
    exception_type: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)


def _infer_level(line: str) -> str:
    upper = line.upper()
    for level in LEVELS:
        if level in upper:
            return "WARNING" if level == "WARN" else level
    return "INFO"


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def extract_exception_type(message: str) -> str | None:
    match = EXCEPTION_PATTERN.search(message)
    return match.group(1) if match else None


def normalize_exception(message: str) -> str:
    normalized = re.sub(r"'[^']*'|\"[^\"]*\"", "<STR>", message)
    normalized = re.sub(r"\b(order|job|shard|tenant|version)\s+[\w.-]+\b", r"\1 <ID>", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\b\d+\s*ms\b", "<N>ms", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\b\d+\s*(s|sec|secs|second|seconds)\b", "<N>s", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\b\d+\s*(m|min|mins|minute|minutes)\b", "<N>m", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\b\d+\b", "<N>", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def parse_line(line: str) -> LogRecord:
    line = line.rstrip("\n")
    match = LOG_PATTERN.match(line)
    if match:
        level = match.group("level1") or match.group("level2") or "INFO"
        message = match.group("message").strip()
        source = match.group("source") or "unknown"
        timestamp = _parse_timestamp(match.group("timestamp"))
    else:
        level = _infer_level(line)
        message = line.strip()
        source = "unknown"
        timestamp = None

    level = level.upper()
    if level == "WARN":
        level = "WARNING"

    return LogRecord(
        raw=line,
        level=level,
        message=message,
        timestamp=timestamp,
        source=source,
        exception_type=extract_exception_type(message),
        metadata={"normalized_message": normalize_exception(message)},
    )
