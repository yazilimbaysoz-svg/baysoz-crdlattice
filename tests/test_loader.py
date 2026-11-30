# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>

from __future__ import annotations

from pathlib import Path

import pytest

from baysoz_crdlattice import loader
from baysoz_crdlattice.loader import InputError, load_file, load_text


def test_multi_document_loads_and_keeps_line_pointers() -> None:
    documents = load_text(
        """
apiVersion: v1
kind: ConfigMap
metadata:
  name: first
---
apiVersion: apiextensions.k8s.io/v1
kind: CustomResourceDefinition
metadata:
  name: widgets.example.com
spec:
  versions:
    - name: v1
""".lstrip(),
        source="multi.yaml",
    )
    assert len(documents) == 2
    crd = documents[1]
    assert crd.index == 1
    assert crd.data["metadata"]["name"] == "widgets.example.com"
    assert crd.line_for("/spec/versions/0/name") == 12
    assert crd.line_for("/spec/versions/0/name/missing") == 12
    assert crd.line_for("/metadata/name") == 9


def test_empty_documents_are_skipped() -> None:
    documents = load_text("---\n---\na: 1\n---\n")
    assert len(documents) == 1
    assert documents[0].data == {"a": 1}


def test_scalar_types_are_preserved() -> None:
    documents = load_text("a: true\nb: 1\nc: 1.5\nd: null\ne: hello\n")
    assert documents[0].data == {"a": True, "b": 1, "c": 1.5, "d": None, "e": "hello"}


def test_invalid_yaml_is_rejected_with_line() -> None:
    with pytest.raises(InputError, match="invalid YAML"):
        load_text("a: [1, 2\n", source="broken.yaml")


def test_duplicate_mapping_keys_are_rejected() -> None:
    with pytest.raises(InputError, match="duplicate mapping key"):
        load_text("spec:\n  group: example.com\n  group: evil.example\n")


def test_recursive_aliases_are_rejected() -> None:
    with pytest.raises(InputError, match="recursive YAML aliases"):
        load_text("a: &anchor\n  b: *anchor\n")


def test_alias_expansion_bomb_is_rejected() -> None:
    lines = ["a0: &a0 [1, 2, 3, 4]"]
    for level in range(1, 13):
        previous = f"a{level - 1}"
        current = f"a{level}"
        lines.append(f"{current}: &{current} [*{previous}, *{previous}, *{previous}, *{previous}]")
    with pytest.raises(InputError, match="safety budget"):
        load_text("\n".join(lines) + "\n")


def test_nesting_depth_is_rejected() -> None:
    lines = [f"{'  ' * depth}a:" for depth in range(300)]
    lines.append(f"{'  ' * 300}1")
    with pytest.raises(InputError, match="nesting depth"):
        load_text("\n".join(lines) + "\n")


def test_load_file_rejects_non_utf8(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(InputError, match="not valid UTF-8"):
        load_file(path)


def test_load_file_rejects_oversize(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = tmp_path / "big.yaml"
    path.write_text("a: 1\n" * 100, encoding="utf-8")
    monkeypatch.setattr(loader, "MAX_BYTES", 10)
    with pytest.raises(InputError, match="exceeds"):
        load_file(path)


def test_load_file_missing_path(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="cannot stat file"):
        load_file(tmp_path / "missing.yaml")


def test_load_file_directory(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="cannot read file"):
        load_file(tmp_path)


def test_merge_keys_are_supported() -> None:
    documents = load_text(
        """
defaults: &defaults
  group: example.com
  scope: Namespaced
spec:
  <<: *defaults
  names:
    plural: widgets
""".lstrip()
    )
    data = documents[0].data
    assert data["spec"]["group"] == "example.com"
    assert data["spec"]["scope"] == "Namespaced"
    assert data["spec"]["names"]["plural"] == "widgets"
