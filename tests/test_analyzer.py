import unittest

from app.analyzer import LogAnalyzer
from app.parser import parse_line


class AnalyzerTests(unittest.TestCase):
    def test_analyzer_counts_levels_keywords_and_exceptions(self) -> None:
        records = [
            parse_line("2026-04-20 10:00:00 [ERROR] auth - ValueError: bad token 100"),
            parse_line("2026-04-20 10:00:01 [ERROR] auth - ValueError: bad token 200"),
            parse_line("2026-04-20 10:00:02 [INFO] worker - timeout while polling queue"),
        ]

        analysis = LogAnalyzer(["timeout", "token"]).analyze(records)

        self.assertEqual(analysis.total_records, 3)
        self.assertEqual(analysis.level_counts["ERROR"], 2)
        self.assertEqual(analysis.keyword_hits["timeout"], 1)
        self.assertEqual(analysis.keyword_hits["token"], 2)
        self.assertEqual(analysis.exception_groups[0]["count"], 2)

    def test_analyzer_tracks_top_sources(self) -> None:
        records = [
            parse_line("2026-04-20 10:00:00 [INFO] api - ok"),
            parse_line("2026-04-20 10:00:01 [INFO] api - ok"),
            parse_line("2026-04-20 10:00:02 [INFO] worker - ok"),
        ]

        analysis = LogAnalyzer([]).analyze(records)
        self.assertEqual(analysis.top_sources[0], ("api", 2))


if __name__ == "__main__":
    unittest.main()
