# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>

from __future__ import annotations

import json

from baysoz_crdlattice.model import Finding, LoadedDocument, ScanReport, Severity
from baysoz_crdlattice.report import render_json, render_text
from baysoz_crdlattice.sarif import render_sarif


def report_with(*findings: Finding) -> ScanReport:
    report = ScanReport(command="scan", sources=["crd.yaml"], crd_names=["widgets.example.com"])
    for finding in findings:
        report.add(finding)
    return report


def finding(rule: str = "CRD001", severity: Severity = Severity.ERROR) -> Finding:
    return Finding(
        rule_id=rule,
        severity=severity,
        message="sample message",
        source="crd.yaml",
        pointer="/spec/group",
        line=7,
        resource="widgets.example.com",
        witness="group=example.com",
    )


def test_counts_and_highest_severity() -> None:
    report = report_with(
        finding("CRD001", Severity.ERROR),
        finding("CRD023", Severity.WARNING),
        finding("CRD107", Severity.NOTE),
    )
    assert report.counts() == {"error": 1, "warning": 1, "note": 1}
    assert report.highest_severity() == 3


def test_empty_report_highest_severity() -> None:
    assert report_with().highest_severity() == 0


def test_sorted_findings_are_deterministic() -> None:
    first = finding("CRD023", Severity.WARNING)
    second = finding("CRD001", Severity.ERROR)
    report = report_with(first, second)
    assert [item.rule_id for item in report.sorted_findings()] == ["CRD001", "CRD023"]


def test_line_for_nearest_ancestor_and_start_line() -> None:
    document = LoadedDocument(
        source="crd.yaml",
        index=0,
        data={},
        line_by_pointer={"/spec": 3, "/spec/versions/0": 5},
        start_line=1,
    )
    assert document.line_for("/spec/versions/0/name") == 5
    assert document.line_for("/missing") == 1


def test_json_report_is_stable_and_complete() -> None:
    report = report_with(finding())
    first = render_json(report)
    second = render_json(report)
    assert first == second
    assert first.endswith("\n")
    payload = json.loads(first)
    assert payload["tool"]["vendor"] == "Baysöz Labs <baysozlabs@proton.me>"
    assert payload["summary"] == {"errors": 1, "notes": 0, "total": 1, "warnings": 0}
    assert payload["findings"][0]["witness"] == "group=example.com"


def test_text_report_with_findings() -> None:
    text = render_text(report_with(finding()))
    assert "ERROR   CRD001 crd.yaml:7 [widgets.example.com]" in text
    assert "witness: group=example.com" in text
    assert "pointer: /spec/group" in text


def test_text_report_without_findings() -> None:
    text = render_text(report_with())
    assert "No findings" in text
    assert "Baysöz Labs" in text


def test_sarif_report_is_stable_and_valid() -> None:
    report = report_with(finding(), finding("CRD023", Severity.WARNING))
    first = render_sarif(report)
    second = render_sarif(report)
    assert first == second
    payload = json.loads(first)
    run = payload["runs"][0]
    assert payload["version"] == "2.1.0"
    assert run["tool"]["driver"]["rules"][0]["id"] == "CRD001"
    assert [result["ruleId"] for result in run["results"]] == ["CRD001", "CRD023"]
    assert [result["ruleIndex"] for result in run["results"]] == [0, 1]
    assert run["results"][0]["partialFingerprints"]["baysozCrdlattice/v1"]
    assert run["originalUriBaseIds"]["SRCROOT"]["uri"] == "./"


def test_empty_sarif_has_no_results() -> None:
    payload = json.loads(render_sarif(report_with()))
    assert payload["runs"][0]["results"] == []
    assert payload["runs"][0]["tool"]["driver"]["rules"] == []
