# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from baysoz_crdlattice.loader import InputError, load_text
from baysoz_crdlattice.scanner import scan_paths
from tests.support import rule_ids


def test_null_spec_does_not_crash(scan_one) -> None:
    document = {
        "apiVersion": "apiextensions.k8s.io/v1",
        "kind": "CustomResourceDefinition",
        "metadata": {"name": "widgets.example.com"},
        "spec": None,
    }
    report = scan_one(document)
    codes = rule_ids(report)
    assert "CRD002" in codes
    assert "CRD005" in codes
    assert "CRD027" in codes


def test_versions_as_string_does_not_crash(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"] = "v1"
    report = scan_one(base)
    assert "CRD005" in rule_ids(report)


def test_version_items_are_filtered(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"] = ["v1", 42, None]
    report = scan_one(base)
    assert "CRD005" in rule_ids(report)


def test_names_as_string_does_not_crash(base: dict[str, Any], scan_one) -> None:
    base["spec"]["names"] = "widgets"
    report = scan_one(base)
    assert "CRD003" in rule_ids(report)


def test_conversion_webhook_client_config_as_string(base: dict[str, Any], scan_one) -> None:
    base["spec"]["conversion"] = {
        "strategy": "Webhook",
        "webhook": {"conversionReviewVersions": ["v1"], "clientConfig": "bad"},
    }
    report = scan_one(base)
    assert "CRD011" in rule_ids(report)


def test_conversion_webhook_as_string(base: dict[str, Any], scan_one) -> None:
    base["spec"]["conversion"] = {"strategy": "Webhook", "webhook": "bad"}
    report = scan_one(base)
    assert "CRD011" in rule_ids(report)


def test_schema_property_null_is_rejected(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"][0]["schema"]["openAPIV3Schema"] = {
        "type": "object",
        "properties": {"spec": None},
    }
    report = scan_one(base)
    assert "CRD013" in rule_ids(report)


def test_boolean_default_for_integer_is_rejected(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"][0]["schema"]["openAPIV3Schema"] = {
        "type": "object",
        "properties": {"size": {"type": "integer", "default": True}},
    }
    report = scan_one(base)
    assert "CRD015" in rule_ids(report)


def test_float_default_for_integer_is_rejected(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"][0]["schema"]["openAPIV3Schema"] = {
        "type": "object",
        "properties": {"size": {"type": "integer", "default": 1.5}},
    }
    report = scan_one(base)
    assert "CRD015" in rule_ids(report)


def test_list_with_invalid_items_is_rejected(scan_one) -> None:
    with pytest.raises(InputError, match="no CustomResourceDefinition"):
        scan_one({"apiVersion": "v1", "kind": "List", "items": "not-a-list"})


def test_list_with_mixed_items(base: dict[str, Any], scan_one) -> None:
    report = scan_one(
        {
            "apiVersion": "v1",
            "kind": "List",
            "items": ["bad", base, {"apiVersion": "v1", "kind": "ConfigMap"}],
        }
    )
    assert report.crd_names == ["widgets.example.com"]


def test_duplicate_keys_are_rejected() -> None:
    text = (
        "apiVersion: apiextensions.k8s.io/v1\n"
        "kind: CustomResourceDefinition\n"
        "metadata:\n"
        "  name: widgets.example.com\n"
        "spec:\n"
        "  group: example.com\n"
        "  group: evil.example.com\n"
    )
    with pytest.raises(InputError, match="duplicate mapping key"):
        load_text(text, source="duplicate.yaml")


def test_nested_alias_schema_is_safe(tmp_path: Path) -> None:
    text = """
apiVersion: apiextensions.k8s.io/v1
kind: CustomResourceDefinition
metadata:
  name: widgets.example.com
spec:
  group: example.com
  names:
    plural: widgets
    singular: widget
    kind: Widget
    listKind: WidgetList
  scope: Namespaced
  versions:
    - name: v1
      served: true
      storage: true
      schema:
        openAPIV3Schema:
          type: object
          properties:
            spec: &shared
              type: object
              properties:
                name:
                  type: string
            status: *shared
"""
    path = tmp_path / "alias.yaml"
    path.write_text(text, encoding="utf-8")
    report = scan_paths([path])
    assert report.crd_names == ["widgets.example.com"]
    assert "CRD013" not in rule_ids(report)
