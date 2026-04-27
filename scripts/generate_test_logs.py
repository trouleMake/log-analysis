from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
LOG_DIR = BASE_DIR / "data" / "logs"
OUTPUT_PATH = LOG_DIR / "scenario_5000.log"
TOTAL_LINES = 5000
START_TIME = datetime(2026, 4, 21, 9, 0, 0)


def build_line(ts: datetime, level: str, source: str, message: str) -> str:
    return f"{ts:%Y-%m-%d %H:%M:%S} [{level}] {source} - {message}"


def main() -> int:
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    lines: list[str] = []
    counters = Counter()
    current_time = START_TIME

    core_sources = [
        "core.gateway",
        "core.payment",
        "core.order",
        "core.inventory",
    ]
    normal_sources = [
        "api.user",
        "worker.scheduler",
        "worker.email",
        "batch.reconcile",
        "frontend.web",
        "metrics.collector",
        "auth.session",
    ]

    def add(level: str, source: str, message: str, category: str) -> None:
        nonlocal current_time
        lines.append(build_line(current_time, level, source, message))
        counters[category] += 1
        current_time += timedelta(seconds=1)

    def add_normal_block(count: int) -> None:
        messages = [
            "request completed in 23ms",
            "heartbeat check passed",
            "task finished successfully",
            "cache refreshed for tenant 12",
            "order summary synced",
            "session validated",
            "metrics pushed to aggregator",
            "retry queue is empty",
        ]
        for index in range(count):
            level = "INFO"
            source = normal_sources[index % len(normal_sources)]
            message = messages[index % len(messages)]
            if index % 37 == 0:
                level = "DEBUG"
                message = "debug trace flushed"
            elif index % 53 == 0:
                level = "WARNING"
                message = "latency approaching threshold"
            add(level, source, message, "normal")

    def add_new_errors() -> None:
        samples = [
            ("api.user", "ERROR", "SchemaMismatchError: unexpected field profile_level_v2"),
            ("worker.scheduler", "ERROR", "TokenDriftError: lease token drift detected for shard 7"),
            ("core.payment", "ERROR", "CurrencyPrecisionError: unsupported precision for currency BRL"),
            ("frontend.web", "ERROR", "TemplateBindingError: missing placeholder checkout_banner"),
            ("batch.reconcile", "ERROR", "LedgerWindowError: close window overlaps with job 1842"),
            ("auth.session", "CRITICAL", "CredentialRotationError: signing key version missing"),
        ]
        for source, level, message in samples:
            add(level, source, message, "new_error")

    def add_burst_errors() -> None:
        # A 90-second burst concentrated in a short time window.
        messages = [
            "TimeoutError: upstream inventory request timed out after 3000ms",
            "TimeoutError: upstream inventory request timed out after 3001ms",
            "TimeoutError: upstream inventory request timed out after 3002ms",
            "ConnectionError: inventory replica reset connection during failover",
        ]
        for index in range(240):
            source = "core.inventory" if index % 5 else "api.user"
            message = messages[index % len(messages)]
            add("ERROR", source, message, "burst_error")

    def add_repeated_errors() -> None:
        for index in range(620):
            source = "worker.email" if index % 4 else "batch.reconcile"
            message = "TimeoutError: smtp connect timeout for provider mailer-east"
            add("ERROR", source, message, "repeated_error")

    def add_core_errors() -> None:
        messages = [
            "NullPointerError: order aggregate snapshot missing",
            "StateConflictError: payment state version conflict on order 8821",
            "TimeoutError: gateway downstream ack timeout",
            "InventoryLockError: stock reservation lock wait exceeded",
            "PaymentDeclineError: acquirer returned soft decline code 91",
        ]
        for index in range(900):
            source = core_sources[index % len(core_sources)]
            level = "ERROR" if index % 11 else "CRITICAL"
            message = messages[index % len(messages)]
            add(level, source, message, "core_error")

    def add_mixed_noise(count: int) -> None:
        warning_messages = [
            "timeout while waiting for background poller",
            "retrying webhook delivery after transient timeout",
            "exception budget at 60 percent",
            "thread pool queue depth increased",
        ]
        error_messages = [
            "ValueError: invalid user id 1203",
            "TimeoutError: report export timed out after 45s",
            "ValidationError: payload checksum mismatch for request 881",
            "ParserError: malformed csv header in import 302",
        ]
        for index in range(count):
            if index % 9 == 0:
                add(
                    "WARNING",
                    normal_sources[index % len(normal_sources)],
                    warning_messages[index % len(warning_messages)],
                    "noise_warning",
                )
            elif index % 17 == 0:
                add(
                    "ERROR",
                    normal_sources[index % len(normal_sources)],
                    error_messages[index % len(error_messages)],
                    "noise_error",
                )
            else:
                add("INFO", normal_sources[index % len(normal_sources)], "background job completed", "normal")

    add_normal_block(1400)
    add_new_errors()
    add_normal_block(500)
    add_burst_errors()
    add_normal_block(300)
    add_repeated_errors()
    add_mixed_noise(400)
    add_core_errors()

    remaining = TOTAL_LINES - len(lines)
    if remaining < 0:
        raise ValueError(f"Generated too many lines: {len(lines)}")
    add_mixed_noise(remaining)

    OUTPUT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Wrote {len(lines)} lines to {OUTPUT_PATH}")
    for key in ("normal", "new_error", "burst_error", "repeated_error", "core_error", "noise_error", "noise_warning"):
        print(f"{key}: {counters.get(key, 0)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
