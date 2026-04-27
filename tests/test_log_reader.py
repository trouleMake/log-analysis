from __future__ import annotations

import json
from pathlib import Path

from app.log_reader import LogReader


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_log_reader_first_read_reads_all_content(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    offset_file = tmp_path / "offsets.json"
    _write(log_dir / "app.log", "one\ntwo\n")

    lines = LogReader(log_dir, offset_file).read_new_lines()

    assert [line for _, line in lines] == ["one", "two"]


def test_log_reader_second_read_reads_only_new_content(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    offset_file = tmp_path / "offsets.json"
    path = log_dir / "app.log"
    _write(path, "one\n")
    reader = LogReader(log_dir, offset_file)
    assert [line for _, line in reader.read_new_lines()] == ["one"]

    with path.open("a", encoding="utf-8") as fh:
        fh.write("two\n")

    assert [line for _, line in reader.read_new_lines()] == ["two"]


def test_log_reader_truncation_restarts_from_zero(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    offset_file = tmp_path / "offsets.json"
    path = log_dir / "app.log"
    _write(path, "one\ntwo\n")
    reader = LogReader(log_dir, offset_file)
    assert len(reader.read_new_lines()) == 2

    _write(path, "new\n")

    assert [line for _, line in reader.read_new_lines()] == ["new"]


def test_log_reader_inode_change_restarts_from_zero(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    offset_file = tmp_path / "offsets.json"
    path = log_dir / "app.log"
    _write(path, "old\n")
    reader = LogReader(log_dir, offset_file)
    assert [line for _, line in reader.read_new_lines()] == ["old"]

    path.unlink()
    _write(path, "new\n")

    assert [line for _, line in reader.read_new_lines()] == ["new"]


def test_log_reader_offset_file_is_json_after_atomic_write(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    offset_file = tmp_path / "offsets.json"
    _write(log_dir / "app.log", "one\n")

    LogReader(log_dir, offset_file).read_new_lines()

    payload = json.loads(offset_file.read_text(encoding="utf-8"))
    assert payload["version"] == 1
    assert "files" in payload


def test_log_reader_include_and_exclude_patterns(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    offset_file = tmp_path / "offsets.json"
    _write(log_dir / "app.log", "app\n")
    _write(log_dir / "nested" / "worker.log", "worker\n")
    _write(log_dir / "notes.txt", "notes\n")
    _write(log_dir / "archived.log.gz", "archived\n")
    _write(log_dir / "scratch.tmp", "scratch\n")

    lines = LogReader(
        log_dir,
        offset_file,
        include_patterns=["*.log"],
        exclude_patterns=["*.gz", "*.tmp", "*.zip"],
    ).read_new_lines()

    assert [line for _, line in lines] == ["app", "worker"]
