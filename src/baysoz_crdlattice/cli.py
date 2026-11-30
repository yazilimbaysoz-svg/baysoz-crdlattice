# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>
"""Command-line interface for the CRD lattice oracle."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from baysoz_crdlattice import __email__, __version__
from baysoz_crdlattice.loader import InputError
from baysoz_crdlattice.model import SEVERITY_RANK, ScanReport
from baysoz_crdlattice.report import TOOL_NAME, VENDOR, render_json, render_text
from baysoz_crdlattice.rules import RULES, all_rules
from baysoz_crdlattice.sarif import render_sarif
from baysoz_crdlattice.scanner import diff_paths, scan_paths

VERSION_TEXT = f"crdlattice {__version__} — Baysöz Labs <{__email__}>"
ATTRIBUTION = f"Baysöz Labs <{__email__}>"
FAIL_ON_CHOICES = ("error", "warning", "note", "none")
FORMAT_CHOICES = ("text", "json", "sarif")


def _add_attribution(parser: argparse.ArgumentParser) -> None:
    parser.epilog = (
        f"{ATTRIBUTION}\n"
        "Offline by design: no network access, no Kubernetes cluster, no credentials."
    )


def _add_output_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=FORMAT_CHOICES,
        default="text",
        help="report format (default: text)",
    )
    parser.add_argument(
        "--output",
        default=None,
        metavar="PATH",
        help="write the report to PATH instead of stdout; use '-' for stdout",
    )
    parser.add_argument(
        "--fail-on",
        choices=FAIL_ON_CHOICES,
        default="error",
        help="lowest severity that fails the gate (default: error)",
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser without side effects."""

    parser = argparse.ArgumentParser(
        prog="crdlattice",
        description=(
            "Offline Kubernetes CRD version, conversion-webhook and storage-safety "
            f"oracle — {ATTRIBUTION}"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _add_attribution(parser)
    parser.add_argument("--version", action="version", version=VERSION_TEXT)
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")

    scan = subparsers.add_parser(
        "scan",
        help="scan one or more CRD manifests",
        description="Scan local CRD YAML/JSON documents for lifecycle and conversion hazards.",
    )
    scan.add_argument("files", nargs="+", metavar="FILE", help="CRD manifest files")
    _add_output_options(scan)
    _add_attribution(scan)

    diff = subparsers.add_parser(
        "diff",
        help="compare a baseline and candidate CRD manifest",
        description="Compare baseline and candidate CRD API surfaces before merging.",
    )
    diff.add_argument("baseline", metavar="BASELINE", help="baseline CRD manifest")
    diff.add_argument("candidate", metavar="CANDIDATE", help="candidate CRD manifest")
    _add_output_options(diff)
    _add_attribution(diff)

    rules = subparsers.add_parser(
        "rules",
        help="list deterministic rules",
        description="List every rule and its severity.",
    )
    rules.add_argument(
        "--format",
        dest="output_format",
        choices=("text", "json"),
        default="text",
        help="rule list format (default: text)",
    )
    rules.add_argument("--output", default=None, metavar="PATH", help="write to PATH")
    _add_attribution(rules)

    explain = subparsers.add_parser(
        "explain",
        help="explain one rule",
        description="Print the rationale and remediation for one rule id.",
    )
    explain.add_argument("rule_id", metavar="RULE_ID", help="rule id such as CRD018")
    _add_attribution(explain)

    version = subparsers.add_parser(
        "version",
        help="print version and vendor",
        description="Print version and vendor attribution.",
    )
    _add_attribution(version)
    return parser


def _write_report(text: str, output: str | None) -> None:
    if output is None or output == "-":
        sys.stdout.write(text)
        return
    Path(output).write_text(text, encoding="utf-8")


def _gate(report: ScanReport, fail_on: str) -> int:
    if fail_on == "none":
        return 0
    threshold = SEVERITY_RANK[fail_on]
    return 1 if report.highest_severity() >= threshold else 0


def _render(report: ScanReport, output_format: str) -> str:
    if output_format == "json":
        return render_json(report)
    if output_format == "sarif":
        return render_sarif(report)
    return render_text(report)


def _render_rules(output_format: str) -> str:
    if output_format == "json":
        payload = {
            "tool": {"name": TOOL_NAME, "version": __version__, "vendor": VENDOR},
            "rules": [
                {
                    "id": rule.rule_id,
                    "title": rule.title,
                    "severity": rule.severity.value,
                    "rationale": rule.rationale,
                    "remediation": rule.remediation,
                }
                for rule in all_rules()
            ],
        }
        return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    lines = [f"{TOOL_NAME} {__version__} — {VENDOR}", ""]
    for rule in all_rules():
        lines.append(f"{rule.rule_id}  {rule.severity.value:7}  {rule.title}")
    return "\n".join(lines) + "\n"


def _explain(rule_id: str) -> str:
    normalized = rule_id.strip().upper()
    rule = RULES.get(normalized)
    if rule is None:
        raise KeyError(normalized)
    return (
        f"{rule.rule_id} ({rule.severity.value})\n"
        f"{rule.title}\n\n"
        f"Rationale: {rule.rationale}\n"
        f"Remediation: {rule.remediation}\n\n"
        f"{ATTRIBUTION}\n"
    )


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""

    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)

    command = getattr(args, "command", None)
    if command == "version":
        sys.stdout.write(f"{VERSION_TEXT}\n")
        return 0
    if command is None:
        parser.print_help()
        return 0

    if command == "rules":
        try:
            _write_report(_render_rules(args.output_format), args.output)
        except OSError as exc:
            sys.stderr.write(f"crdlattice: error: cannot write report: {exc}\n")
            return 2
        return 0

    if command == "explain":
        try:
            sys.stdout.write(_explain(args.rule_id))
        except KeyError:
            sys.stderr.write(f"crdlattice: error: unknown rule id: {args.rule_id}\n")
            return 2
        return 0

    try:
        if command == "scan":
            report = scan_paths([Path(item) for item in args.files])
        elif command == "diff":
            report = diff_paths(Path(args.baseline), Path(args.candidate))
        else:
            parser.print_help()
            return 2
    except InputError as exc:
        sys.stderr.write(f"crdlattice: error: {exc}\n")
        return 2

    try:
        _write_report(_render(report, args.output_format), args.output)
    except OSError as exc:
        sys.stderr.write(f"crdlattice: error: cannot write report: {exc}\n")
        return 2
    return _gate(report, args.fail_on)
