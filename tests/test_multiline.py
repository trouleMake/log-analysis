from __future__ import annotations

from pathlib import Path

from app.log_reader import LogLine
from app.multiline import MultilineAggregator
from app.parser import parse_line


def test_multiline_aggregator_merges_java_stack_trace() -> None:
    path = Path("app.log")
    lines = [
        LogLine(path, "2026-04-27 10:20:11 [ERROR] UserService - create user failed"),
        LogLine(path, "java.lang.NullPointerException: user is null"),
        LogLine(path, "    at com.demo.UserService.create(UserService.java:42)"),
        LogLine(path, "    at com.demo.UserController.create(UserController.java:18)"),
        LogLine(path, "Caused by: java.lang.IllegalArgumentException: invalid id"),
        LogLine(path, "    at com.demo.UserRepo.find(UserRepo.java:12)"),
    ]

    events = list(MultilineAggregator(enabled=True, max_lines=200).aggregate(lines))
    record = parse_line(events[0].line)

    assert len(events) == 1
    assert record.level == "ERROR"
    assert record.source == "UserService"
    assert "NullPointerException" in record.message
    assert "Caused by" in record.message


def test_multiline_disabled_keeps_one_line_per_event() -> None:
    path = Path("app.log")
    lines = [
        LogLine(path, "2026-04-27 10:20:11 [ERROR] service - failed"),
        LogLine(path, "    at com.demo.Service.run(Service.java:1)"),
    ]

    events = list(MultilineAggregator(enabled=False).aggregate(lines))

    assert [event.line for event in events] == [line.line for line in lines]


def test_multiline_max_lines_forces_flush() -> None:
    path = Path("app.log")
    lines = [
        LogLine(path, "2026-04-27 10:20:11 [ERROR] service - failed"),
        LogLine(path, "line 2"),
        LogLine(path, "line 3"),
        LogLine(path, "line 4"),
    ]

    events = list(MultilineAggregator(enabled=True, max_lines=3).aggregate(lines))

    assert len(events) == 2
    assert events[0].line.count("\n") == 2
    assert events[1].line == "line 4"
