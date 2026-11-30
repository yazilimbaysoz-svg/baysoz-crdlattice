# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>

from __future__ import annotations

import base64
from copy import deepcopy
from typing import Any

from tests.support import rule_ids, schema_with, version

CA_BUNDLE = base64.b64encode(b"test-ca").decode("ascii")


def webhook_conversion(**overrides: Any) -> dict[str, Any]:
    client_config: dict[str, Any] = {
        "service": {
            "namespace": "platform-system",
            "name": "converter",
            "port": 443,
            "path": "/convert",
        },
        "caBundle": CA_BUNDLE,
    }
    webhook: dict[str, Any] = {
        "conversionReviewVersions": ["v1"],
        "clientConfig": client_config,
    }
    for key, value in overrides.items():
        if key in webhook:
            webhook[key] = value
        else:
            client_config[key] = value
    return {"strategy": "Webhook", "webhook": webhook}


def test_valid_service_webhook(base: dict[str, Any], scan_one) -> None:
    base["spec"]["conversion"] = webhook_conversion()
    report = scan_one(base)
    assert rule_ids(report) == []


def test_valid_url_webhook(base: dict[str, Any], scan_one) -> None:
    conversion = webhook_conversion()
    conversion["webhook"]["clientConfig"] = {
        "url": "https://converter.example.com/convert",
    }
    base["spec"]["conversion"] = conversion
    report = scan_one(base)
    assert rule_ids(report) == []


def test_invalid_strategy(base: dict[str, Any], scan_one) -> None:
    base["spec"]["conversion"] = {"strategy": "Custom"}
    report = scan_one(base)
    assert "CRD010" in rule_ids(report)


def test_webhook_block_missing(base: dict[str, Any], scan_one) -> None:
    base["spec"]["conversion"] = {"strategy": "Webhook"}
    report = scan_one(base)
    assert "CRD011" in rule_ids(report)


def test_review_versions_missing(base: dict[str, Any], scan_one) -> None:
    conversion = webhook_conversion()
    del conversion["webhook"]["conversionReviewVersions"]
    base["spec"]["conversion"] = conversion
    report = scan_one(base)
    assert "CRD011" in rule_ids(report)


def test_review_versions_exclude_v1(base: dict[str, Any], scan_one) -> None:
    base["spec"]["conversion"] = webhook_conversion(conversionReviewVersions=["v1beta1"])
    report = scan_one(base)
    assert "CRD012" in rule_ids(report)


def test_both_url_and_service(base: dict[str, Any], scan_one) -> None:
    conversion = webhook_conversion()
    conversion["webhook"]["clientConfig"]["url"] = "https://converter.example.com"
    base["spec"]["conversion"] = conversion
    report = scan_one(base)
    assert "CRD011" in rule_ids(report)


def test_neither_url_nor_service(base: dict[str, Any], scan_one) -> None:
    conversion = webhook_conversion()
    conversion["webhook"]["clientConfig"] = {"caBundle": CA_BUNDLE}
    base["spec"]["conversion"] = conversion
    report = scan_one(base)
    assert "CRD011" in rule_ids(report)


def test_insecure_url(base: dict[str, Any], scan_one) -> None:
    conversion = webhook_conversion()
    conversion["webhook"]["clientConfig"] = {"url": "http://converter.example.com"}
    base["spec"]["conversion"] = conversion
    report = scan_one(base)
    assert "CRD011" in rule_ids(report)


def test_url_without_host(base: dict[str, Any], scan_one) -> None:
    conversion = webhook_conversion()
    conversion["webhook"]["clientConfig"] = {"url": "https:///convert"}
    base["spec"]["conversion"] = conversion
    report = scan_one(base)
    assert "CRD011" in rule_ids(report)


def test_invalid_service_fields(base: dict[str, Any], scan_one) -> None:
    conversion = webhook_conversion()
    conversion["webhook"]["clientConfig"]["service"] = {
        "namespace": "",
        "name": "",
        "port": 70000,
        "path": "convert",
    }
    base["spec"]["conversion"] = conversion
    report = scan_one(base)
    findings = [item for item in report.findings if item.rule_id == "CRD011"]
    assert len(findings) == 4


def test_boolean_port_is_invalid(base: dict[str, Any], scan_one) -> None:
    conversion = webhook_conversion()
    conversion["webhook"]["clientConfig"]["service"]["port"] = True
    base["spec"]["conversion"] = conversion
    report = scan_one(base)
    assert "CRD011" in rule_ids(report)


def test_invalid_ca_bundle(base: dict[str, Any], scan_one) -> None:
    base["spec"]["conversion"] = webhook_conversion(caBundle="not-base64!!!")
    report = scan_one(base)
    assert "CRD011" in rule_ids(report)


def test_empty_ca_bundle(base: dict[str, Any], scan_one) -> None:
    base["spec"]["conversion"] = webhook_conversion(caBundle="")
    report = scan_one(base)
    assert "CRD011" in rule_ids(report)


def test_breaking_schema_change_with_webhook(base: dict[str, Any], scan_one) -> None:
    base["spec"]["conversion"] = webhook_conversion()
    target_schema = schema_with(
        properties={
            "spec": schema_with(
                properties={"size": {"type": "string"}},
            )
        }
    )
    target_schema["properties"]["spec"]["required"] = ["size"]
    base["spec"]["versions"].append(version("v2", storage=False, schema=target_schema))
    report = scan_one(base)
    codes = rule_ids(report)
    assert "CRD018" in codes


def test_risky_schema_change_with_webhook(base: dict[str, Any], scan_one) -> None:
    base["spec"]["versions"][0]["schema"]["openAPIV3Schema"] = schema_with(
        properties={
            "spec": schema_with(
                properties={
                    "mode": {
                        "type": "string",
                        "enum": ["a", "b", "c"],
                        "default": "a",
                    }
                }
            )
        }
    )
    base["spec"]["conversion"] = webhook_conversion()
    target_schema = deepcopy(base["spec"]["versions"][0]["schema"]["openAPIV3Schema"])
    target_schema["properties"]["spec"]["properties"]["mode"]["enum"] = ["a", "b"]
    target_schema["properties"]["spec"]["properties"]["mode"]["default"] = "b"
    base["spec"]["versions"].append(version("v2", storage=False, schema=target_schema))
    report = scan_one(base)
    codes = rule_ids(report)
    assert "CRD019" in codes
    assert "CRD018" not in codes


def test_unserved_version_is_not_compared(base: dict[str, Any], scan_one) -> None:
    base["spec"]["conversion"] = webhook_conversion()
    target_schema = schema_with(
        properties={"spec": schema_with(properties={"x": {"type": "string"}})}
    )
    base["spec"]["versions"].append(
        version("v2", served=False, storage=False, schema=target_schema)
    )
    report = scan_one(base)
    assert "CRD018" not in rule_ids(report)
    assert "CRD019" not in rule_ids(report)
