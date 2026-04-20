import unittest

from app.analyzer import LogAnalyzer
from app.parser import parse_line
from app.rule_engine import RuleEngine


class RuleEngineTests(unittest.TestCase):
    def test_rule_engine_triggers_multiple_rules(self) -> None:
        records = [
            parse_line("2026-04-20 10:00:00 [ERROR] auth - TimeoutError: call failed 100"),
            parse_line("2026-04-20 10:00:01 [ERROR] auth - TimeoutError: call failed 200"),
            parse_line("2026-04-20 10:00:02 [INFO] worker - timeout while polling queue"),
        ]
        analysis = LogAnalyzer(["timeout"]).analyze(records)
        rules = [
            {"name": "too many errors", "type": "level_threshold", "level": "ERROR", "threshold": 2},
            {"name": "timeout keyword", "type": "keyword_threshold", "keyword": "timeout", "threshold": 3},
            {"name": "repeated exception", "type": "exception_frequency", "threshold": 2},
        ]

        events = RuleEngine(rules).evaluate(analysis)

        self.assertEqual(len(events), 3)
        self.assertEqual(events[0].rule_name, "too many errors")


if __name__ == "__main__":
    unittest.main()
