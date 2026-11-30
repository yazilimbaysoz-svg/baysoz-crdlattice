# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>
"""Shared fixture builders for the test suite."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def schema_with(
    *, properties: dict[str, Any] | None = None, kind: str = "object"
) -> dict[str, Any]:
    node: dict[str, Any] = {"type": kind}
    if properties is not None:
        node["properties"] = properties
    return node


def version(
    name: str = "v1",
    *,
    served: bool = True,
    storage: bool = False,
    schema: dict[str, Any] | None = None,
    deprecated: bool = False,
    status: bool = False,
    preserve: bool = False,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "name": name,
        "served": served,
        "storage": storage,
        "schema": {
            "openAPIV3Schema": deepcopy(schema)
            if schema is not None
            else schema_with(properties={"spec": schema_with()})
        },
    }
    if deprecated:
        item["deprecated"] = True
    if status:
        item["subresources"] = {"status": {}}
    if preserve:
        item["schema"]["openAPIV3Schema"]["x-kubernetes-preserve-unknown-fields"] = True
    return item


def base_crd(
    *,
    name: str = "widgets.example.com",
    group: str = "example.com",
    plural: str = "widgets",
    kind: str = "Widget",
) -> dict[str, Any]:
    return {
        "apiVersion": "apiextensions.k8s.io/v1",
        "kind": "CustomResourceDefinition",
        "metadata": {"name": name},
        "spec": {
            "group": group,
            "names": {
                "plural": plural,
                "singular": "widget",
                "kind": kind,
                "listKind": f"{kind}List",
            },
            "scope": "Namespaced",
            "versions": [version(storage=True)],
        },
    }


def rule_ids(report: Any) -> list[str]:
    return [finding.rule_id for finding in report.sorted_findings()]


def findings_for(report: Any, rule_id: str) -> list[Any]:
    return [finding for finding in report.findings if finding.rule_id == rule_id]
