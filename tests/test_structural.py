# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>

from __future__ import annotations

from typing import Any

from tests.support import rule_ids, schema_with


def set_schema(base: dict[str, Any], schema: dict[str, Any]) -> None:
    base["spec"]["versions"][0]["schema"] = {"openAPIV3Schema": schema}


def test_valid_structural_schema_is_clean(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        schema_with(
            properties={
                "spec": schema_with(
                    properties={
                        "name": {"type": "string"},
                        "replicas": {"type": "integer", "minimum": 1},
                        "tags": {"type": "array", "items": {"type": "string"}},
                    }
                )
            }
        ),
    )
    report = scan_one(base)
    assert rule_ids(report) == []


def test_root_missing_type(base: dict[str, Any], scan_one) -> None:
    set_schema(base, {"properties": {"spec": {"type": "object"}}})
    report = scan_one(base)
    assert "CRD013" in rule_ids(report)


def test_root_type_must_be_object(base: dict[str, Any], scan_one) -> None:
    set_schema(base, {"type": "string"})
    report = scan_one(base)
    assert "CRD013" in rule_ids(report)


def test_nested_missing_type(base: dict[str, Any], scan_one) -> None:
    set_schema(base, schema_with(properties={"spec": {}}))
    report = scan_one(base)
    assert "CRD013" in rule_ids(report)


def test_ref_is_rejected(base: dict[str, Any], scan_one) -> None:
    set_schema(base, {"type": "object", "$ref": "#/definitions/spec"})
    report = scan_one(base)
    assert "CRD013" in rule_ids(report)


def test_additional_properties_true_is_rejected(base: dict[str, Any], scan_one) -> None:
    set_schema(base, {"type": "object", "additionalProperties": True})
    report = scan_one(base)
    assert "CRD013" in rule_ids(report)


def test_additional_properties_schema_is_allowed(base: dict[str, Any], scan_one) -> None:
    set_schema(base, {"type": "object", "additionalProperties": {"type": "string"}})
    report = scan_one(base)
    assert rule_ids(report) == []


def test_additional_properties_scalar_is_rejected(base: dict[str, Any], scan_one) -> None:
    set_schema(base, {"type": "object", "additionalProperties": "yes"})
    report = scan_one(base)
    assert "CRD013" in rule_ids(report)


def test_array_requires_items(base: dict[str, Any], scan_one) -> None:
    set_schema(base, {"type": "object", "properties": {"values": {"type": "array"}}})
    report = scan_one(base)
    assert "CRD013" in rule_ids(report)


def test_items_must_be_mapping(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {"type": "object", "properties": {"values": {"type": "array", "items": "string"}}},
    )
    report = scan_one(base)
    assert "CRD013" in rule_ids(report)


def test_properties_must_be_mapping(base: dict[str, Any], scan_one) -> None:
    set_schema(base, {"type": "object", "properties": ["spec"]})
    report = scan_one(base)
    assert "CRD013" in rule_ids(report)


def test_required_must_be_unique_strings(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a", "a"]},
    )
    report = scan_one(base)
    assert "CRD013" in rule_ids(report)


def test_required_must_be_list_of_strings(base: dict[str, Any], scan_one) -> None:
    set_schema(base, {"type": "object", "required": "spec"})
    report = scan_one(base)
    assert "CRD013" in rule_ids(report)


def test_invalid_enum(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {"type": "object", "properties": {"mode": {"type": "string", "enum": []}}},
    )
    report = scan_one(base)
    assert "CRD013" in rule_ids(report)


def test_invalid_nullable_and_preserve_types(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {
            "type": "object",
            "nullable": "yes",
            "x-kubernetes-preserve-unknown-fields": "yes",
        },
    )
    report = scan_one(base)
    findings = [item for item in report.findings if item.rule_id == "CRD013"]
    assert len(findings) >= 2


def test_embedded_resource_requires_object(base: dict[str, Any], scan_one) -> None:
    set_schema(base, {"type": "string", "x-kubernetes-embedded-resource": True})
    report = scan_one(base)
    assert "CRD013" in rule_ids(report)


def test_int_or_string_without_type_is_allowed(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        schema_with(
            properties={
                "spec": schema_with(properties={"value": {"x-kubernetes-int-or-string": True}})
            }
        ),
    )
    report = scan_one(base)
    assert rule_ids(report) == []


