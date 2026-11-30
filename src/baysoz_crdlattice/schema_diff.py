# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>
"""Directional OpenAPI schema compatibility analysis.

Every change is evaluated from stored data (source schema) towards the version
that will read that data (target schema). A removed target field means stored
data can no longer be surfaced; a newly required target field means stored
objects may no longer validate.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

MAX_DIFF_DEPTH = 64


@dataclass(frozen=True, slots=True)
class SchemaChange:
    """One deterministic schema divergence at a JSON pointer."""

    kind: str
    pointer: str
    detail: str
    breaking: bool


def _properties(schema: dict[str, Any]) -> dict[str, Any]:
    value = schema.get("properties")
    return value if isinstance(value, dict) else {}


def _required(schema: dict[str, Any]) -> set[str]:
    value = schema.get("required")
    if not isinstance(value, list):
        return set()
    return {item for item in value if isinstance(item, str)}


def _enum(schema: dict[str, Any]) -> list[Any] | None:
    value = schema.get("enum")
    return value if isinstance(value, list) else None


def _list_map_keys(schema: dict[str, Any]) -> list[Any] | None:
    value = schema.get("x-kubernetes-list-map-keys")
    return value if isinstance(value, list) else None


def diff_schemas(
    source: Any,
    target: Any,
    pointer: str = "",
    *,
    depth: int = 0,
) -> list[SchemaChange]:
    """Return directional changes from *source* to *target* in stable order."""

    if depth > MAX_DIFF_DEPTH:
        return [
            SchemaChange(
                "depth-limit",
                pointer,
                f"schema exceeds diff depth limit {MAX_DIFF_DEPTH}",
                True,
            )
        ]
    if not isinstance(source, dict) or not isinstance(target, dict):
        if source == target:
            return []
        return [SchemaChange("schema-shape", pointer, "schema node changed shape", True)]

    changes: list[SchemaChange] = []
    source_type = source.get("type")
    target_type = target.get("type")
    type_changed = source_type != target_type
    if type_changed:
        changes.append(
            SchemaChange(
                "type-changed",
                f"{pointer}/type",
                f"stored type {source_type!r} is exposed as {target_type!r}",
                True,
            )
        )

    source_nullable = source.get("nullable", False) is True
    target_nullable = target.get("nullable", False) is True
    if source_nullable and not target_nullable:
        changes.append(
            SchemaChange(
                "nullability-tightened",
                f"{pointer}/nullable",
                "stored null values are no longer accepted",
                True,
            )
        )

    source_preserve = source.get("x-kubernetes-preserve-unknown-fields") is True
    target_preserve = target.get("x-kubernetes-preserve-unknown-fields") is True
    if source_preserve and not target_preserve:
        changes.append(
            SchemaChange(
                "unknown-fields-pruned",
                f"{pointer}/x-kubernetes-preserve-unknown-fields",
                "stored unknown fields are pruned by the target schema",
                True,
            )
        )

    source_properties = _properties(source)
    target_properties = _properties(target)
    for name in sorted(source_properties):
        child_pointer = f"{pointer}/properties/{name}"
        if name not in target_properties:
            changes.append(
                SchemaChange(
                    "property-removed",
                    child_pointer,
                    f"stored property {name!r} is not exposed by the target version",
                    True,
                )
            )
            continue
        changes.extend(
            diff_schemas(
                source_properties[name],
                target_properties[name],
                child_pointer,
                depth=depth + 1,
            )
        )

    source_required = _required(source)
    target_required = _required(target)
    for name in sorted(target_required - source_required):
        changes.append(
            SchemaChange(
                "required-added",
                f"{pointer}/required",
                f"field {name!r} becomes required but stored objects do not guarantee it",
                True,
            )
        )

    source_enum = _enum(source)
    target_enum = _enum(target)
    if target_enum is not None:
        if source_enum is None:
            changes.append(
                SchemaChange(
                    "enum-introduced",
                    f"{pointer}/enum",
                    "an enum is introduced where stored values were unconstrained",
                    True,
                )
            )
        else:
            removed_values = [value for value in source_enum if value not in target_enum]
            if removed_values:
                changes.append(
                    SchemaChange(
                        "enum-narrowed",
                        f"{pointer}/enum",
                        f"enum members removed: {removed_values!r}",
                        False,
                    )
                )

    if "default" in source and "default" in target and source["default"] != target["default"]:
        changes.append(
            SchemaChange(
                "default-changed",
                f"{pointer}/default",
                f"default changed from {source['default']!r} to {target['default']!r}",
                False,
            )
        )

    source_format = source.get("format")
    target_format = target.get("format")
    if source_format != target_format and (source_format is not None or target_format is not None):
        changes.append(
            SchemaChange(
                "format-changed",
                f"{pointer}/format",
                f"format changed from {source_format!r} to {target_format!r}",
                False,
            )
        )

    source_additional = source.get("additionalProperties")
    target_additional = target.get("additionalProperties")
    if source_additional is True and target_additional is False:
        changes.append(
            SchemaChange(
                "additional-properties-closed",
                f"{pointer}/additionalProperties",
                "previously retained additional properties are now rejected or pruned",
                True,
            )
        )
    elif source_additional is False and isinstance(target_additional, dict):
        pass
    elif isinstance(source_additional, dict) and target_additional is False:
        changes.append(
            SchemaChange(
                "additional-properties-tightened",
                f"{pointer}/additionalProperties",
                "additional properties that matched a schema are now rejected",
                False,
            )
        )
    elif isinstance(source_additional, dict) and isinstance(target_additional, dict):
        changes.extend(
            diff_schemas(
                source_additional,
                target_additional,
                f"{pointer}/additionalProperties",
                depth=depth + 1,
            )
        )

    source_items = source.get("items")
    target_items = target.get("items")
    if isinstance(source_items, dict) and isinstance(target_items, dict):
        changes.extend(
            diff_schemas(source_items, target_items, f"{pointer}/items", depth=depth + 1)
        )
    elif isinstance(source_items, dict) and target_items is None:
        changes.append(
            SchemaChange(
                "items-schema-removed",
                f"{pointer}/items",
                "item schema was removed from the target version",
                True,
            )
        )
    elif source_items is None and isinstance(target_items, dict):
        changes.append(
            SchemaChange(
                "items-schema-added",
                f"{pointer}/items",
                "item constraints were added to an unconstrained stored array",
                False,
            )
        )

    source_list_type = source.get("x-kubernetes-list-type")
    target_list_type = target.get("x-kubernetes-list-type")
    if source_list_type != target_list_type:
        changes.append(
            SchemaChange(
                "list-type-changed",
                f"{pointer}/x-kubernetes-list-type",
                f"list type changed from {source_list_type!r} to {target_list_type!r}",
                False,
            )
        )
    if _list_map_keys(source) != _list_map_keys(target):
        changes.append(
            SchemaChange(
                "list-map-keys-changed",
                f"{pointer}/x-kubernetes-list-map-keys",
                "list map keys changed, altering merge and patch identity",
                False,
            )
        )

    return changes
