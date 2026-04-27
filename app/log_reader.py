from __future__ import annotations

import json
import os
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from fnmatch import fnmatch
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any


@dataclass
class LogFileState:
    path: str
    offset: int
    size: int
    mtime: float
    inode: int | None
    updated_at: str


@dataclass
class LogLine:
    path: Path
    line: str
    line_no: int | None = None
    byte_offset: int | None = None


class LogReader:
    def __init__(
        self,
        log_dir: Path,
        offset_file: Path,
        include_patterns: list[str] | None = None,
        exclude_patterns: list[str] | None = None,
    ) -> None:
        self.log_dir = Path(log_dir).resolve()
        self.offset_file = Path(offset_file).resolve()
        self.include_patterns = include_patterns or ["*.log"]
        self.exclude_patterns = exclude_patterns or ["*.gz", "*.tmp", "*.zip"]

    def load_states(self) -> dict[str, LogFileState]:
        if not self.offset_file.exists():
            return {}

        with self.offset_file.open("r", encoding="utf-8") as fh:
            data = json.load(fh)

        if not isinstance(data, dict):
            return {}

        raw_files = data.get("files", data)
        if not isinstance(raw_files, dict):
            return {}

        states: dict[str, LogFileState] = {}
        for key, value in raw_files.items():
            if isinstance(value, int):
                states[str(key)] = LogFileState(
                    path=str(key),
                    offset=value,
                    size=0,
                    mtime=0.0,
                    inode=None,
                    updated_at="",
                )
                continue

            if isinstance(value, dict):
                states[str(key)] = LogFileState(
                    path=str(value.get("path", key)),
                    offset=int(value.get("offset", 0)),
                    size=int(value.get("size", 0)),
                    mtime=float(value.get("mtime", 0.0)),
                    inode=self._normalize_inode(value.get("inode")),
                    updated_at=str(value.get("updated_at", "")),
                )
        return states

    def load_offsets(self) -> dict[str, int]:
        return {path: state.offset for path, state in self.load_states().items()}

    def save_states(self, states: dict[str, LogFileState]) -> None:
        self.offset_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "files": {path: asdict(state) for path, state in sorted(states.items())},
        }

        tmp_path: str | None = None
        with NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=self.offset_file.parent,
            prefix=f".{self.offset_file.name}.",
            suffix=".tmp",
            delete=False,
        ) as fh:
            tmp_path = fh.name
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())

        os.replace(tmp_path, self.offset_file)

    def save_offsets(self, offsets: dict[str, int]) -> None:
        now = self._now()
        states = {
            path: LogFileState(
                path=path,
                offset=int(offset),
                size=0,
                mtime=0.0,
                inode=None,
                updated_at=now,
            )
            for path, offset in offsets.items()
        }
        self.save_states(states)

    def list_log_files(self) -> list[Path]:
        if not self.log_dir.exists():
            return []
        return sorted(path for path in self.log_dir.glob("**/*") if path.is_file() and self._should_include(path))

    def iter_log_lines(self) -> Iterator[LogLine]:
        states = self.load_states()
        new_states = dict(states)

        for path in self.list_log_files():
            key = str(path.resolve())
            stat = path.stat()
            current_state = self._state_from_stat(path, stat, 0)
            start = self._start_offset(states.get(key), current_state)

            with path.open("r", encoding="utf-8", errors="ignore") as fh:
                fh.seek(start)
                while True:
                    byte_offset = fh.tell()
                    line = fh.readline()
                    if not line:
                        break
                    if line.strip():
                        yield LogLine(path=path, line=line.rstrip("\n"), byte_offset=byte_offset)

                end_offset = fh.tell()

            latest_stat = path.stat()
            new_states[key] = self._state_from_stat(path, latest_stat, end_offset)

        self.save_states(new_states)

    def read_new_lines(self) -> list[tuple[Path, str]]:
        return [(item.path, item.line) for item in self.iter_log_lines()]

    def _should_include(self, path: Path) -> bool:
        rel_path = path.relative_to(self.log_dir).as_posix()
        name = path.name
        included = any(fnmatch(name, pattern) or fnmatch(rel_path, pattern) for pattern in self.include_patterns)
        excluded = any(fnmatch(name, pattern) or fnmatch(rel_path, pattern) for pattern in self.exclude_patterns)
        return included and not excluded

    def _start_offset(self, saved: LogFileState | None, current: LogFileState) -> int:
        if saved is None:
            return 0

        if saved.inode is not None and current.inode is not None and saved.inode != current.inode:
            return 0

        if current.size < saved.offset:
            return 0

        if (
            saved.updated_at
            and (saved.inode is None or current.inode is None)
            and current.size <= saved.offset
            and current.mtime != saved.mtime
        ):
            return 0

        return saved.offset

    def _state_from_stat(self, path: Path, stat: os.stat_result, offset: int) -> LogFileState:
        return LogFileState(
            path=str(path.resolve()),
            offset=offset,
            size=stat.st_size,
            mtime=stat.st_mtime,
            inode=self._normalize_inode(getattr(stat, "st_ino", None)),
            updated_at=self._now(),
        )

    def _normalize_inode(self, value: Any) -> int | None:
        if value in (None, ""):
            return None
        try:
            inode = int(value)
        except (TypeError, ValueError):
            return None
        return inode or None

    def _now(self) -> str:
        return datetime.now(UTC).isoformat()
