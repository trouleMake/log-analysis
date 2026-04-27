from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.parser import LogRecord

ERROR_LEVELS = {"ERROR", "CRITICAL"}


@dataclass
class AnalysisResult:
    total_records: int
    keyword_hits: dict[str, int]
    level_counts: dict[str, int]
    error_ratio: float
    warning_ratio: float
    exception_groups: list[dict[str, object]]
    top_sources: list[tuple[str, int]]
    source_stats: dict[str, dict[str, int]]
    time_windows: list[dict[str, object]]
    records: list[LogRecord]


class LogAnalyzer:
    def __init__(self, keywords: list[str] | None = None) -> None:
        self.keywords = [keyword.lower() for keyword in (keywords or [])]

    def analyze(self, records: list[LogRecord]) -> AnalysisResult:
        keyword_hits = Counter()
        level_counts = Counter()
        source_counts = Counter()
        source_stats: dict[str, Counter[str]] = defaultdict(Counter)
        grouped_messages: dict[str, list[LogRecord]] = defaultdict(list)

        for record in records:
            level_counts[record.level] += 1
            source_counts[record.source] += 1
            source_stats[record.source]["total"] += 1

            if record.level in ERROR_LEVELS:
                source_stats[record.source]["error_like"] += 1
            if record.level == "CRITICAL":
                source_stats[record.source]["critical"] += 1
            if record.level == "WARNING":
                source_stats[record.source]["warning"] += 1

            text = f"{record.level} {record.message}".lower()
            for keyword in self.keywords:
                if keyword in text:
                    keyword_hits[keyword] += 1

            if record.exception_type:
                grouped_messages[record.metadata["normalized_message"]].append(record)

        exception_groups = [
            self._build_exception_group(signature, group) for signature, group in grouped_messages.items()
        ]
        exception_groups.sort(key=self._exception_sort_key, reverse=True)

        error_like_count = sum(level_counts[level] for level in ERROR_LEVELS)
        warning_count = level_counts.get("WARNING", 0)
        total_records = len(records)

        return AnalysisResult(
            total_records=total_records,
            keyword_hits=dict(keyword_hits),
            level_counts=dict(level_counts),
            error_ratio=(error_like_count / total_records) if total_records else 0.0,
            warning_ratio=(warning_count / total_records) if total_records else 0.0,
            exception_groups=exception_groups,
            top_sources=source_counts.most_common(10),
            source_stats={source: dict(stats) for source, stats in source_stats.items()},
            time_windows=self._build_time_windows(records),
            records=records,
        )

    def _build_exception_group(self, signature: str, group: list[LogRecord]) -> dict[str, object]:
        timestamps = sorted(item.timestamp for item in group if item.timestamp is not None)
        first_seen = timestamps[0] if timestamps else None
        last_seen = timestamps[-1] if timestamps else None
        duration_seconds = int((last_seen - first_seen).total_seconds()) if first_seen and last_seen else 0
        involved_sources = sorted({item.source for item in group})
        critical_count = sum(1 for item in group if item.level == "CRITICAL")
        error_count = sum(1 for item in group if item.level == "ERROR")

        return {
            "exception_type": group[0].exception_type or "UnknownException",
            "normalized_template": signature,
            "count": len(group),
            "involved_sources": involved_sources,
            "sources": involved_sources,
            "first_seen": first_seen,
            "last_seen": last_seen,
            "duration_seconds": duration_seconds,
            "sample_message": group[0].message,
            "severity_hint": self._severity_hint(group, critical_count),
            "brief_analysis": self._brief_analysis(
                group[0].exception_type or "", signature, involved_sources, len(group)
            ),
            "critical_count": critical_count,
            "error_count": error_count,
        }

    def _severity_hint(self, group: list[LogRecord], critical_count: int) -> str:
        count = len(group)
        sources = {item.source for item in group}
        core_sources = [source for source in sources if source.startswith("core.")]

        if critical_count > 0 or count >= 100 or (len(sources) >= 3 and core_sources):
            return "high"
        if count >= 20 or len(sources) >= 2:
            return "medium"
        return "low"

    def _brief_analysis(self, exception_type: str, signature: str, sources: list[str], count: int) -> str:
        lower_signature = signature.lower()
        if "timeout" in lower_signature or "connection" in lower_signature or "reset" in lower_signature:
            return (
                "Repeated timeout/connectivity failures indicate a dependency or network path problem "
                "rather than isolated request noise."
            )
        if any(keyword in lower_signature for keyword in ("lock", "conflict", "state")):
            return (
                "This pattern suggests contention or state drift inside a transactional workflow "
                "and can amplify downstream retries."
            )
        if any(keyword in lower_signature for keyword in ("credential", "token", "key", "auth")):
            return (
                "This looks like an auth/configuration issue and should be validated against recent "
                "credential or key rotation changes."
            )
        if any(keyword in lower_signature for keyword in ("schema", "template", "precision", "validation")):
            return "This is consistent with a release/config contract mismatch, not random runtime variance."
        if count >= 20 and len(sources) >= 2:
            return (
                "The same exception template appears across multiple modules, so it should be treated "
                "as one recurring issue."
            )
        return (
            f"{exception_type} is repeating and should be analyzed as a single template-driven failure "
            "instead of fragmented one-off messages."
        )

    def _exception_sort_key(self, item: dict[str, object]) -> tuple[int, int, int]:
        severity_rank = {"high": 2, "medium": 1, "low": 0}[str(item["severity_hint"])]
        source_count = len(item["involved_sources"])
        return (severity_rank, int(item["count"]), source_count)

    def _build_time_windows(self, records: list[LogRecord]) -> list[dict[str, object]]:
        timestamped_records = [record for record in records if record.timestamp is not None]
        if not timestamped_records:
            return []

        bucket_records: dict[datetime, list[LogRecord]] = defaultdict(list)
        for record in timestamped_records:
            bucket = record.timestamp.replace(second=0, microsecond=0)
            bucket_records[bucket].append(record)

        ordered_buckets = sorted(bucket_records)
        bucket_summaries = [self._summarize_bucket(bucket, bucket_records[bucket]) for bucket in ordered_buckets]
        candidates = [item for item in bucket_summaries if self._is_candidate_bucket(item)]

        if not candidates:
            return []

        windows: list[dict[str, object]] = []
        current: list[dict[str, object]] = [candidates[0]]
        for item in candidates[1:]:
            previous = current[-1]
            if item["bucket"] - previous["bucket"] <= timedelta(minutes=1):
                current.append(item)
            else:
                windows.append(self._merge_window(current))
                current = [item]
        windows.append(self._merge_window(current))
        windows.sort(key=lambda item: (int(item["error_like_count"]), float(item["error_ratio"])), reverse=True)
        return windows[:5]

    def _summarize_bucket(self, bucket: datetime, records: list[LogRecord]) -> dict[str, object]:
        exception_counter = Counter(
            record.metadata["normalized_message"] for record in records if record.exception_type
        )
        source_counter = Counter(record.source for record in records if record.level in ERROR_LEVELS)
        error_like_count = sum(1 for record in records if record.level in ERROR_LEVELS)
        critical_count = sum(1 for record in records if record.level == "CRITICAL")

        return {
            "bucket": bucket,
            "records": records,
            "total_count": len(records),
            "error_like_count": error_like_count,
            "critical_count": critical_count,
            "error_ratio": (error_like_count / len(records)) if records else 0.0,
            "distinct_exception_groups": len(exception_counter),
            "top_exception_groups": exception_counter.most_common(3),
            "top_sources": source_counter.most_common(3),
        }

    def _is_candidate_bucket(self, bucket_summary: dict[str, object]) -> bool:
        error_like_count = int(bucket_summary["error_like_count"])
        total_count = int(bucket_summary["total_count"])
        error_ratio = float(bucket_summary["error_ratio"])
        critical_count = int(bucket_summary["critical_count"])
        distinct_groups = int(bucket_summary["distinct_exception_groups"])

        if total_count == 0:
            return False
        if error_like_count >= 20 and error_ratio >= 0.35:
            return True
        if critical_count >= 2:
            return True
        if error_like_count >= 5 and distinct_groups >= 3:
            return True
        return False

    def _merge_window(self, bucket_summaries: list[dict[str, object]]) -> dict[str, object]:
        records = [record for item in bucket_summaries for record in item["records"]]
        exception_counter = Counter(
            record.metadata["normalized_message"] for record in records if record.exception_type
        )
        source_counter = Counter(record.source for record in records if record.level in ERROR_LEVELS)
        start = min(record.timestamp for record in records if record.timestamp is not None)
        end = max(record.timestamp for record in records if record.timestamp is not None)
        total_count = len(records)
        error_like_count = sum(1 for record in records if record.level in ERROR_LEVELS)
        critical_count = sum(1 for record in records if record.level == "CRITICAL")

        return {
            "start": start,
            "end": end,
            "duration_seconds": int((end - start).total_seconds()),
            "total_count": total_count,
            "error_like_count": error_like_count,
            "critical_count": critical_count,
            "error_ratio": (error_like_count / total_count) if total_count else 0.0,
            "dominant_exception_groups": exception_counter.most_common(3),
            "dominant_sources": source_counter.most_common(5),
            "records": records,
        }
