# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>

from __future__ import annotations

from typing import Any

from baysoz_crdlattice.schema_diff import diff_schemas


def kinds(source: Any, target: Any) -> list[str]:
    return [change.kind for change in diff_schemas(source, target)]


def test_identical_schemas_have_no_changes() -> None:
    schema = {"type": "object", "properties": {"spec": {"type": "object"}}}
    assert diff_schemas(schema, schema) == []


def test_removed_property_is_breaking() -> None:
    source = {"type": "object", "properties": {"a": {"type": "string"}}}
    target = {"type": "object", "properties": {}}
    changes = diff_schemas(source, target)
    assert changes[0].kind == "property-removed"
    assert changes[0].breaking is True


def test_type_change_is_breaking() -> None:
    changes = diff_schemas({"type": "string"}, {"type": "integer"})
    assert changes[0].kind == "type-changed"
    assert changes[0].breaking is True


def test_required_addition_is_breaking() -> None:
    source = {"type": "object", "properties": {"a": {"type": "string"}}}
    target = {
        "type": "object",
        "properties": {"a": {"type": "string"}},
        "required": ["a"],
    }
    assert "required-added" in kinds(source, target)


def test_required_removal_is_safe() -> None:
    source = {
        "type": "object",
        "properties": {"a": {"type": "string"}},
        "required": ["a"],
    }
    target = {"type": "object", "properties": {"a": {"type": "string"}}}
    assert kinds(source, target) == []


def test_enum_narrowing_is_risky() -> None:
    changes = diff_schemas(
        {"type": "string", "enum": ["a", "b", "c"]},
        {"type": "string", "enum": ["a", "b"]},
    )
    assert changes[0].kind == "enum-narrowed"
    assert changes[0].breaking is False


def test_enum_introduction_is_breaking() -> None:
    changes = diff_schemas({"type": "string"}, {"type": "string", "enum": ["a"]})
    assert changes[0].kind == "enum-introduced"
    assert changes[0].breaking is True


def test_enum_widening_is_safe() -> None:
    assert kinds({"type": "string", "enum": ["a"]}, {"type": "string", "enum": ["a", "b"]}) == []


def test_enum_removal_is_safe() -> None:
    assert kinds({"type": "string", "enum": ["a"]}, {"type": "string"}) == []


def test_default_change_is_risky() -> None:
    changes = diff_schemas(
        {"type": "string", "default": "a"},
        {"type": "string", "default": "b"},
    )
    assert changes[0].kind == "default-changed"
    assert changes[0].breaking is False


def test_format_change_is_risky() -> None:
    changes = diff_schemas(
        {"type": "string", "format": "date"},
        {"type": "string", "format": "date-time"},
    )
    assert changes[0].kind == "format-changed"


def test_nullability_tightened_is_breaking() -> None:
    changes = diff_schemas(
        {"type": "string", "nullable": True},
        {"type": "string", "nullable": False},
    )
    assert changes[0].kind == "nullability-tightened"
    assert changes[0].breaking is True


def test_preserve_unknown_removed_is_breaking() -> None:
    changes = diff_schemas(
        {"type": "object", "x-kubernetes-preserve-unknown-fields": True},
        {"type": "object"},
    )
    assert changes[0].kind == "unknown-fields-pruned"
    assert changes[0].breaking is True


def test_additional_properties_closed_is_breaking() -> None:
    changes = diff_schemas(
        {"type": "object", "additionalProperties": True},
        {"type": "object", "additionalProperties": False},
    )
    assert changes[0].kind == "additional-properties-closed"
    assert changes[0].breaking is True


def test_additional_properties_tightened_is_risky() -> None:
    changes = diff_schemas(
        {"type": "object", "additionalProperties": {"type": "string"}},
        {"type": "object", "additionalProperties": False},
    )
    assert changes[0].kind == "additional-properties-tightened"
    assert changes[0].breaking is False


def test_additional_properties_loosened_is_safe() -> None:
    assert (
        kinds(
            {"type": "object", "additionalProperties": False},
            {"type": "object", "additionalProperties": {"type": "string"}},
        )
        == []
    )


def test_additional_properties_recurse() -> None:
    changes = diff_schemas(
        {"type": "object", "additionalProperties": {"type": "string"}},
        {"type": "object", "additionalProperties": {"type": "integer"}},
    )
    assert changes[0].kind == "type-changed"


def test_items_removed_is_breaking() -> None:
    changes = diff_schemas(
        {"type": "array", "items": {"type": "string"}},
        {"type": "array"},
    )
    assert changes[0].kind == "items-schema-removed"
    assert changes[0].breaking is True


def test_items_added_is_risky() -> None:
    changes = diff_schemas(
        {"type": "array"},
        {"type": "array", "items": {"type": "string"}},
    )
    assert changes[0].kind == "items-schema-added"
    assert changes[0].breaking is False


def test_list_type_changed_is_risky() -> None:
    changes = diff_schemas(
        {"type": "array", "items": {"type": "string"}, "x-kubernetes-list-type": "atomic"},
        {"type": "array", "items": {"type": "string"}, "x-kubernetes-list-type": "set"},
    )
    assert changes[0].kind == "list-type-changed"


def test_list_map_keys_changed_is_risky() -> None:
    changes = diff_schemas(
        {"type": "array", "items": {"type": "string"}, "x-kubernetes-list-map-keys": ["a"]},
        {"type": "array", "items": {"type": "string"}, "x-kubernetes-list-map-keys": ["b"]},
    )
    assert changes[0].kind == "list-map-keys-changed"


def test_nested_property_change() -> None:
    source = {
        "type": "object",
        "properties": {"spec": {"type": "object", "properties": {"a": {"type": "string"}}}},
    }
    target = {"type": "object", "properties": {"spec": {"type": "object", "properties": {}}}}
    changes = diff_schemas(source, target)
    assert changes[0].pointer.endswith("/properties/spec/properties/a")


def test_schema_shape_change_is_breaking() -> None:
    changes = diff_schemas({"type": "object"}, ["not", "a", "schema"])
    assert changes[0].kind == "schema-shape"
    assert changes[0].breaking is True


def test_diff_depth_limit() -> None:
    source: dict[str, Any] = {"type": "object"}
    target: dict[str, Any] = {"type": "object"}
    source_cursor = source
    target_cursor = target
    for _ in range(70):
        source_child: dict[str, Any] = {"type": "object"}
        target_child: dict[str, Any] = {"type": "object"}
        source_cursor["properties"] = {"n": source_child}
        target_cursor["properties"] = {"n": target_child}
        source_cursor = source_child
        target_cursor = target_child
    changes = diff_schemas(source, target)
    assert any(change.kind == "depth-limit" for change in changes)
