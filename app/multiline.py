from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from pathlib import Path

from app.log_reader import LogLine


class MultilineAggregator:
    def __init__(
        self,
        enabled: bool = True,
        start_pattern: str = r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}",
        max_lines: int = 200,
    ) -> None:
        self.enabled = enabled
        self.start_pattern = re.compile(start_pattern)
        self.max_lines = max(1, max_lines)

    def aggregate(self, lines: Iterable[LogLine]) -> Iterator[LogLine]:
        if not self.enabled:
            yield from lines
            return

        current_path: Path | None = None
        current_lines: list[str] = []
        current_byte_offset: int | None = None

        for item in lines:
            is_start = bool(self.start_pattern.match(item.line))
            path_changed = current_path is not None and item.path != current_path

            if current_lines and (is_start or path_changed):
                yield self._build_event(current_path, current_lines, current_byte_offset)
                current_lines = []
                current_byte_offset = None

            if not current_lines:
                current_path = item.path
                current_byte_offset = item.byte_offset

            current_lines.append(item.line)

            if len(current_lines) >= self.max_lines:
                yield self._build_event(current_path, current_lines, current_byte_offset)
                current_lines = []
                current_byte_offset = None

        if current_lines:
            yield self._build_event(current_path, current_lines, current_byte_offset)

    def _build_event(self, path: Path | None, lines: list[str], byte_offset: int | None) -> LogLine:
        if path is None:
            path = Path()
        return LogLine(path=path, line="\n".join(lines), byte_offset=byte_offset)
