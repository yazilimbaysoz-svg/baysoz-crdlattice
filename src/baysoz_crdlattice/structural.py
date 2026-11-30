# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>
"""Structural-schema and defaulting validation for apiextensions v1 CRDs."""

from __future__ import annotations

from typing import Any

from baysoz_crdlattice.model import Emit

VALID_TYPES = frozenset({"object", "array", "string", "number", "integer", "boolean", "null"})
VALID_LIST_TYPES = frozenset({"atomic", "set", "map"})
UNITYPED_EXTENSIONS = (
    "x-kubernetes-int-or-string",
    "x-kubernetes-preserve-unknown-fields",
    "x-kubernetes-embedded-resource",
)
MAX_SCHEMA_DEPTH = 64


def _is_object(value: Any) -> bool:
    return isinstance(value, dict)


def _is_scalar_schema(schema: Any) -> bool:
    if not _is_object(schema):
        return False
    schema_type = schema.get("type")
    if schema_type in {"string", "integer", "number", "boolean"}:
        return True
    return schema.get("x-kubernetes-int-or-string") is True


def _type_matches(schema_type: Any, value: Any) -> bool:
    match schema_type:
        case "object":
            return isinstance(value, dict)
        case "array":
            return isinstance(value, list)
        case "string":
            return isinstance(value, str)
        case "integer":
            return isinstance(value, int) and not isinstance(value, bool)
        case "number":
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        case "boolean":
            return isinstance(value, bool)
        case "null":
            return value is None
        case _:
            return True


def _validate_default(schema: dict[str, Any], pointer: str, emit: Emit) -> None:
    if "default" not in schema:
        return
    default = schema["default"]
    schema_type = schema.get("type")
    if schema_type is not None and not _type_matches(schema_type, default):
        emit(
            "CRD015",
            f"default value {default!r} does not match declared type {schema_type!r}",
            f"{pointer}/default",
            f"path={pointer}/default type={schema_type}",
        )
        return
    if default is None and schema.get("nullable") is False:
        emit(
            "CRD015",
            "default null is rejected because nullable is false",
            f"{pointer}/default",
            f"path={pointer}/default",
        )
        return
    enum = schema.get("enum")
    if isinstance(enum, list) and default not in enum:
        emit(
            "CRD015",
            "default value is not a member of the declared enum",
            f"{pointer}/default",
            f"default={default!r} enum={enum!r}",
        )


def _validate_cel(schema: dict[str, Any], pointer: str, emit: Emit) -> None:
    if "x-kubernetes-validations" not in schema:
        return
    validations = schema["x-kubernetes-validations"]
    if not isinstance(validations, list) or not validations:
        emit(
            "CRD016",
            "x-kubernetes-validations must be a non-empty list",
            f"{pointer}/x-kubernetes-validations",
            "expected=[{rule: <cel>}]",
        )
        return
    allowed = frozenset(
        {"rule", "message", "messageExpression", "reason", "fieldPath", "optionalOldSelf"}
    )
    for index, validation in enumerate(validations):
        validation_pointer = f"{pointer}/x-kubernetes-validations/{index}"
        if not isinstance(validation, dict):
            emit(
                "CRD016",
                "validation entry must be an object",
                validation_pointer,
                "entry is not a mapping",
            )
            continue
        rule = validation.get("rule")
        if not isinstance(rule, str) or not rule.strip():
            emit(
                "CRD016",
                "validation rule must be a non-empty string",
                f"{validation_pointer}/rule",
                "",
            )
        unknown = sorted(set(validation) - allowed)
        if unknown:
            emit(
                "CRD016",
                f"validation entry has unsupported fields: {', '.join(unknown)}",
                validation_pointer,
                f"unsupported={unknown!r}",
            )
        for field in ("message", "messageExpression", "reason", "fieldPath"):
            if field in validation and not isinstance(validation[field], str):
                emit(
                    "CRD016",
                    f"validation {field} must be a string",
                    f"{validation_pointer}/{field}",
                    "",
                )


def _validate_list_metadata(schema: dict[str, Any], pointer: str, emit: Emit) -> None:
    list_type = schema.get("x-kubernetes-list-type")
    if list_type is not None and list_type not in VALID_LIST_TYPES:
        emit(
            "CRD013",
            f"x-kubernetes-list-type must be one of {sorted(VALID_LIST_TYPES)}",
            f"{pointer}/x-kubernetes-list-type",
            f"value={list_type!r}",
        )
        return
    keys = schema.get("x-kubernetes-list-map-keys")
    if keys is None:
        if list_type == "map":
            emit(
                "CRD024",
                "list-type map requires at least one list-map key",
                f"{pointer}/x-kubernetes-list-type",
                f"path={pointer}",
            )
        return
    if list_type != "map":
        emit(
            "CRD025",
            "x-kubernetes-list-map-keys is only meaningful with x-kubernetes-list-type: map",
            f"{pointer}/x-kubernetes-list-map-keys",
            f"list-type={list_type!r}",
        )
    if not isinstance(keys, list) or not keys:
        emit(
            "CRD024",
            "x-kubernetes-list-map-keys must be a non-empty list of strings",
            f"{pointer}/x-kubernetes-list-map-keys",
            "",
        )
        return
    if any(not isinstance(key, str) or not key for key in keys):
        emit(
            "CRD024",
            "every list-map key must be a non-empty string",
            f"{pointer}/x-kubernetes-list-map-keys",
            f"keys={keys!r}",
        )
        return
    if len(set(keys)) != len(keys):
        emit(
            "CRD024",
            "list-map keys must be unique",
            f"{pointer}/x-kubernetes-list-map-keys",
            f"keys={keys!r}",
        )
        return
    items = schema.get("items")
    properties = items.get("properties") if isinstance(items, dict) else None
    if not isinstance(properties, dict):
        emit(
            "CRD024",
            "list-map keys require an items schema with properties",
            f"{pointer}/x-kubernetes-list-map-keys",
            "",
        )
        return
    for key in keys:
        if key not in properties:
            emit(
                "CRD024",
                f"list-map key {key!r} is not present in items.properties",
                f"{pointer}/x-kubernetes-list-map-keys",
                f"key={key}",
            )
        elif not _is_scalar_schema(properties[key]):
            emit(
                "CRD024",
                f"list-map key {key!r} must reference a scalar property",
                f"{pointer}/x-kubernetes-list-map-keys",
                f"key={key}",
            )


