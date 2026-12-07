"""Command-line interface for EnvDoctor."""

from __future__ import annotations

import argparse
import json
import sys

from .core import diagnose


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="envdoctor",
        description="Diagnose Python environment and project dependency problems.",
    )
    parser.add_argument(
        "--import", dest="imports", action="append", default=[], metavar="MODULE",
        help="Import a module to verify (repeatable, e.g. --import numpy.linalg).",
    )
    parser.add_argument(
        "--requirements", metavar="FILE",
        help="Validate a requirements.txt file against the active environment.",
    )
    parser.add_argument(
        "--project", metavar="DIR",
        help="Statically inspect Python imports throughout a project directory.",
    )
    parser.add_argument("--no-pip-check", action="store_true", help="Skip pip's consistency check.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero for warnings too.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = diagnose(
            args.imports,
            include_pip_check=not args.no_pip_check,
            requirements_file=args.requirements,
            project_path=args.project,
        )
    except OSError as exc:
        print(f"envdoctor: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        has_warning = any(item.severity == "warning" for item in report.findings)
        status = "issues found" if not report.healthy else ("warnings" if has_warning else "healthy")
        print(f"EnvDoctor: {status}")
        print(f"Python {report.python} | {report.packages_checked} distributions")
        if not report.findings:
            print("No problems detected.")
        for finding in report.findings:
            location = f" [{finding.package}]" if finding.package else ""
            print(f"{finding.severity.upper():7} {finding.code}{location}: {finding.message}")
            if finding.details:
                print(f"         {finding.details}")
    has_warning = any(item.severity == "warning" for item in report.findings)
    return 1 if not report.healthy or (args.strict and has_warning) else 0


if __name__ == "__main__":
    sys.exit(main())
