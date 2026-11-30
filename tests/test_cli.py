# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml

from baysoz_crdlattice.cli import main
from tests.support import base_crd


def write(path: Path, document: dict[str, Any]) -> Path:
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    return path


def test_version_flag(capsys) -> None:
    assert main(["--version"]) == 0
    out = capsys.readouterr().out
    assert "crdlattice 1.0.0" in out
    assert "Baysöz Labs" in out
    assert "baysozlabs@proton.me" in out


def test_version_subcommand(capsys) -> None:
    assert main(["version"]) == 0
    out = capsys.readouterr().out
    assert "crdlattice 1.0.0" in out
    assert "baysozlabs@proton.me" in out


def test_top_level_help_attributes_vendor(capsys) -> None:
    assert main(["--help"]) == 0
    out = capsys.readouterr().out
    assert "Baysöz Labs" in out
    assert "baysozlabs@proton.me" in out


def test_scan_help_attributes_vendor(capsys) -> None:
    assert main(["scan", "--help"]) == 0
    out = capsys.readouterr().out
    assert "Baysöz Labs" in out
    assert "baysozlabs@proton.me" in out


def test_no_command_prints_help(capsys) -> None:
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "usage: crdlattice" in out
    assert "Baysöz Labs" in out


def test_clean_scan_text(tmp_path: Path, capsys) -> None:
    path = write(tmp_path / "crd.yaml", base_crd())
    assert main(["scan", str(path)]) == 0
    out = capsys.readouterr().out
    assert "No findings" in out
    assert "findings: 0 error(s), 0 warning(s), 0 note(s)" in out
    assert "Baysöz Labs" in out


def test_failing_scan_exit_code(tmp_path: Path, capsys) -> None:
    document = base_crd()
    document["metadata"]["name"] = "wrong.example.com"
    path = write(tmp_path / "crd.yaml", document)
    assert main(["scan", str(path)]) == 1
    out = capsys.readouterr().out
    assert "CRD001" in out


def test_fail_on_none_never_fails(tmp_path: Path) -> None:
    document = base_crd()
    document["metadata"]["name"] = "wrong.example.com"
    path = write(tmp_path / "crd.yaml", document)
    assert main(["scan", str(path), "--fail-on", "none"]) == 0


def test_fail_on_warning(tmp_path: Path, capsys) -> None:
    document = base_crd()
    document["spec"]["names"]["listKind"] = "WrongList"
    path = write(tmp_path / "crd.yaml", document)
    assert main(["scan", str(path)]) == 0
    assert main(["scan", str(path), "--fail-on", "warning"]) == 1
    capsys.readouterr()


