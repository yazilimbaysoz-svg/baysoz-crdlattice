# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>
"""Bounded YAML/JSON loading with source-line pointers.

The loader deliberately refuses inputs that could exhaust an offline CI runner:
oversized files, too many documents, excessive nesting, recursive aliases and
expanded alias graphs. It never performs network access.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from baysoz_crdlattice.model import JsonValue, LoadedDocument

MAX_BYTES = 8 * 1024 * 1024
MAX_DOCUMENTS = 512
MAX_UNIQUE_NODES = 200_000
MAX_NESTING_DEPTH = 256
MAX_EXPANSIONS = 500_000


class InputError(ValueError):
    """Raised when input cannot be loaded safely and deterministically."""

    def __init__(self, message: str, *, source: str = "<input>", line: int | None = None) -> None:
        self.message = message
        self.source = source
        self.line = line
        suffix = f":{line}" if line is not None else ""
        super().__init__(f"{source}{suffix}: {message}")


class _BoundedSafeLoader(yaml.SafeLoader):
    """SafeLoader that counts construction work to stop alias expansion bombs."""

    def __init__(self, stream: str) -> None:
        super().__init__(stream)
        self.expansions = 0

    def construct_object(self, node: Node, deep: bool = False) -> Any:
        self.expansions += 1
        if self.expansions > MAX_EXPANSIONS:
            raise InputError(
                "YAML alias expansion exceeds the safety budget",
                line=node.start_mark.line + 1,
            )
        return super().construct_object(node, deep=deep)


def _pointer_token(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


def _index_node(
    node: Node,
    pointer: str,
    out: dict[str, int],
    *,
    depth: int,
    budget: list[int],
) -> None:
    budget[0] += 1
    if budget[0] > MAX_EXPANSIONS:
        raise InputError(
            "YAML pointer indexing exceeds the safety budget",
            line=node.start_mark.line + 1,
        )
    out.setdefault(pointer, node.start_mark.line + 1)
    if depth > MAX_NESTING_DEPTH:
        raise InputError(
            "YAML nesting depth exceeds the safety budget",
            line=node.start_mark.line + 1,
        )
    if isinstance(node, MappingNode):
        for key_node, value_node in node.value:
            key = key_node.value if isinstance(key_node, ScalarNode) else str(key_node.value)
            child = f"{pointer}/{_pointer_token(str(key))}"
            _index_node(
                value_node,
                child,
                out,
                depth=depth + 1,
                budget=budget,
            )
    elif isinstance(node, SequenceNode):
        for index, value_node in enumerate(node.value):
            _index_node(
                value_node,
                f"{pointer}/{index}",
                out,
                depth=depth + 1,
                budget=budget,
            )


def _inspect_node(
    node: Node,
    *,
    depth: int,
    active: set[int],
    seen: set[int],
) -> int:
    if depth > MAX_NESTING_DEPTH:
        raise InputError(
            "YAML nesting depth exceeds the safety budget",
            line=node.start_mark.line + 1,
        )
    identifier = id(node)
    if identifier in active:
        raise InputError(
            "recursive YAML aliases are not supported",
            line=node.start_mark.line + 1,
        )
    if identifier in seen:
        return len(seen)
    seen.add(identifier)
    if len(seen) > MAX_UNIQUE_NODES:
        raise InputError("YAML document contains too many nodes")
    active.add(identifier)
    try:
        if isinstance(node, MappingNode):
            keys: set[str] = set()
            for key_node, value_node in node.value:
                if isinstance(key_node, ScalarNode):
                    key = str(key_node.value)
                    if key != "<<" and key in keys:
                        raise InputError(
                            f"duplicate mapping key {key!r}",
                            line=key_node.start_mark.line + 1,
                        )
                    keys.add(key)
                _inspect_node(key_node, depth=depth + 1, active=active, seen=seen)
                _inspect_node(value_node, depth=depth + 1, active=active, seen=seen)
        elif isinstance(node, SequenceNode):
            for value_node in node.value:
                _inspect_node(value_node, depth=depth + 1, active=active, seen=seen)
    finally:
        active.discard(identifier)
    return len(seen)


def _construct(node: Node, *, source: str) -> JsonValue:
    loader = _BoundedSafeLoader("")
    try:
        data = loader.construct_document(node)
    except InputError as exc:
        raise InputError(exc.message, source=source, line=exc.line) from exc
    finally:
        loader.dispose()
    if isinstance(data, (dict, list, str, int, float, bool)) or data is None:
        return data
    raise InputError(f"unsupported document type: {type(data).__name__}", source=source)


def load_text(text: str, *, source: str = "<input>") -> list[LoadedDocument]:
    """Load every document from *text*, preserving pointer-to-line mappings."""

    if len(text.encode("utf-8", errors="replace")) > MAX_BYTES:
        raise InputError(f"input exceeds {MAX_BYTES} bytes", source=source)
    try:
        nodes = list(yaml.compose_all(text, Loader=yaml.SafeLoader))
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        line = mark.line + 1 if mark is not None else None
        raise InputError(f"invalid YAML: {exc}", source=source, line=line) from exc
    if len(nodes) > MAX_DOCUMENTS:
        raise InputError(f"document count exceeds {MAX_DOCUMENTS}", source=source)

    documents: list[LoadedDocument] = []
    for index, node in enumerate(nodes):
        seen: set[int] = set()
        _inspect_node(node, depth=0, active=set(), seen=seen)
        line_by_pointer: dict[str, int] = {}
        _index_node(node, "", line_by_pointer, depth=0, budget=[0])
        data = _construct(node, source=source)
        if data is None:
            continue
        documents.append(
            LoadedDocument(
                source=source,
                index=index,
                data=data,
                line_by_pointer=line_by_pointer,
                start_line=node.start_mark.line + 1,
            )
        )
    return documents


def load_file(path: Path) -> list[LoadedDocument]:
    """Read a local file with a hard size cap and load its documents."""

    try:
        size = path.stat().st_size
    except OSError as exc:
        raise InputError(f"cannot stat file: {exc.strerror}", source=str(path)) from exc
    if size > MAX_BYTES:
        raise InputError(f"input exceeds {MAX_BYTES} bytes", source=str(path))
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise InputError(f"cannot read file: {exc.strerror}", source=str(path)) from exc
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputError("input is not valid UTF-8", source=str(path), line=exc.start) from exc
    return load_text(text, source=str(path))
