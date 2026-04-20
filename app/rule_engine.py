from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.analyzer import AnalysisResult


@dataclass
class AlertEvent:
    rule_name: str
    severity: str
    message: str
    context: dict[str, Any]


class RuleEngine:
    def __init__(self, rules: list[dict[str, Any]]) -> None:
        self.rules = rules

    def evaluate(self, analysis: AnalysisResult) -> list[AlertEvent]:
        events: list[AlertEvent] = []
        for rule in self.rules:
            rule_type = rule.get("type")
            if rule_type == "level_threshold":
                event = self._check_level_threshold(rule, analysis)
            elif rule_type == "keyword_threshold":
                event = self._check_keyword_threshold(rule, analysis)
            elif rule_type == "exception_frequency":
                event = self._check_exception_frequency(rule, analysis)
            elif rule_type == "total_records_threshold":
                event = self._check_total_records(rule, analysis)
            else:
                event = None

            if event is not None:
                events.append(event)
        return events

    def _check_level_threshold(
        self, rule: dict[str, Any], analysis: AnalysisResult
    ) -> AlertEvent | None:
        level = str(rule.get("level", "ERROR")).upper()
        threshold = int(rule.get("threshold", 1))
        count = analysis.level_counts.get(level, 0)
        if count >= threshold:
            return AlertEvent(
                rule_name=rule.get("name", f"{level} threshold"),
                severity=rule.get("severity", "high"),
                message=f"{level} count reached {count}, threshold={threshold}",
                context={"level": level, "count": count, "threshold": threshold},
            )
        return None

    def _check_keyword_threshold(
        self, rule: dict[str, Any], analysis: AnalysisResult
    ) -> AlertEvent | None:
        keyword = str(rule.get("keyword", "")).lower()
        threshold = int(rule.get("threshold", 1))
        count = analysis.keyword_hits.get(keyword, 0)
        if keyword and count >= threshold:
            return AlertEvent(
                rule_name=rule.get("name", f"keyword {keyword}"),
                severity=rule.get("severity", "medium"),
                message=f"Keyword '{keyword}' hit {count} times, threshold={threshold}",
                context={"keyword": keyword, "count": count, "threshold": threshold},
            )
        return None

    def _check_exception_frequency(
        self, rule: dict[str, Any], analysis: AnalysisResult
    ) -> AlertEvent | None:
        threshold = int(rule.get("threshold", 1))
        group = next((item for item in analysis.exception_groups if item["count"] >= threshold), None)
        if group:
            return AlertEvent(
                rule_name=rule.get("name", "exception frequency"),
                severity=rule.get("severity", "high"),
                message=(
                    f"Exception {group['exception_type']} occurred {group['count']} times, "
                    f"threshold={threshold}"
                ),
                context=group,
            )
        return None

    def _check_total_records(
        self, rule: dict[str, Any], analysis: AnalysisResult
    ) -> AlertEvent | None:
        threshold = int(rule.get("threshold", 1))
        if analysis.total_records >= threshold:
            return AlertEvent(
                rule_name=rule.get("name", "traffic spike"),
                severity=rule.get("severity", "low"),
                message=f"Processed {analysis.total_records} records, threshold={threshold}",
                context={"count": analysis.total_records, "threshold": threshold},
            )
        return None