def test_json_output(tmp_path: Path, capsys) -> None:
    document = base_crd()
    document["metadata"]["name"] = "wrong.example.com"
    path = write(tmp_path / "crd.yaml", document)
    assert main(["scan", str(path), "--format", "json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["tool"]["name"] == "baysoz-crdlattice"
    assert payload["tool"]["vendor"] == "Baysöz Labs <baysozlabs@proton.me>"
    assert payload["summary"]["errors"] >= 1
    assert payload["findings"][0]["rule"] == "CRD001"


def test_sarif_output(tmp_path: Path, capsys) -> None:
    document = base_crd()
    document["metadata"]["name"] = "wrong.example.com"
    path = write(tmp_path / "crd.yaml", document)
    assert main(["scan", str(path), "--format", "sarif"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["version"] == "2.1.0"
    run = payload["runs"][0]
    assert run["tool"]["driver"]["name"] == "baysoz-crdlattice"
    assert run["tool"]["driver"]["organization"] == "Baysöz Labs"
    assert run["results"]
    rule_count = len(run["tool"]["driver"]["rules"])
    assert all(0 <= result["ruleIndex"] < rule_count for result in run["results"])
    assert run["results"][0]["locations"][0]["physicalLocation"]["region"]["startLine"] > 0


def test_output_file(tmp_path: Path, capsys) -> None:
    path = write(tmp_path / "crd.yaml", base_crd())
    output = tmp_path / "report.json"
    assert main(["scan", str(path), "--format", "json", "--output", str(output)]) == 0
    assert capsys.readouterr().out == ""
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["summary"]["total"] == 0


def test_output_dash(tmp_path: Path, capsys) -> None:
    path = write(tmp_path / "crd.yaml", base_crd())
    assert main(["scan", str(path), "--output", "-"]) == 0
    assert "No findings" in capsys.readouterr().out


def test_output_missing_directory(tmp_path: Path, capsys) -> None:
    path = write(tmp_path / "crd.yaml", base_crd())
    output = tmp_path / "missing" / "report.json"
    assert main(["scan", str(path), "--output", str(output)]) == 2
    assert "cannot write report" in capsys.readouterr().err


def test_scan_multiple_files(tmp_path: Path, capsys) -> None:
    clean = write(tmp_path / "clean.yaml", base_crd())
    bad_document = base_crd()
    bad_document["metadata"]["name"] = "bad.example.com"
    bad = write(tmp_path / "bad.yaml", bad_document)
    assert main(["scan", str(clean), str(bad), "--format", "json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert len(payload["sources"]) == 2
    assert payload["summary"]["errors"] >= 1


def test_diff_command(tmp_path: Path, capsys) -> None:
    baseline = base_crd()
    baseline["spec"]["versions"][0]["schema"]["openAPIV3Schema"] = {
        "type": "object",
        "properties": {"spec": {"type": "object", "properties": {"size": {"type": "integer"}}}},
    }
    candidate = deepcopy(baseline)
    candidate["spec"]["versions"][0]["schema"]["openAPIV3Schema"] = {
        "type": "object",
        "properties": {"spec": {"type": "object", "properties": {"size": {"type": "string"}}}},
    }
    baseline_path = write(tmp_path / "baseline.yaml", baseline)
    candidate_path = write(tmp_path / "candidate.yaml", candidate)
    assert main(["diff", str(baseline_path), str(candidate_path)]) == 1
    out = capsys.readouterr().out
    assert "CRD105" in out


def test_diff_clean(tmp_path: Path) -> None:
    baseline = write(tmp_path / "baseline.yaml", base_crd())
    candidate = write(tmp_path / "candidate.yaml", base_crd())
    assert main(["diff", str(baseline), str(candidate)]) == 0


def test_rules_text(capsys) -> None:
    assert main(["rules"]) == 0
    out = capsys.readouterr().out
    assert "CRD018" in out
    assert "Baysöz Labs" in out


def test_rules_json(capsys) -> None:
    assert main(["rules", "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["tool"]["vendor"] == "Baysöz Labs <baysozlabs@proton.me>"
    assert any(rule["id"] == "CRD018" for rule in payload["rules"])


def test_rules_output_file(tmp_path: Path, capsys) -> None:
    output = tmp_path / "rules.json"
    assert main(["rules", "--format", "json", "--output", str(output)]) == 0
    assert capsys.readouterr().out == ""
    assert "CRD018" in output.read_text(encoding="utf-8")


def test_explain(capsys) -> None:
    assert main(["explain", "crd018"]) == 0
    out = capsys.readouterr().out
    assert "CRD018" in out
    assert "Remediation:" in out
    assert "baysozlabs@proton.me" in out


def test_explain_unknown(capsys) -> None:
    assert main(["explain", "CRD999"]) == 2
    assert "unknown rule id" in capsys.readouterr().err


def test_missing_file(capsys) -> None:
    assert main(["scan", "/definitely/missing/crd.yaml"]) == 2
    assert "cannot stat file" in capsys.readouterr().err


def test_no_crds(tmp_path: Path, capsys) -> None:
    path = write(tmp_path / "configmap.yaml", {"apiVersion": "v1", "kind": "ConfigMap"})
    assert main(["scan", str(path)]) == 2
    assert "no CustomResourceDefinition" in capsys.readouterr().err


def test_malformed_yaml(tmp_path: Path, capsys) -> None:
    path = tmp_path / "broken.yaml"
    path.write_text("a: [1\n", encoding="utf-8")
    assert main(["scan", str(path)]) == 2
    assert "invalid YAML" in capsys.readouterr().err


def test_invalid_format_argument(tmp_path: Path, capsys) -> None:
    path = write(tmp_path / "crd.yaml", base_crd())
    assert main(["scan", str(path), "--format", "xml"]) == 2
    assert "invalid choice" in capsys.readouterr().err
