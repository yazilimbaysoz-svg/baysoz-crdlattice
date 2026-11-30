# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>

from __future__ import annotations

from copy import deepcopy
from typing import Any

from tests.support import rule_ids, schema_with, version


def test_missing_versions(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"] = []
    report = scan_one(base)
    assert "CRD005" in rule_ids(report)


def test_version_name_required(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"][0]["name"] = ""
    report = scan_one(base)
    assert "CRD005" in rule_ids(report)


def test_invalid_version_identifier(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"][0]["name"] = "v1rc1"
    report = scan_one(base)
    assert "CRD003" in rule_ids(report)


def test_duplicate_versions(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"].append(deepcopy(base["spec"]["versions"][0]))
    base["spec"]["versions"][1]["storage"] = False
    report = scan_one(base)
    assert "CRD005" in rule_ids(report)


def test_missing_storage_version(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"][0]["storage"] = False
    report = scan_one(base)
    assert "CRD006" in rule_ids(report)


def test_multiple_storage_versions(base: dict[str, Any], scan_one) -> None:
    extra = version("v2", storage=True)
    base["spec"]["versions"].append(extra)
    report = scan_one(base)
    assert "CRD006" in rule_ids(report)


def test_storage_version_must_be_served(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"][0]["served"] = False
    report = scan_one(base)
    assert "CRD007" in rule_ids(report)


def test_served_version_without_schema(base: dict[str, Any], scan_one) -> None:
    del base["spec"]["versions"][0]["schema"]
    report = scan_one(base)
    assert "CRD008" in rule_ids(report)


def test_served_version_with_empty_schema(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"][0]["schema"] = {}
    report = scan_one(base)
    assert "CRD008" in rule_ids(report)


def test_deprecated_storage_version(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"][0]["deprecated"] = True
    report = scan_one(base)
    assert "CRD021" in rule_ids(report)


def test_status_subresource_inconsistency(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"][0]["subresources"] = {"status": {}}
    base["spec"]["versions"].append(version("v2", storage=False))
    report = scan_one(base)
    assert "CRD020" in rule_ids(report)


def test_unknown_field_preservation_asymmetry(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"].append(version("v2", storage=False, preserve=True))
    report = scan_one(base)
    assert "CRD022" in rule_ids(report)


def test_equal_schemas_with_conversion_none_are_clean(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"].append(version("v2", storage=False))
    report = scan_one(base)
    assert "CRD017" not in rule_ids(report)


def test_conversion_none_with_schema_drift(base: dict[str, Any], scan_one) -> None:
    drifted = schema_with(
        properties={"spec": schema_with(properties={"extra": {"type": "string"}})}
    )
    base["spec"]["versions"].append(version("v2", storage=False, schema=drifted))
    report = scan_one(base)
    assert "CRD017" in rule_ids(report)


def test_version_without_schema_is_skipped_from_drift(base: dict[str, Any], scan_one) -> None:
    second = version("v2", storage=False)
    del second["schema"]
    base["spec"]["versions"].append(second)
    report = scan_one(base)
    assert "CRD008" in rule_ids(report)
    assert "CRD017" not in rule_ids(report)
