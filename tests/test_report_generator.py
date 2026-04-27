import tempfile
import unittest
from pathlib import Path

from app.analyzer import LogAnalyzer
from app.parser import parse_line
from app.report_generator import ReportGenerator
from app.rule_engine import AlertEvent


class ReportGeneratorTests(unittest.TestCase):
    def test_report_contains_required_sections(self) -> None:
        records = [
            parse_line(
                "2026-04-20 10:00:00 [ERROR] api.user - TimeoutError: upstream inventory request timed out after 3000ms"
            ),
            parse_line(
                "2026-04-20 10:00:01 [ERROR] core.inventory - TimeoutError: "
                "upstream inventory request timed out after 3001ms"
            ),
            parse_line("2026-04-20 10:00:02 [WARNING] worker - timeout while polling queue"),
        ]
        analysis = LogAnalyzer(["timeout"]).analyze(records)
        events = [
            AlertEvent(
                level="high",
                title="burst",
                reason="A concentrated error burst occurred.",
                evidence="dominant_group=TimeoutError",
                context={},
            )
        ]

        with tempfile.TemporaryDirectory() as tmp_dir:
            path = ReportGenerator(Path(tmp_dir)).generate(analysis, events)
            content = path.read_text(encoding="utf-8")

        self.assertIn("# Log Analysis Report", content)
        self.assertIn("## 1. Summary", content)
        self.assertIn("## 3. High Frequency Exception Groups", content)
        self.assertIn("## 6. Alerts", content)
        self.assertIn("## 7. Suggested Next Checks", content)


if __name__ == "__main__":
    unittest.main()
