# Log Alert System

Log Alert System is a lightweight Python tool for incremental log analysis and alerting. It reads application logs,
parses structured records, groups common exceptions, generates Markdown reports, and can send alerts through SMTP or a
webhook when configured rules are matched.

The current scope is intentionally small: local file scanning, parsing, analysis, reports, and alerts. It does not
include a Web UI, Prometheus integration, database storage, rule DSL, or template clustering service.

## Install

```bash
python -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev]"
```

Runtime-only install:

```bash
pip install -e .
```

## Run

Use the CLI entry point:

```bash
log-analysis scan --config config/app.yaml
```

The legacy module command still works:

```bash
python -m app.main
```

## Configuration

Application configuration lives in `config/app.yaml`.

```yaml
log_dir: data/logs
report_dir: data/reports
offset_file: data/read_offsets.json
report_filename_prefix: daily_report
include_patterns:
  - "*.log"
exclude_patterns:
  - "*.gz"
  - "*.tmp"
  - "*.zip"

multiline:
  enabled: true
  start_pattern: '^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}'
  max_lines: 200

keywords:
  - error
  - exception
  - timeout
```

Rules are configured in `config/rules.yaml`.

## Multiline Logs

`MultilineAggregator` sits between `LogReader` and the parser:

```text
LogReader -> MultilineAggregator -> Parser -> Analyzer -> Report / Alert
```

When `multiline.enabled` is true, a line matching `start_pattern` starts a new log event. Lines that do not match are
appended to the current event. This keeps Java, Python, and Spring Boot stack traces together as one parsed record.

`max_lines` forces a flush when a single event grows too large, preventing an unbounded stack trace from staying in
memory.

Set `multiline.enabled: false` to keep the old behavior where each physical line is parsed as one log record.

## Offset State

Offsets are stored as JSON at `offset_file`, defaulting to `data/read_offsets.json`. Each tracked file stores:

- `path`
- `offset`
- `size`
- `mtime`
- `inode` when supported by the platform
- `updated_at`

The reader handles normal append-only reads, truncation, and same-path rotation. If the file shrinks below the saved
offset, or the inode changes, reading restarts from byte `0`. Offset writes are atomic: a temporary file is written,
flushed, fsynced, and then replaced into place.

## Test And Quality

```bash
pytest
ruff check .
black --check .
```

Useful end-to-end command:

```bash
log-analysis scan --config config/app.yaml
```
