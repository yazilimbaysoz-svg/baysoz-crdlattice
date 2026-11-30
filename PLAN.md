# PLAN — baysoz-crdlattice

**Baysöz Labs <baysozlabs@proton.me>**

## 1. Mission

Ship the reference offline oracle for Kubernetes CRD API evolution: deterministic,
fast, dependency-light and safe enough to run on every pull request.

## 2. Scope

**In scope**

- apiextensions.k8s.io/v1 CRD manifests.
- Structural-schema, defaulting and CEL metadata checks.
- Version/storage/served lifecycle rules.
- Conversion webhook configuration and review checks.
- Directional schema compatibility between storage and served versions.
- Baseline-to-candidate CRD diff.
- Text, JSON and SARIF 2.1.0 reports.
- Bounded parsing of untrusted YAML/JSON.

**Out of scope**

- Live cluster reads, etcd access, API-server dry runs.
- CEL execution or OpenAPI 3.1 feature evaluation.
- Helm/Kustomize rendering.
- CRD generation.
- Migration execution.

## 3. Milestones

| Milestone | Status | Acceptance criteria |
|---|---|---|
| M0 — Research | Complete | Live GitHub evidence, competitor gap, portfolio non-redundancy documented in `docs/MARKET_RESEARCH.md`. |
| M1 — Loader | Complete | Multi-doc YAML/JSON, pointer lines, duplicate-key and alias-bomb rejection, size/depth budgets. |
| M2 — Rule engine | Complete | 30+ stable rules across identity, structure, lifecycle, conversion and diff. |
| M3 — Reports | Complete | Deterministic text, JSON and SARIF 2.1.0; stable fingerprints. |
| M4 — CLI | Complete | `scan`, `diff`, `rules`, `explain`, `version`; documented exit codes and attribution. |
| M5 — Quality gates | Complete | `uv` install, pytest, ruff `E,F,W,S,B`, semgrep `p/default` all green. |
| M6 — Tribunal | Complete | Live adversarial CLI runs, zero stubs, zero hallucinated behavior, unanimous pass. |
| M7 — Publication | Complete | Public GitHub repository with description and topics. |

## 4. Quality gates

The release is blocked unless all of the following pass:

```bash
uv venv
uv pip install -e . pytest
uv run pytest -q
ruff check --select E,F,W,S,B .
semgrep --config p/default --error .
```

Additional manual gates:

- `crdlattice --version` and `crdlattice --help` attribute Baysöz Labs.
- `README.md`, `LICENSE`, `pyproject.toml` and every public file attribute
  Baysöz Labs.
- Clean scan of `examples/valid-crd.yaml` exits `0`.
- Unsafe example exits `1` with expected rule ids.
- Diff example exits `1` with expected rule ids.
- SARIF parses as valid JSON and uses in-range rule indices.
- No network, subprocess, credential or hidden-service behavior.

## 5. Release checklist

- [x] Research and decision record.
- [x] Architecture and threat model.
- [x] Rule catalogue and remediation text.
- [x] Library and CLI implementation.
- [x] Adversarial fixtures and test suite.
- [x] README with real CLI output.
- [x] MIT license with Baysöz Labs attribution.
- [x] CI workflow with least permissions.
- [x] Version `1.0.0` and changelog.
- [x] Public repository publication.

## 6. Roadmap

**1.1**

- Optional `--baseline` flag on `scan` to combine single-manifest and diff rules.
- Rule suppression annotations scoped to a CRD and expiry date.
- More Kubernetes 1.33+ field-validation fixtures.
- `--format github` annotations for non-SARIF consumers.

**1.2**

- OpenAPI 3.1 schema feature reporting with explicit offline limits.
- Multi-file directory walk with deterministic ordering.
- Structured remediation examples per rule.
- Plugin interface for organization-specific policy rules.

**2.0**

- Cross-manifest dependency analysis (CRD → webhook service → certificate).
- Storage migration plan export (human review artifact, never executed).
- Optional JSON Schema output for the report format.

## 7. Risks

| Risk | Mitigation |
|---|---|
| Over-claiming conversion correctness | Report manifest-level hazards, not runtime guarantees; document non-goals. |
| False positives from strict structural checks | Keep uncertain checks as warnings; provide exact pointers and remediation. |
| Parsing denial of service | Hard byte, node, depth, alias and expansion budgets. |
| Gate fatigue | Allow `--fail-on` severity selection and stable rule ids for waivers. |
| Rule drift | Every rule has rationale, remediation and tests. |

## 8. Definition of done

- All automated gates green.
- All documented commands reproduce the documented output.
- No placeholder logic, TODO branches or unreachable stubs.
- Repository is public and installable from source.
- `.factory-result.json` is valid JSON and points at the published repository.

---

Baysöz Labs <baysozlabs@proton.me>
