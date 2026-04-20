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
            f"# Log Analysis Report ({now:%Y-%m-%d %H:%M:%S})",
            "",
            f"- Total records: {analysis.total_records}",
            f"- Level counts: {analysis.level_counts}",
            f"- Keyword hits: {analysis.keyword_hits}",
            "",
            "## Top Sources",
        ]

        if analysis.top_sources:
            for source, count in analysis.top_sources:
                lines.append(f"- {source}: {count}")
        else:
            lines.append("- No source data")

        lines.extend(["", "## High Frequency Exceptions"])
        if analysis.exception_groups:
            for item in analysis.exception_groups[:10]:
                lines.append(
                    f"- {item['exception_type']} x{item['count']} | "
                    f"sources={', '.join(item['sources'])} | sample={item['sample_message']}"
                )
        else:
            lines.append("- No exceptions detected")

        lines.extend(["", "## Alerts"])
        if events:
            for event in events:
                lines.append(f"- [{event.severity}] {event.rule_name}: {event.message}")
        else:
            lines.append("- No alerts triggered")

        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path