def test_preserve_unknown_without_type_is_allowed(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {"type": "object", "properties": {"spec": {"x-kubernetes-preserve-unknown-fields": True}}},
    )
    report = scan_one(base)
    assert rule_ids(report) == []


def test_invalid_list_type(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {
            "type": "object",
            "properties": {
                "values": {
                    "type": "array",
                    "items": {"type": "string"},
                    "x-kubernetes-list-type": "weird",
                }
            },
        },
    )
    report = scan_one(base)
    assert "CRD013" in rule_ids(report)


def test_list_map_requires_keys(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {
            "type": "object",
            "properties": {
                "values": {
                    "type": "array",
                    "items": {"type": "object"},
                    "x-kubernetes-list-type": "map",
                }
            },
        },
    )
    report = scan_one(base)
    assert "CRD024" in rule_ids(report)


def test_list_map_keys_without_map_type(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {
            "type": "object",
            "properties": {
                "values": {
                    "type": "array",
                    "items": {"type": "object", "properties": {"key": {"type": "string"}}},
                    "x-kubernetes-list-map-keys": ["key"],
                }
            },
        },
    )
    report = scan_one(base)
    assert "CRD025" in rule_ids(report)


def test_list_map_invalid_keys(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {
            "type": "object",
            "properties": {
                "values": {
                    "type": "array",
                    "items": {"type": "object", "properties": {"key": {"type": "string"}}},
                    "x-kubernetes-list-type": "map",
                    "x-kubernetes-list-map-keys": ["missing"],
                }
            },
        },
    )
    report = scan_one(base)
    assert "CRD024" in rule_ids(report)


def test_valid_list_map(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {
            "type": "object",
            "properties": {
                "values": {
                    "type": "array",
                    "items": {"type": "object", "properties": {"key": {"type": "string"}}},
                    "x-kubernetes-list-type": "map",
                    "x-kubernetes-list-map-keys": ["key"],
                }
            },
        },
    )
    report = scan_one(base)
    assert rule_ids(report) == []


def test_valid_cel_validation(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {
            "type": "object",
            "properties": {
                "spec": {
                    "type": "object",
                    "x-kubernetes-validations": [
                        {"rule": "self.size > 0", "message": "size must be positive"}
                    ],
                }
            },
        },
    )
    report = scan_one(base)
    assert rule_ids(report) == []


def test_cel_validation_must_be_non_empty_list(base: dict[str, Any], scan_one) -> None:
    set_schema(base, {"type": "object", "x-kubernetes-validations": []})
    report = scan_one(base)
    assert "CRD016" in rule_ids(report)


def test_cel_validation_entry_and_rule(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {
            "type": "object",
            "x-kubernetes-validations": [
                "self.size > 0",
                {"rule": ""},
                {"rule": "true", "unknownField": 1, "message": 3},
            ],
        },
    )
    report = scan_one(base)
    assert len([item for item in report.findings if item.rule_id == "CRD016"]) >= 4


def test_default_type_mismatch(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {"type": "object", "properties": {"size": {"type": "integer", "default": "big"}}},
    )
    report = scan_one(base)
    assert "CRD015" in rule_ids(report)


def test_default_enum_mismatch(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {
            "type": "object",
            "properties": {"mode": {"type": "string", "enum": ["a", "b"], "default": "c"}},
        },
    )
    report = scan_one(base)
    assert "CRD015" in rule_ids(report)


def test_default_null_without_nullable(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {
            "type": "object",
            "properties": {"value": {"type": "string", "nullable": False, "default": None}},
        },
    )
    report = scan_one(base)
    assert "CRD015" in rule_ids(report)


def test_valid_default_is_clean(base: dict[str, Any], scan_one) -> None:
    set_schema(
        base,
        {
            "type": "object",
            "properties": {"mode": {"type": "string", "enum": ["a", "b"], "default": "a"}},
        },
    )
    report = scan_one(base)
    assert rule_ids(report) == []


def test_schema_depth_limit(base: dict[str, Any], scan_one) -> None:
    root: dict[str, Any] = {"type": "object"}
    current = root
    for _ in range(70):
        child: dict[str, Any] = {"type": "object"}
        current["properties"] = {"child": child}
        current = child
    set_schema(base, root)
    report = scan_one(base)
    assert "CRD026" in rule_ids(report)
