# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>
"""Small, deterministic data model shared by the scanner and reporters."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Callable

JsonValue = dict[str, Any] | list[Any] | str | int | float | bool | None
Emit = Callable[[str, str, str, str], None]

SEVERITY_RANK: dict[str, int] = {"note": 1, "warning": 2, "error": 3}


class Severity(StrEnum):
    """Severity levels emitted by the oracle."""

    NOTE = "note"
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class Rule:
    """Static metadata for one deterministic rule."""

    rule_id: str
    title: str
    severity: Severity
    rationale: str
    remediation: str


@dataclass(frozen=True, slots=True)
class Finding:
    """A single rule violation anchored to an input document."""

    rule_id: str
    severity: Severity
    message: str
    source: str
    pointer: str = ""
    line: int | None = None
    resource: str = ""
    witness: str = ""

    def sort_key(self) -> tuple[str, str, str, int]:
        return (
            self.source,
            self.rule_id,
            self.pointer,
            self.line if self.line is not None else 0,
        )


@dataclass(slots=True)
class LoadedDocument:
    """A YAML/JSON document plus a JSON-pointer to line index."""

    source: str
    index: int
    data: JsonValue
    line_by_pointer: dict[str, int] = field(default_factory=dict)
    start_line: int = 1

    def line_for(self, pointer: str) -> int | None:
        """Resolve the nearest known ancestor pointer to a source line."""

        current = pointer
        while True:
            if current in self.line_by_pointer:
                return self.line_by_pointer[current]
            if not current:
                break
            current = current.rsplit("/", 1)[0]
        return self.start_line


@dataclass(slots=True)
class ScanReport:
    """Aggregate output for one scan or diff invocation."""

    command: str
    sources: list[str]
    findings: list[Finding] = field(default_factory=list)
    crd_names: list[str] = field(default_factory=list)

    def add(self, finding: Finding) -> None:
        self.findings.append(finding)

    def sorted_findings(self) -> list[Finding]:
        return sorted(self.findings, key=lambda item: item.sort_key())

    def counts(self) -> dict[str, int]:
        counts = {"error": 0, "warning": 0, "note": 0}
        for finding in self.findings:
            counts[finding.severity.value] += 1
        return counts

    def highest_severity(self) -> int:
        if not self.findings:
            return 0
        return max(SEVERITY_RANK[finding.severity.value] for finding in self.findings)
