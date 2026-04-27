from __future__ import annotations

from app.analyzer import LogAnalyzer
from app.log_reader import LogReader
from app.multiline import MultilineAggregator
from app.notifier import Notifier
from app.parser import parse_line
from app.report_generator import ReportGenerator
from app.rule_engine import RuleEngine
from app.settings import load_app_config, load_rules


def run_scan(config_path=None, rules_path=None) -> int:
    config = load_app_config(config_path)
    rules = load_rules(rules_path)

    reader = LogReader(
        config.log_dir,
        config.offset_file,
        include_patterns=config.include_patterns,
        exclude_patterns=config.exclude_patterns,
    )
    aggregator = MultilineAggregator(
        enabled=config.multiline.enabled,
        start_pattern=config.multiline.start_pattern,
        max_lines=config.multiline.max_lines,
    )
    parsed_records = []
    for event in aggregator.aggregate(reader.iter_log_lines()):
        record = parse_line(event.line)
        record.metadata["file"] = str(event.path)
        parsed_records.append(record)

    analyzer = LogAnalyzer(config.keywords)
    analysis = analyzer.analyze(parsed_records)

    engine = RuleEngine(rules)
    events = engine.evaluate(analysis)

    report_generator = ReportGenerator(config.report_dir, config.report_filename_prefix)
    report_path = report_generator.generate(analysis, events)

    notifier = Notifier(config)
    notifier.notify(events, str(report_path))

    print(f"Processed {analysis.total_records} records.")
    print(f"Report generated: {report_path}")
    print(f"Alerts triggered: {len(events)}")
    return 0


def main() -> int:
    return run_scan()


if __name__ == "__main__":
    raise SystemExit(main())
