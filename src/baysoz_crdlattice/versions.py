# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>
"""Helpers for reading apiextensions.k8s.io/v1 version metadata."""

from __future__ import annotations

import re
from typing import Any

from baysoz_crdlattice.model import JsonValue

VERSION_PATTERN = re.compile(r"^v(?P<major>[0-9]+)(?:(?P<phase>alpha|beta)(?P<minor>[0-9]+))?$")
GROUP_PATTERN = re.compile(r"^[a-z0-9]([-a-z0-9]*[a-z0-9])?(\.[a-z0-9]([-a-z0-9]*[a-z0-9])?)*$")
DNS_LABEL_PATTERN = re.compile(r"^[a-z0-9]([-a-z0-9]*[a-z0-9])?$")
KIND_PATTERN = re.compile(r"^[A-Z][a-zA-Z0-9]*$")
_PHASE_RANK = {"alpha": 1, "beta": 2, None: 3}


def as_mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def spec_of(document: JsonValue) -> dict[str, Any]:
    return as_mapping(document.get("spec")) if isinstance(document, dict) else {}


def versions_of(spec: dict[str, Any]) -> list[dict[str, Any]]:
    return [item for item in as_list(spec.get("versions")) if isinstance(item, dict)]


def names_of(spec: dict[str, Any]) -> dict[str, Any]:
    return as_mapping(spec.get("names"))


def version_name(version: dict[str, Any]) -> str:
    value = version.get("name")
    return value if isinstance(value, str) else ""


def version_sort_key(name: str) -> tuple[int, int, int, str]:
    """Kubernetes-like ordering: GA before beta before alpha, then version numbers."""

    match = VERSION_PATTERN.match(name)
    if match is None:
        return (0, 0, 0, name)
    phase = match.group("phase")
    return (
        _PHASE_RANK[phase],
        int(match.group("major")),
        int(match.group("minor") or 0),
        name,
    )


def storage_versions(versions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [version for version in versions if version.get("storage") is True]


def served_versions(versions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [version for version in versions if version.get("served") is True]


def version_schema(version: dict[str, Any]) -> dict[str, Any] | None:
    schema = as_mapping(version.get("schema"))
    openapi = schema.get("openAPIV3Schema")
    return openapi if isinstance(openapi, dict) else None


def conversion_of(spec: dict[str, Any]) -> dict[str, Any]:
    return as_mapping(spec.get("conversion"))


def conversion_strategy(spec: dict[str, Any]) -> str:
    value = conversion_of(spec).get("strategy")
    return value if isinstance(value, str) else ""


def conversion_webhook(spec: dict[str, Any]) -> dict[str, Any]:
    return as_mapping(conversion_of(spec).get("webhook"))


def has_status_subresource(version: dict[str, Any]) -> bool:
    subresources = as_mapping(version.get("subresources"))
    return "status" in subresources


def preserves_unknown_fields(version: dict[str, Any]) -> bool:
    schema = version_schema(version) or {}
    return schema.get("x-kubernetes-preserve-unknown-fields") is True
