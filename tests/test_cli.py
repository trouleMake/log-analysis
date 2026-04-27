from __future__ import annotations

from pathlib import Path

from app.cli import main


def test_cli_scan_runs_with_config(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    report_dir = tmp_path / "reports"
    offset_file = tmp_path / "offsets.json"
    config_file = tmp_path / "app.yaml"
    rules_file = tmp_path / "rules.yaml"

    log_dir.mkdir()
    (log_dir / "app.log").write_text(
        "2026-04-27 10:20:11 [ERROR] service - ValueError: invalid user\n",
        encoding="utf-8",
    )
    config_file.write_text(
        "\n".join(
            [
                f"log_dir: {log_dir.as_posix()}",
                f"report_dir: {report_dir.as_posix()}",
                f"offset_file: {offset_file.as_posix()}",
                "report_filename_prefix: test_report",
                "include_patterns:",
                '  - "*.log"',
                "exclude_patterns:",
                '  - "*.gz"',
                '  - "*.tmp"',
                '  - "*.zip"',
                "multiline:",
                "  enabled: true",
                "  start_pattern: '^\\d{4}-\\d{2}-\\d{2}[ T]\\d{2}:\\d{2}:\\d{2}'",
                "  max_lines: 200",
                "keywords:",
                "  - error",
                "smtp:",
                '  host: ""',
                "webhook:",
                "  enabled: false",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    rules_file.write_text("rules: []\n", encoding="utf-8")

    exit_code = main(["scan", "--config", config_file.as_posix(), "--rules", rules_file.as_posix()])

    assert exit_code == 0
    assert offset_file.exists()
    assert list(report_dir.glob("test_report_*.md"))
