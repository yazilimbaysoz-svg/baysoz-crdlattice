# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>
"""Human-readable and machine-readable report rendering."""

from __future__ import annotations

import json

from baysoz_crdlattice import __email__, __version__
from baysoz_crdlattice.model import Finding, ScanReport

VENDOR = f"Baysöz Labs <{__email__}>"
TOOL_NAME = "baysoz-crdlattice"


def _finding_dict(finding: Finding) -> dict[str, object]:
    return {
        "rule": finding.rule_id,
        "severity": finding.severity.value,
        "message": finding.message,
        "source": finding.source,
        "pointer": finding.pointer,
        "line": finding.line,
        "resource": finding.resource,
        "witness": finding.witness,
    }


def render_json(report: ScanReport) -> str:
    """Serialize a report as stable, newline-terminated JSON."""

    counts = report.counts()
    payload = {
        "tool": {
            "name": TOOL_NAME,
            "version": __version__,
            "vendor": VENDOR,
        },
        "command": report.command,
        "sources": report.sources,
        "crds": report.crd_names,
        "summary": {
            "errors": counts["error"],
            "warnings": counts["warning"],
            "notes": counts["note"],
            "total": len(report.findings),
        },
        "findings": [_finding_dict(finding) for finding in report.sorted_findings()],
    }
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def render_text(report: ScanReport) -> str:
    """Render a compact, CI-friendly text report."""

    counts = report.counts()
    lines = [
        f"{TOOL_NAME} {__version__} — {VENDOR}",
        f"command: {report.command}",
        f"sources: {', '.join(report.sources)}",
        f"crds: {len(report.crd_names)}",
        f"findings: {counts['error']} error(s), {counts['warning']} warning(s), "
        f"{counts['note']} note(s)",
        "",
    ]
    findings = report.sorted_findings()
    if not findings:
        lines.append("No findings. All CRD lifecycle checks passed.")
        return "\n".join(lines) + "\n"
    for finding in findings:
        location = finding.source
        if finding.line is not None:
            location = f"{location}:{finding.line}"
        resource = f" [{finding.resource}]" if finding.resource else ""
        lines.append(
            f"{finding.severity.value.upper():7} {finding.rule_id} {location}{resource}: "
            f"{finding.message}"
        )
        if finding.witness:
            lines.append(f"        witness: {finding.witness}")
        if finding.pointer:
            lines.append(f"        pointer: {finding.pointer}")
    return "\n".join(lines) + "\n"
