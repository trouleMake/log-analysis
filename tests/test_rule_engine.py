import unittest

from app.analyzer import LogAnalyzer
from app.parser import parse_line
from app.rule_engine import RuleEngine


class RuleEngineTests(unittest.TestCase):
    def test_rule_engine_triggers_high_signal_rules(self) -> None:
        records = []
        for index in range(120):
            second = index % 60
            minute = index // 60
            timestamp = f"2026-04-20 10:0{minute}:{second:02d}"
            records.append(
                parse_line(
                    f"{timestamp} [ERROR] core.inventory - TimeoutError: "
                    f"upstream inventory request timed out after {3000 + index}ms"
                )
            )
        for index in range(10):
            timestamp = f"2026-04-20 10:02:{index:02d}"
            records.append(
                parse_line(
                    f"{timestamp} [CRITICAL] core.payment - StateConflictError: "
                    f"payment state version conflict on order {8000 + index}"
                )
            )

        analysis = LogAnalyzer(["timeout"]).analyze(records)
        rules = [
            {"name": "burst", "type": "time_window_burst", "min_error_count": 40, "min_error_ratio": 0.70},
            {
                "name": "repeated",
                "type": "exception_group",
                "min_count": 100,
                "min_sources": 1,
                "severity_hint": "medium",
            },
            {
                "name": "core",
                "type": "source_prefix_cluster",
                "prefixes": ["core."],
                "min_error_count": 100,
                "min_error_ratio": 0.80,
            },
            {"name": "critical", "type": "critical_burst", "min_count": 3, "window_seconds": 60},
        ]

        events = RuleEngine(rules).evaluate(analysis)

        self.assertEqual(len(events), 4)
        self.assertEqual(events[0].title, "burst")
        self.assertEqual(events[2].title, "core")


if __name__ == "__main__":
    unittest.main()
