from __future__ import annotations

import json
from pathlib import Path


class LogReader:
    def __init__(self, log_dir: Path, offset_file: Path) -> None:
        self.log_dir = Path(log_dir)
        self.offset_file = Path(offset_file)

    def load_offsets(self) -> dict[str, int]:
        if not self.offset_file.exists():
            return {}
        with self.offset_file.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        return {str(k): int(v) for k, v in data.items()}

    def save_offsets(self, offsets: dict[str, int]) -> None:
        with self.offset_file.open("w", encoding="utf-8") as fh:
            json.dump(offsets, fh, ensure_ascii=False, indent=2)

    def list_log_files(self) -> list[Path]:
        return sorted(path for path in self.log_dir.glob("**/*") if path.is_file())

    def read_new_lines(self) -> list[tuple[Path, str]]:
        offsets = self.load_offsets()
        new_offsets = dict(offsets)
        collected: list[tuple[Path, str]] = []

        for path in self.list_log_files():
            key = str(path.resolve())
            start = offsets.get(key, 0)
            size = path.stat().st_size

            if start > size:
                start = 0

            with path.open("r", encoding="utf-8", errors="ignore") as fh:
                fh.seek(start)
                for line in fh:
                    if line.strip():
                        collected.append((path, line.rstrip("\n")))
                new_offsets[key] = fh.tell()

        self.save_offsets(new_offsets)
        return collected
