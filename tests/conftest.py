# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from baysoz_crdlattice.model import ScanReport
from baysoz_crdlattice.scanner import diff_paths, scan_paths
from tests.support import base_crd


@pytest.fixture
def base() -> dict[str, Any]:
    return base_crd()


@pytest.fixture
def scan_one(tmp_path: Path):
    counter = {"value": 0}

    def _scan(document: dict[str, Any] | list[dict[str, Any]]) -> ScanReport:
        counter["value"] += 1
        path = tmp_path / f"crd-{counter['value']}.yaml"
        documents = document if isinstance(document, list) else [document]
        path.write_text(
            yaml.safe_dump_all(documents, sort_keys=False),
            encoding="utf-8",
        )
        return scan_paths([path])

    return _scan


@pytest.fixture
def diff_docs(tmp_path: Path):
    def _diff(baseline: dict[str, Any], candidate: dict[str, Any]) -> ScanReport:
        baseline_path = tmp_path / "baseline.yaml"
        candidate_path = tmp_path / "candidate.yaml"
        baseline_path.write_text(yaml.safe_dump(baseline, sort_keys=False), encoding="utf-8")
        candidate_path.write_text(yaml.safe_dump(candidate, sort_keys=False), encoding="utf-8")
        return diff_paths(baseline_path, candidate_path)

    return _diff
