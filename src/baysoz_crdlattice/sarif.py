# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>
"""SARIF 2.1.0 rendering for code-scanning and CI security dashboards."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from baysoz_crdlattice import __email__, __version__
from baysoz_crdlattice.model import Finding, ScanReport
from baysoz_crdlattice.rules import RULES

TOOL_NAME = "baysoz-crdlattice"
VENDOR = f"Baysöz Labs <{__email__}>"
INFORMATION_URI = "https://github.com/yazilimbaysoz-svg/baysoz-crdlattice"


def _rule_descriptor(rule_id: str) -> dict[str, Any]:
    rule = RULES[rule_id]
    return {
        "id": rule.rule_id,
        "name": rule.rule_id,
        "shortDescription": {"text": rule.title},
        "fullDescription": {"text": rule.rationale},
        "help": {
            "text": rule.remediation,
            "markdown": f"**{rule.title}**\n\n{rule.rationale}\n\n{rule.remediation}",
        },
        "defaultConfiguration": {"level": rule.severity.value},
        "properties": {
            "tags": ["kubernetes", "crd", "api-evolution", "devops-platform"],
            "vendor": VENDOR,
        },
    }


def _fingerprint(finding: Finding) -> str:
    material = "\x00".join(
        (
            finding.rule_id,
            finding.resource,
            finding.pointer,
            finding.message,
        )
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:32]


def _location(finding: Finding) -> dict[str, Any]:
    physical: dict[str, Any] = {
        "artifactLocation": {"uri": finding.source, "uriBaseId": "SRCROOT"},
    }
    if finding.line is not None and finding.line > 0:
        physical["region"] = {"startLine": finding.line}
    return {
        "physicalLocation": physical,
        "logicalLocations": [
            {
                "fullyQualifiedName": finding.resource or finding.source,
                "kind": "resource",
            }
        ],
    }


def _result(finding: Finding) -> dict[str, Any]:
    message = finding.message
    if finding.witness:
        message = f"{message} (witness: {finding.witness})"
    return {
        "ruleId": finding.rule_id,
        "ruleIndex": 0,
        "level": finding.severity.value,
        "message": {"text": message},
        "locations": [_location(finding)],
        "partialFingerprints": {"baysozCrdlattice/v1": _fingerprint(finding)},
        "properties": {
            "resource": finding.resource,
            "jsonPointer": finding.pointer,
            "witness": finding.witness,
            "vendor": VENDOR,
        },
    }


def render_sarif(report: ScanReport) -> str:
    """Serialize a report as deterministic SARIF 2.1.0 JSON."""

    findings = report.sorted_findings()
    rule_ids = sorted({finding.rule_id for finding in findings})
    index_by_rule = {rule_id: index for index, rule_id in enumerate(rule_ids)}
    results: list[dict[str, Any]] = []
    for finding in findings:
        result = _result(finding)
        result["ruleIndex"] = index_by_rule[finding.rule_id]
        results.append(result)
    payload = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": TOOL_NAME,
                        "fullName": "Baysöz Labs CRD Lattice",
                        "version": __version__,
                        "semanticVersion": __version__,
                        "informationUri": INFORMATION_URI,
                        "organization": "Baysöz Labs",
                        "rules": [_rule_descriptor(rule_id) for rule_id in rule_ids],
                    }
                },
                "automationDetails": {"id": f"{TOOL_NAME}/{report.command}"},
                "originalUriBaseIds": {"SRCROOT": {"uri": "./"}},
                "results": results,
                "properties": {
                    "vendor": VENDOR,
                    "command": report.command,
                    "sources": report.sources,
                },
            }
        ],
    }
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