def validate_schema(
    schema: Any,
    pointer: str,
    emit: Emit,
    *,
    depth: int = 0,
    is_root: bool = False,
) -> None:
    """Validate one OpenAPI v3 schema subtree and recurse deterministically."""

    if depth > MAX_SCHEMA_DEPTH:
        emit(
            "CRD026",
            f"schema exceeds the maximum analysis depth of {MAX_SCHEMA_DEPTH}",
            pointer,
            f"depth={depth}",
        )
        return
    if not isinstance(schema, dict):
        emit("CRD013", "schema node must be a mapping", pointer, f"got={type(schema).__name__}")
        return

    if "$ref" in schema:
        emit("CRD013", "$ref is not allowed in a structural schema", f"{pointer}/$ref", "")

    schema_type = schema.get("type")
    if schema_type is None:
        if not any(schema.get(extension) is True for extension in UNITYPED_EXTENSIONS):
            emit(
                "CRD013",
                "schema node must declare a type or an x-kubernetes untyped extension",
                pointer,
                f"path={pointer}",
            )
    elif schema_type not in VALID_TYPES:
        emit(
            "CRD013",
            f"unsupported schema type {schema_type!r}",
            f"{pointer}/type",
            f"value={schema_type!r}",
        )

    if is_root and schema_type != "object":
        emit(
            "CRD013",
            "root schema must declare type: object",
            f"{pointer}/type",
            f"type={schema_type!r}",
        )

    if schema.get("x-kubernetes-embedded-resource") is True and schema_type != "object":
        emit(
            "CRD013",
            "x-kubernetes-embedded-resource requires type: object",
            pointer,
            f"type={schema_type!r}",
        )

    properties = schema.get("properties")
    if properties is not None:
        if not isinstance(properties, dict):
            emit("CRD013", "properties must be a mapping", f"{pointer}/properties", "")
        else:
            for name, child in properties.items():
                validate_schema(
                    child,
                    f"{pointer}/properties/{name}",
                    emit,
                    depth=depth + 1,
                )

    items = schema.get("items")
    if items is not None:
        if not isinstance(items, dict):
            emit("CRD013", "items must be a single schema mapping", f"{pointer}/items", "")
        else:
            validate_schema(items, f"{pointer}/items", emit, depth=depth + 1)
    elif schema_type == "array":
        emit("CRD013", "array schema must declare items", f"{pointer}/items", "")

    additional = schema.get("additionalProperties")
    if additional is not None:
        if additional is True:
            emit(
                "CRD013",
                "additionalProperties: true is not structural; use "
                "x-kubernetes-preserve-unknown-fields for deliberate retention",
                f"{pointer}/additionalProperties",
                "",
            )
        elif isinstance(additional, dict):
            validate_schema(
                additional,
                f"{pointer}/additionalProperties",
                emit,
                depth=depth + 1,
            )
        elif additional is not False:
            emit(
                "CRD013",
                "additionalProperties must be false or a schema mapping",
                f"{pointer}/additionalProperties",
                f"got={type(additional).__name__}",
            )

    required = schema.get("required")
    if required is not None:
        if not isinstance(required, list) or any(not isinstance(item, str) for item in required):
            emit("CRD013", "required must be a list of strings", f"{pointer}/required", "")
        elif len(set(required)) != len(required):
            emit("CRD013", "required entries must be unique", f"{pointer}/required", "")

    enum = schema.get("enum")
    if enum is not None and (not isinstance(enum, list) or not enum):
        emit("CRD013", "enum must be a non-empty list", f"{pointer}/enum", "")

    nullable = schema.get("nullable")
    if nullable is not None and not isinstance(nullable, bool):
        emit("CRD013", "nullable must be a boolean", f"{pointer}/nullable", "")

    preserve = schema.get("x-kubernetes-preserve-unknown-fields")
    if preserve is not None and not isinstance(preserve, bool):
        emit(
            "CRD013",
            "x-kubernetes-preserve-unknown-fields must be a boolean",
            f"{pointer}/x-kubernetes-preserve-unknown-fields",
            "",
        )

    _validate_list_metadata(schema, pointer, emit)
    _validate_cel(schema, pointer, emit)
    _validate_default(schema, pointer, emit)
