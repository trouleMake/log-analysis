from __future__ import annotations

import argparse
from pathlib import Path

from app.main import run_scan


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="log-analysis")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan_parser = subparsers.add_parser("scan", help="Scan configured log files and generate a report.")
    scan_parser.add_argument("--config", type=Path, default=Path("config/app.yaml"), help="Path to app YAML config.")
    scan_parser.add_argument("--rules", type=Path, default=Path("config/rules.yaml"), help="Path to rules YAML config.")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "scan":
        return run_scan(config_path=args.config, rules_path=args.rules)
    raise SystemExit(f"Unknown command: {args.command}")
