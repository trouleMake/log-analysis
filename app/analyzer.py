from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from app.parser import LogRecord


@dataclass
class AnalysisResult:
    total_records: int
    keyword_hits: dict[str, int]
    level_counts: dict[str, int]
    exception_groups: list[dict[str, object]]
    top_sources: list[tuple[str, int]]
    records: list[LogRecord]


class LogAnalyzer:
    def __init__(self, keywords: list[str] | None = None) -> None:
        self.keywords = [keyword.lower() for keyword in (keywords or [])]

    def analyze(self, records: list[LogRecord]) -> AnalysisResult:
        keyword_hits = Counter()
        level_counts = Counter()
        source_counts = Counter()
        grouped_messages: dict[str, list[LogRecord]] = defaultdict(list)

        for record in records:
            level_counts[record.level] += 1
            source_counts[record.source] += 1

            text = f"{record.level} {record.message}".lower()
            for keyword in self.keywords:
                if keyword in text:
                    keyword_hits[keyword] += 1

            if record.exception_type:
                grouped_messages[record.metadata["normalized_message"]].append(record)

        exception_groups = [
            {
                "signature": signature,
                "count": len(group),
                "exception_type": group[0].exception_type,
                "sample_message": group[0].message,
                "sources": sorted({item.source for item in group}),
            }
            for signature, group in grouped_messages.items()
        ]
        exception_groups.sort(key=lambda item: item["count"], reverse=True)

        return AnalysisResult(
            total_records=len(records),
            keyword_hits=dict(keyword_hits),
            level_counts=dict(level_counts),
            exception_groups=exception_groups,
            top_sources=source_counts.most_common(5),
            records=records,
        )
