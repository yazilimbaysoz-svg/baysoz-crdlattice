# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from baysoz_crdlattice.loader import InputError
from baysoz_crdlattice.scanner import scan_paths
from tests.support import rule_ids


def test_base_crd_is_clean(base: dict[str, Any], scan_one) -> None:
    report = scan_one(base)
    assert rule_ids(report) == []
    assert report.crd_names == ["widgets.example.com"]


def test_metadata_name_mismatch(base: dict[str, Any], scan_one) -> None:
    base["metadata"]["name"] = "gadgets.example.com"
    report = scan_one(base)
    assert "CRD001" in rule_ids(report)


def test_missing_metadata_name(base: dict[str, Any], scan_one) -> None:
    del base["metadata"]["name"]
    report = scan_one(base)
    assert "CRD001" in rule_ids(report)


def test_non_string_metadata_name(base: dict[str, Any], scan_one) -> None:
    base["metadata"]["name"] = 42
    report = scan_one(base)
    assert "CRD001" in rule_ids(report)


def test_missing_metadata_mapping(base: dict[str, Any], scan_one) -> None:
    del base["metadata"]
    report = scan_one(base)
    assert "CRD001" in rule_ids(report)


def test_invalid_group(base: dict[str, Any], scan_one) -> None:
    base["spec"]["group"] = "Example.COM"
    report = scan_one(base)
    assert "CRD002" in rule_ids(report)


def test_missing_group(base: dict[str, Any], scan_one) -> None:
    del base["spec"]["group"]
    report = scan_one(base)
    assert "CRD002" in rule_ids(report)


def test_invalid_plural_and_kind(base: dict[str, Any], scan_one) -> None:
    base["spec"]["names"]["plural"] = "Widgets"
    base["spec"]["names"]["kind"] = "widget"
    report = scan_one(base)
    findings = [item for item in report.findings if item.rule_id == "CRD003"]
    assert len(findings) >= 2


def test_non_string_name_field(base: dict[str, Any], scan_one) -> None:
    base["spec"]["names"]["singular"] = 42
    report = scan_one(base)
    assert "CRD003" in rule_ids(report)


def test_short_name_validation_and_duplicates(base: dict[str, Any], scan_one) -> None:
    base["spec"]["names"]["shortNames"] = ["wdg", "Bad_Name", "wdg"]
    report = scan_one(base)
    findings = [item for item in report.findings if item.rule_id == "CRD003"]
    assert len(findings) == 2


def test_categories_validation_and_reserved_all(base: dict[str, Any], scan_one) -> None:
    base["spec"]["names"]["categories"] = ["all", "Bad_Cat", "platform", "platform"]
    report = scan_one(base)
    codes = rule_ids(report)
    assert "CRD004" in codes
    assert codes.count("CRD003") == 2


def test_short_names_must_be_list(base: dict[str, Any], scan_one) -> None:
    base["spec"]["names"]["shortNames"] = "wdg"
    report = scan_one(base)
    assert "CRD003" in rule_ids(report)


def test_list_kind_mismatch(base: dict[str, Any], scan_one) -> None:
    base["spec"]["names"]["listKind"] = "WidgetCollection"
    report = scan_one(base)
    assert "CRD023" in rule_ids(report)


def test_invalid_scope(base: dict[str, Any], scan_one) -> None:
    base["spec"]["scope"] = "Global"
    report = scan_one(base)
    assert "CRD027" in rule_ids(report)


def test_missing_scope(base: dict[str, Any], scan_one) -> None:
    del base["spec"]["scope"]
    report = scan_one(base)
    assert "CRD027" in rule_ids(report)


def test_v1beta1_is_rejected(base: dict[str, Any], scan_one) -> None:
    base["apiVersion"] = "apiextensions.k8s.io/v1beta1"
    report = scan_one(base)
    assert "CRD009" in rule_ids(report)


def test_list_resource_is_unwrapped(base: dict[str, Any], scan_one) -> None:
    report = scan_one({"apiVersion": "v1", "kind": "List", "items": [base]})
    assert report.crd_names == ["widgets.example.com"]
    assert rule_ids(report) == []


def test_non_crd_input_is_rejected(scan_one) -> None:
    with pytest.raises(InputError, match="no CustomResourceDefinition"):
        scan_one({"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "x"}})


def test_directory_scan_is_recursive_and_deterministic(
    base: dict[str, Any], tmp_path: Path
) -> None:
    nested = tmp_path / "nested"
    nested.mkdir()
    (tmp_path / "b.yaml").write_text(yaml.safe_dump(base, sort_keys=False), encoding="utf-8")
    (nested / "a.yml").write_text(yaml.safe_dump(base, sort_keys=False), encoding="utf-8")
    (tmp_path / "ignore.txt").write_text("not a manifest", encoding="utf-8")
    report = scan_paths([tmp_path])
    assert report.crd_names == ["widgets.example.com"]
    assert report.sources == [str(tmp_path / "b.yaml"), str(nested / "a.yml")]


def test_empty_directory_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="no YAML or JSON manifests"):
        scan_paths([tmp_path])
