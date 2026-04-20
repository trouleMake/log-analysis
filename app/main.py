from __future__ import annotations

from app.analyzer import LogAnalyzer
from app.log_reader import LogReader
from app.notifier import Notifier
from app.parser import parse_line
from app.report_generator import ReportGenerator
from app.rule_engine import RuleEngine
from app.settings import load_app_config, load_rules


def main() -> int:
    config = load_app_config()
    rules = load_rules()

    reader = LogReader(config.log_dir, config.offset_file)
    parsed_records = []
    for path, line in reader.read_new_lines():
        record = parse_line(line)
        record.metadata["file"] = str(path)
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


if __name__ == "__main__":
    raise SystemExit(main())
