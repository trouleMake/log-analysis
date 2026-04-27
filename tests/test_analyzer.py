import unittest

from app.analyzer import LogAnalyzer
from app.parser import parse_line


class AnalyzerTests(unittest.TestCase):
    def test_analyzer_counts_levels_keywords_and_exception_templates(self) -> None:
        records = [
            parse_line(
                "2026-04-20 10:00:00 [ERROR] auth - TimeoutError: upstream inventory request timed out after 3000ms"
            ),
            parse_line(
                "2026-04-20 10:00:01 [ERROR] auth - TimeoutError: upstream inventory request timed out after 3001ms"
            ),
            parse_line("2026-04-20 10:00:02 [INFO] worker - timeout while polling queue"),
        ]

        analysis = LogAnalyzer(["timeout", "token"]).analyze(records)

        self.assertEqual(analysis.total_records, 3)
        self.assertEqual(analysis.level_counts["ERROR"], 2)
        self.assertEqual(analysis.keyword_hits["timeout"], 3)
        self.assertEqual(analysis.keyword_hits.get("token", 0), 0)
        self.assertEqual(analysis.exception_groups[0]["count"], 2)
        self.assertEqual(
            analysis.exception_groups[0]["normalized_template"],
            "TimeoutError: upstream inventory request timed out after <N>ms",
        )

    def test_analyzer_tracks_top_sources(self) -> None:
        records = [
            parse_line("2026-04-20 10:00:00 [INFO] api - ok"),
            parse_line("2026-04-20 10:00:01 [INFO] api - ok"),
            parse_line("2026-04-20 10:00:02 [INFO] worker - ok"),
        ]

        analysis = LogAnalyzer([]).analyze(records)
        self.assertEqual(analysis.top_sources[0], ("api", 2))

    def test_analyzer_builds_time_windows(self) -> None:
        records = []
        for index in range(30):
            records.append(
                parse_line(
                    f"2026-04-20 10:00:{index:02d} [ERROR] api.user - TimeoutError: "
                    f"upstream inventory request timed out after {3000 + index}ms"
                )
            )
        for index in range(30):
            records.append(
                parse_line(
                    f"2026-04-20 10:01:{index:02d} [ERROR] core.inventory - ConnectionError: "
                    "inventory replica reset connection during failover"
                )
            )

        analysis = LogAnalyzer([]).analyze(records)

        self.assertEqual(len(analysis.time_windows), 1)
        self.assertEqual(analysis.time_windows[0]["error_like_count"], 60)


if __name__ == "__main__":
    unittest.main()
