# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>

from __future__ import annotations

import base64
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from baysoz_crdlattice.loader import InputError
from tests.support import rule_ids, schema_with, version

CA_BUNDLE = base64.b64encode(b"ca").decode("ascii")


def webhook() -> dict[str, Any]:
    return {
        "strategy": "Webhook",
        "webhook": {
            "conversionReviewVersions": ["v1"],
            "clientConfig": {
                "service": {"namespace": "platform", "name": "converter", "port": 443},
                "caBundle": CA_BUNDLE,
            },
        },
    }


def test_identical_documents_are_clean(base: dict[str, Any], diff_docs) -> None:
    report = diff_docs(base, deepcopy(base))
    assert rule_ids(report) == []


def test_removed_crd(base: dict[str, Any], diff_docs) -> None:
    candidate = {"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "empty"}}
    report = diff_docs(base, candidate)
    assert "CRD101" in rule_ids(report)


def test_new_crd(base: dict[str, Any], diff_docs) -> None:
    baseline = {"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "empty"}}
    report = diff_docs(baseline, base)
    assert "CRD107" in rule_ids(report)


def test_directory_diff(base: dict[str, Any], tmp_path: Path) -> None:
    import yaml

    from baysoz_crdlattice.scanner import diff_paths

    baseline_dir = tmp_path / "baseline"
    candidate_dir = tmp_path / "candidate"
    baseline_dir.mkdir()
    candidate_dir.mkdir()
    baseline = deepcopy(base)
    baseline["spec"]["conversion"] = webhook()
    baseline["spec"]["versions"].append(version("v2", storage=False))
    candidate = deepcopy(baseline)
    del candidate["spec"]["conversion"]
    (baseline_dir / "widgets.yaml").write_text(
        yaml.safe_dump(baseline, sort_keys=False), encoding="utf-8"
    )
    (candidate_dir / "widgets.yaml").write_text(
        yaml.safe_dump(candidate, sort_keys=False), encoding="utf-8"
    )
    report = diff_paths(baseline_dir, candidate_dir)
    assert report.crd_names == ["widgets.example.com"]


def test_served_version_removed(base: dict[str, Any], diff_docs) -> None:
    baseline = deepcopy(base)
    baseline["spec"]["versions"].append(version("v2", storage=False))
    candidate = deepcopy(base)
    report = diff_docs(baseline, candidate)
    assert "CRD102" in rule_ids(report)


def test_served_version_unserved(base: dict[str, Any], diff_docs) -> None:
    baseline = deepcopy(base)
    baseline["spec"]["versions"].append(version("v2", storage=False))
    candidate = deepcopy(baseline)
    candidate["spec"]["versions"][1]["served"] = False
    report = diff_docs(baseline, candidate)
    assert "CRD102" in rule_ids(report)


def test_storage_version_changed(base: dict[str, Any], diff_docs) -> None:
    baseline = deepcopy(base)
    baseline["spec"]["versions"].append(version("v2", storage=False))
    candidate = deepcopy(baseline)
    candidate["spec"]["versions"][0]["storage"] = False
    candidate["spec"]["versions"][1]["storage"] = True
    report = diff_docs(baseline, candidate)
    assert "CRD103" in rule_ids(report)


def test_conversion_webhook_removed(base: dict[str, Any], diff_docs) -> None:
    baseline = deepcopy(base)
    baseline["spec"]["conversion"] = webhook()
    baseline["spec"]["versions"].append(version("v2", storage=False))
    candidate = deepcopy(baseline)
    del candidate["spec"]["conversion"]
    report = diff_docs(baseline, candidate)
    assert "CRD104" in rule_ids(report)


def test_conversion_removed_single_version_is_allowed(base: dict[str, Any], diff_docs) -> None:
    baseline = deepcopy(base)
    baseline["spec"]["conversion"] = webhook()
    candidate = deepcopy(base)
    report = diff_docs(baseline, candidate)
    assert "CRD104" not in rule_ids(report)


def test_conversion_removed_with_version_removal_is_allowed(
    base: dict[str, Any], diff_docs
) -> None:
    baseline = deepcopy(base)
    baseline["spec"]["conversion"] = webhook()
    baseline["spec"]["versions"].append(version("v2", storage=False))
    candidate = deepcopy(base)
    report = diff_docs(baseline, candidate)
    assert "CRD104" not in rule_ids(report)


def test_breaking_storage_schema_change(base: dict[str, Any], diff_docs) -> None:
    baseline = deepcopy(base)
    baseline["spec"]["versions"][0]["schema"]["openAPIV3Schema"] = schema_with(
        properties={"spec": schema_with(properties={"size": {"type": "integer"}})}
    )
    candidate = deepcopy(baseline)
    candidate["spec"]["versions"][0]["schema"]["openAPIV3Schema"] = schema_with(
        properties={"spec": schema_with(properties={"size": {"type": "string"}})}
    )
    report = diff_docs(baseline, candidate)
    assert "CRD105" in rule_ids(report)


def test_risky_storage_schema_change(base: dict[str, Any], diff_docs) -> None:
    baseline = deepcopy(base)
    baseline["spec"]["versions"][0]["schema"]["openAPIV3Schema"] = schema_with(
        properties={
            "spec": schema_with(properties={"mode": {"type": "string", "enum": ["a", "b", "c"]}})
        }
    )
    candidate = deepcopy(baseline)
    candidate["spec"]["versions"][0]["schema"]["openAPIV3Schema"]["properties"]["spec"][
        "properties"
    ]["mode"]["enum"] = ["a", "b"]
    report = diff_docs(baseline, candidate)
    assert "CRD106" in rule_ids(report)


def test_non_storage_version_schema_change_is_compared(base: dict[str, Any], diff_docs) -> None:
    baseline = deepcopy(base)
    baseline["spec"]["versions"].append(
        version(
            "v2",
            storage=False,
            schema=schema_with(
                properties={"spec": schema_with(properties={"size": {"type": "integer"}})}
            ),
        )
    )
    candidate = deepcopy(baseline)
    candidate["spec"]["versions"][1]["schema"]["openAPIV3Schema"] = schema_with(
        properties={"spec": schema_with(properties={"size": {"type": "string"}})}
    )
    report = diff_docs(baseline, candidate)
    assert "CRD105" in rule_ids(report)


def test_duplicate_crd_names_are_rejected(base: dict[str, Any], diff_docs) -> None:
    duplicate = deepcopy(base)
    candidate = {
        "apiVersion": "v1",
        "kind": "List",
        "items": [base, duplicate],
    }
    with pytest.raises(InputError, match="duplicate CRD names"):
        diff_docs(base, candidate)


def test_empty_inputs_are_rejected(diff_docs) -> None:
    empty = {"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "empty"}}
    with pytest.raises(InputError, match="no CustomResourceDefinition"):
        diff_docs(empty, empty)
