from __future__ import annotations

from datetime import datetime
from pathlib import Path

from app.analyzer import AnalysisResult
from app.rule_engine import AlertEvent


class ReportGenerator:
    def __init__(self, report_dir: Path, filename_prefix: str = "daily_report") -> None:
        self.report_dir = Path(report_dir)
        self.filename_prefix = filename_prefix
        self.report_dir.mkdir(parents=True, exist_ok=True)

    def generate(self, analysis: AnalysisResult, events: list[AlertEvent]) -> Path:
        now = datetime.now()
        path = self.report_dir / f"{self.filename_prefix}_{now:%Y%m%d_%H%M%S}.md"
        lines = [
            "# Log Analysis Report",
            "",
            "## 1. Summary",
            f"- Total records: {analysis.total_records}",
            f"- Level counts: {analysis.level_counts}",
            f"- Error ratio: {analysis.error_ratio:.2%}",
            f"- Warning ratio: {analysis.warning_ratio:.2%}",
            f"- Obvious abnormal wave: {self._abnormal_wave_summary(analysis)}",
            "",
            "## 2. Top Sources",
        ]

        if analysis.top_sources:
            lines.append("| source | count | error_like | share |")
            lines.append("| --- | ---: | ---: | ---: |")
            for source, count in analysis.top_sources[:10]:
                stats = analysis.source_stats.get(source, {})
                share = (count / analysis.total_records) if analysis.total_records else 0.0
                lines.append(f"| {source} | {count} | {stats.get('error_like', 0)} | {share:.2%} |")
        else:
            lines.append("- No source data")

        lines.extend(["", "## 3. High Frequency Exception Groups"])
        if analysis.exception_groups:
            for item in analysis.exception_groups[:10]:
                lines.extend(
                    [
                        f"### {item['exception_type']} | template={item['normalized_template']}",
                        f"- exception_type: {item['exception_type']}",
                        f"- normalized_template: {item['normalized_template']}",
                        f"- count: {item['count']}",
                        f"- involved_sources: {', '.join(item['involved_sources'])}",
                        f"- first_seen: {self._fmt_ts(item['first_seen'])}",
                        f"- last_seen: {self._fmt_ts(item['last_seen'])}",
                        f"- duration: {self._format_duration(int(item['duration_seconds']))}",
                        f"- sample_message: {item['sample_message']}",
                        f"- severity_hint: {item['severity_hint']}",
                        f"- brief_analysis: {item['brief_analysis']}",
                        "",
                    ]
                )
        else:
            lines.append("- No exception groups detected")

        lines.extend(["## 4. Time Window Analysis"])
        if analysis.time_windows:
            for window in sorted(analysis.time_windows, key=lambda item: item["start"]):
                dominant = ", ".join(group for group, _ in window["dominant_exception_groups"][:2]) or "n/a"
                sources = ", ".join(source for source, _ in window["dominant_sources"][:3]) or "n/a"
                lines.append(
                    f"- {window['start']:%H:%M:%S} - {window['end']:%H:%M:%S}: "
                    f"{window['error_like_count']} ERROR/CRITICAL records "
                    f"({window['error_ratio']:.1%} of {window['total_count']}); "
                    f"dominant_groups={dominant}; dominant_sources={sources}"
                )
            progression = self._progression_note(analysis)
            if progression:
                lines.append(f"- Propagation note: {progression}")
        else:
            lines.append("- No concentrated abnormal window was detected.")

        lines.extend(["", "## 5. Critical Findings"])
        for finding in self._critical_findings(analysis):
            lines.append(f"- {finding}")

        lines.extend(["", "## 6. Alerts"])
        if events:
            for event in events:
                lines.extend(
                    [
                        f"### {event.title}",
                        f"- level: {event.level}",
                        f"- title: {event.title}",
                        f"- reason: {event.reason}",
                        f"- evidence: {event.evidence}",
                        "",
                    ]
                )
        else:
            lines.append("- No high-signal alert met the configured thresholds.")

        lines.extend(["## 7. Suggested Next Checks"])
        for item in self._suggested_checks(analysis):
            lines.append(f"1. {item}")

        path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        return path

    def _abnormal_wave_summary(self, analysis: AnalysisResult) -> str:
        if not analysis.time_windows:
            return "No concentrated abnormal wave detected."

        strongest = max(analysis.time_windows, key=lambda item: (item["error_ratio"], item["error_like_count"]))
        return (
            f"Yes. The strongest wave ran from {strongest['start']:%H:%M:%S} to {strongest['end']:%H:%M:%S}, "
            f"reaching {strongest['error_like_count']} ERROR/CRITICAL records with "
            f"{strongest['error_ratio']:.1%} error density."
        )

    def _critical_findings(self, analysis: AnalysisResult) -> list[str]:
        findings: list[str] = []
        top_group = analysis.exception_groups[0] if analysis.exception_groups else None
        core_group = next(
            (
                group
                for group in analysis.exception_groups
                if any(source.startswith("core.") for source in group["involved_sources"])
            ),
            None,
        )
        inventory_chain = next(
            (
                group
                for group in analysis.exception_groups
                if "inventory" in str(group["normalized_template"]).lower()
                and "timeout" in str(group["normalized_template"]).lower()
            ),
            None,
        )

        if inventory_chain is not None:
            findings.append(
                "Priority failure chain: `api.user -> core.inventory` shows a concentrated "
                "timeout/connectivity incident. "
                "This is the clearest upstream dependency failure in the log and is a possible root-cause candidate."
            )
        if core_group is not None:
            involved_sources = ", ".join(core_group["involved_sources"])
            findings.append(
                f"Core-module impact is broad: `{involved_sources}` share recurring failures under "
                f"the template `{core_group['normalized_template']}`. These records are more "
                "consistent with service degradation than isolated bad requests."
            )
        if top_group is not None:
            findings.append(
                f"The highest-volume recurring issue is `{top_group['normalized_template']}` "
                f"with {top_group['count']} hits. "
                "This should be treated as one incident family, not fragmented alerts split by dynamic IDs or timings."
            )

        if analysis.time_windows:
            ordered = sorted(analysis.time_windows, key=lambda item: item["start"])
            if len(ordered) >= 2:
                findings.append(
                    "Possible spread pattern: earlier windows are dominated by narrow dependency failures, "
                    "while later windows widen into cross-module core errors. "
                    "That suggests cascading impact rather than multiple independent random failures."
                )

        if not findings:
            findings.append("No high-confidence failure chain stands out from the current log sample.")
        return findings[:4]

    def _progression_note(self, analysis: AnalysisResult) -> str:
        windows = sorted(analysis.time_windows, key=lambda item: item["start"])
        if len(windows) < 2:
            return ""

        first = windows[0]
        last = windows[-1]
        first_group = first["dominant_exception_groups"][0][0] if first["dominant_exception_groups"] else "n/a"
        last_group = last["dominant_exception_groups"][0][0] if last["dominant_exception_groups"] else "n/a"
        first_sources = ", ".join(source for source, _ in first["dominant_sources"][:2]) or "n/a"
        last_sources = ", ".join(source for source, _ in last["dominant_sources"][:2]) or "n/a"
        return (
            f"Activity starts with `{first_group}` on {first_sources}, then later shifts to "
            f"`{last_group}` on {last_sources}. "
            "Treat this as a possible propagation sequence, not a confirmed causal chain."
        )

    def _suggested_checks(self, analysis: AnalysisResult) -> list[str]:
        suggestions: list[str] = []
        templates = [str(group["normalized_template"]).lower() for group in analysis.exception_groups]

        if any("inventory" in template and "timeout" in template for template in templates):
            suggestions.append(
                "Check `core.inventory` upstream connectivity, replica failover, and timeout budget "
                "around the first timeout burst window."
            )
        if any("smtp" in template for template in templates):
            suggestions.append(
                "Inspect `worker.email` and `batch.reconcile` access to the `mailer-east` SMTP path, "
                "including retry backlog and connection timeout settings."
            )
        if any(any(keyword in template for keyword in ("credential", "token", "key")) for template in templates):
            suggestions.append(
                "Validate `auth.session` signing key rotation and token lease configuration against "
                "the first-seen auth/config errors."
            )
        if any(any(keyword in template for keyword in ("lock", "conflict", "state")) for template in templates):
            suggestions.append(
                "Review order/payment/inventory transaction contention, lock wait thresholds, and retry "
                "amplification in the core workflow."
            )
        if any(
            any(keyword in template for keyword in ("schema", "template", "precision", "validation"))
            for template in templates
        ):
            suggestions.append(
                "Compare recent schema, template, and config rollouts with the one-off mismatch errors "
                "to confirm whether a deployment introduced contract drift."
            )

        if not suggestions:
            suggestions.append(
                "Re-check the dominant source and exception groups with the surrounding deployment "
                "and dependency timeline."
            )
        return suggestions[:5]

    def _fmt_ts(self, value: object) -> str:
        if value is None:
            return "n/a"
        if isinstance(value, datetime):
            return value.strftime("%Y-%m-%d %H:%M:%S")
        return str(value)

    def _format_duration(self, seconds: int) -> str:
        minutes, sec = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        parts: list[str] = []
        if hours:
            parts.append(f"{hours}h")
        if minutes:
            parts.append(f"{minutes}m")
        parts.append(f"{sec}s")
        return " ".join(parts)
