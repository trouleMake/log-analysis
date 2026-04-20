import unittest

from app.parser import normalize_exception, parse_line


class ParserTests(unittest.TestCase):
    def test_parse_structured_line(self) -> None:
        record = parse_line("2026-04-20 10:30:45 [ERROR] api.service - ValueError: invalid user id 123")
        self.assertEqual(record.level, "ERROR")
        self.assertEqual(record.source, "api.service")
        self.assertEqual(record.exception_type, "ValueError")
        self.assertIsNotNone(record.timestamp)

    def test_parse_fallback_line(self) -> None:
        record = parse_line("WARN database timeout happened")
        self.assertEqual(record.level, "WARNING")
        self.assertEqual(record.source, "unknown")

    def test_normalize_exception_masks_numbers(self) -> None:
        normalized = normalize_exception("TimeoutError: user 42 failed after 30 seconds")
        self.assertIn("<num>", normalized)


if __name__ == "__main__":
    unittest.main()
