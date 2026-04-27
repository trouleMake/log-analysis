from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.analyzer import AnalysisResult


@dataclass
class AlertEvent:
    level: str
    title: str
    reason: str
    evidence: str
    context: dict[str, Any]

    @property
    def severity(self) -> str:
        return self.level

    @property
    def rule_name(self) -> str:
        return self.title

    @property
    def message(self) -> str:
        return self.reason


class RuleEngine:
    def __init__(self, rules: list[dict[str, Any]]) -> None:
        self.rules = rules

    def evaluate(self, analysis: AnalysisResult) -> list[AlertEvent]:
        events: list[AlertEvent] = []
        for rule in self.rules:
            rule_type = rule.get("type")
            if rule_type == "time_window_burst":
                event = self._check_time_window_burst(rule, analysis)
            elif rule_type == "exception_group":
                event = self._check_exception_group(rule, analysis)
            elif rule_type == "source_prefix_cluster":
                event = self._check_source_prefix_cluster(rule, analysis)
            elif rule_type == "critical_burst":
                event = self._check_critical_burst(rule, analysis)
            else:
                event = None

            if event is not None:
                events.append(event)
        return events

    def _check_time_window_burst(self, rule: dict[str, Any], analysis: AnalysisResult) -> AlertEvent | None:
        min_error_count = int(rule.get("min_error_count", 20))
        min_error_ratio = float(rule.get("min_error_ratio", 0.4))
        max_duration_seconds = int(rule.get("max_duration_seconds", 900))

        match = next(
            (
                window
                for window in analysis.time_windows
                if int(window["error_like_count"]) >= min_error_count
                and float(window["error_ratio"]) >= min_error_ratio
                and int(window["duration_seconds"]) <= max_duration_seconds
            ),
            None,
        )
        if match is None:
            return None

        dominant = match["dominant_exception_groups"][0][0] if match["dominant_exception_groups"] else "n/a"
        sources = ", ".join(source for source, _ in match["dominant_sources"][:3]) or "n/a"
        return AlertEvent(
            level=str(rule.get("severity", "high")),
            title=str(rule.get("name", "concentrated error burst")),
            reason=(
                f"A concentrated error burst occurred from {match['start']:%H:%M:%S} to {match['end']:%H:%M:%S} "
                f"with {match['error_like_count']} ERROR/CRITICAL records "
                f"({float(match['error_ratio']):.1%} of {match['total_count']} records)."
            ),
            evidence=f"dominant_group={dominant}; dominant_sources={sources}",
            context=match,
        )

    def _check_exception_group(self, rule: dict[str, Any], analysis: AnalysisResult) -> AlertEvent | None:
        min_count = int(rule.get("min_count", 50))
        min_sources = int(rule.get("min_sources", 1))
        severity_filter = str(rule.get("severity_hint", "medium")).lower()
        severity_rank = {"low": 0, "medium": 1, "high": 2}

        match = next(
            (
                group
                for group in analysis.exception_groups
                if int(group["count"]) >= min_count
                and len(group["involved_sources"]) >= min_sources
                and severity_rank[str(group["severity_hint"])] >= severity_rank[severity_filter]
            ),
            None,
        )
        if match is None:
            return None

        return AlertEvent(
            level=str(rule.get("severity", "high")),
            title=str(rule.get("name", "high-impact repeated exception")),
            reason=(
                f"{match['exception_type']} repeated {match['count']} times across "
                f"{len(match['involved_sources'])} source(s), so this is a recurring incident "
                "rather than fragmented one-off noise."
            ),
            evidence=(
                f"template={match['normalized_template']}; first_seen={self._fmt_ts(match['first_seen'])}; "
                f"last_seen={self._fmt_ts(match['last_seen'])}; sources={', '.join(match['involved_sources'])}"
            ),
            context=match,
        )

    def _check_source_prefix_cluster(self, rule: dict[str, Any], analysis: AnalysisResult) -> AlertEvent | None:
        prefixes = tuple(rule.get("prefixes", []))
        if not prefixes:
            return None

        matched_records = [
            record
            for record in analysis.records
            if record.source.startswith(prefixes) and record.level in {"ERROR", "CRITICAL"}
        ]
        if not matched_records:
            return None

        total_records = [record for record in analysis.records if record.source.startswith(prefixes)]
        error_like_count = len(matched_records)
        total_count = len(total_records)
        error_ratio = (error_like_count / total_count) if total_count else 0.0
        min_error_count = int(rule.get("min_error_count", 100))
        min_error_ratio = float(rule.get("min_error_ratio", 0.4))
        if error_like_count < min_error_count or error_ratio < min_error_ratio:
            return None

        sources = sorted({record.source for record in matched_records})
        start = min((record.timestamp for record in matched_records if record.timestamp is not None), default=None)
        end = max((record.timestamp for record in matched_records if record.timestamp is not None), default=None)
        return AlertEvent(
            level=str(rule.get("severity", "high")),
            title=str(rule.get("name", "core module degradation")),
            reason=(
                f"Sources with prefixes {', '.join(prefixes)} produced {error_like_count} ERROR/CRITICAL records "
                f"with {error_ratio:.1%} failure ratio, which indicates concentrated degradation on critical modules."
            ),
            evidence=(
                f"sources={', '.join(sources)}; first_seen={self._fmt_ts(start)}; " f"last_seen={self._fmt_ts(end)}"
            ),
            context={"sources": sources, "count": error_like_count, "ratio": error_ratio, "start": start, "end": end},
        )

    def _check_critical_burst(self, rule: dict[str, Any], analysis: AnalysisResult) -> AlertEvent | None:
        min_count = int(rule.get("min_count", 2))
        window_seconds = int(rule.get("window_seconds", 60))

        critical_records = [
            record for record in analysis.records if record.level == "CRITICAL" and record.timestamp is not None
        ]
        if len(critical_records) < min_count:
            return None

        best_group: list[Any] = []
        for index, record in enumerate(critical_records):
            window_end = record.timestamp
            group = [
                item
                for item in critical_records[index:]
                if (item.timestamp - window_end).total_seconds() <= window_seconds
            ]
            if len(group) > len(best_group):
                best_group = group

        if len(best_group) < min_count:
            return None

        exception_types = sorted({item.exception_type or "UnknownException" for item in best_group})
        sources = sorted({item.source for item in best_group})
        return AlertEvent(
            level=str(rule.get("severity", "high")),
            title=str(rule.get("name", "critical error cluster")),
            reason=(
                f"{len(best_group)} CRITICAL events landed within {window_seconds}s, "
                "which is too concentrated to treat as background noise."
            ),
            evidence=(
                f"time_range={best_group[0].timestamp:%H:%M:%S}-{best_group[-1].timestamp:%H:%M:%S}; "
                f"exception_types={', '.join(exception_types)}; sources={', '.join(sources)}"
            ),
            context={"records": best_group},
        )

    def _fmt_ts(self, value: Any) -> str:
        if value is None:
            return "n/a"
        return value.strftime("%Y-%m-%d %H:%M:%S")
