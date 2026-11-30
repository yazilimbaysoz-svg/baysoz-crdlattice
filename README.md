# baysoz-crdlattice

**Baysöz Labs <baysozlabs@proton.me>**

[![CI](https://github.com/yazilimbaysoz-svg/baysoz-crdlattice/actions/workflows/ci.yml/badge.svg)](https://github.com/yazilimbaysoz-svg/baysoz-crdlattice/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](pyproject.toml)
[![SARIF 2.1.0](https://img.shields.io/badge/SARIF-2.1.0-orange.svg)](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html)
[![Offline](https://img.shields.io/badge/network-none-success.svg)](#security-posture)

Offline Kubernetes **CRD version, conversion-webhook and storage-safety oracle**
with deterministic SARIF CI gates.

`crdlattice` reads CRD manifests before they reach a cluster and answers the
questions schema validation does not: what happens to data already stored under
another version, which fields disappear on read, whether a conversion webhook is
complete, and whether unknown fields are pruned before conversion can see them.

- No cluster, credentials, network, daemon or local model.
- One runtime dependency: PyYAML.
- Deterministic text, JSON and SARIF 2.1.0.
- Hard limits for untrusted YAML in CI.

## Why this exists

Kubernetes CRDs are long-lived API contracts. `kubectl apply --dry-run`,
`kubeconform` and `controller-gen` validate whether a manifest is accepted today;
they do not prove that a new version can safely read data persisted by the old
one. `crdlattice` performs directional, storage-aware analysis and fails the
merge before an irreversible API change ships.

Read the live-issue evidence and portfolio gap analysis in
[`docs/MARKET_RESEARCH.md`](docs/MARKET_RESEARCH.md). The design and threat model
are in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Install

From source with `uv` (recommended):

```bash
uv venv
uv pip install -e .
uv run crdlattice --version
```

Or with pip:

```bash
python -m pip install "git+https://github.com/yazilimbaysoz-svg/baysoz-crdlattice.git"
crdlattice --version
```

Requires Python 3.12 or newer. Only PyYAML is required at runtime.

## Quick start

```bash
# Scan one or more manifests
crdlattice scan examples/valid-crd.yaml

# Scan a directory glob (shell expands the files)
crdlattice scan manifests/crds/*.yaml

# Compare a release branch against main
crdlattice diff examples/baseline-crd.yaml examples/candidate-crd.yaml

# Emit SARIF for code scanning
crdlattice scan manifests/crds/ --format sarif --output crdlattice.sarif

# Gate warnings as well as errors
crdlattice scan manifests/crds/ --fail-on warning

# Inspect the rule catalogue
crdlattice rules
crdlattice explain CRD018
```

## Real CLI output

A clean manifest:

```console
$ crdlattice scan examples/valid-crd.yaml
baysoz-crdlattice 1.0.0 — Baysöz Labs <baysozlabs@proton.me>
command: scan
sources: examples/valid-crd.yaml
crds: 1
findings: 0 error(s), 0 warning(s), 0 note(s)

No findings. All CRD lifecycle checks passed.
```

An unsafe multi-version manifest:

```console
$ crdlattice scan examples/unsafe-crd.yaml
baysoz-crdlattice 1.0.0 — Baysöz Labs <baysozlabs@proton.me>
command: scan
sources: examples/unsafe-crd.yaml
crds: 1
findings: 2 error(s), 1 warning(s), 0 note(s)

ERROR   CRD013 examples/unsafe-crd.yaml:26 [widgets.example.com]: additionalProperties: true is not structural; use x-kubernetes-preserve-unknown-fields for deliberate retention
        pointer: /spec/versions/0/schema/openAPIV3Schema/properties/spec/additionalProperties
ERROR   CRD014 examples/unsafe-crd.yaml:15 [widgets.example.com]: spec.preserveUnknownFields must not be true in apiextensions v1
        pointer: /spec/preserveUnknownFields
WARNING CRD017 examples/unsafe-crd.yaml:35 [widgets.example.com]: version 'v2' schema differs from storage 'v1' while conversion is None
        witness: first_change=type-changed@/properties/spec/properties/size/type
        pointer: /spec/versions/1/schema/openAPIV3Schema
```

A baseline-to-candidate API diff:

```console
$ crdlattice diff examples/baseline-crd.yaml examples/candidate-crd.yaml
baysoz-crdlattice 1.0.0 — Baysöz Labs <baysozlabs@proton.me>
command: diff
sources: examples/baseline-crd.yaml, examples/candidate-crd.yaml
crds: 1
findings: 1 error(s), 1 warning(s), 0 note(s)

ERROR   CRD105 examples/candidate-crd.yaml:27 [widgets.example.com]: type-changed: stored type 'integer' is exposed as 'string'
        witness: version=v1 path=/properties/spec/properties/size/type
        pointer: /spec/versions/0/schema/openAPIV3Schema/properties/spec/properties/size/type
WARNING CRD106 examples/candidate-crd.yaml:31 [widgets.example.com]: enum-narrowed: enum members removed: ['advanced']
        witness: version=v1 path=/properties/spec/properties/mode/enum
        pointer: /spec/versions/0/schema/openAPIV3Schema/properties/spec/properties/mode/enum
```

## Commands

| Command | Purpose |
|---|---|
| `crdlattice scan FILE...` | Analyze one or more YAML/JSON CRD documents. |
| `crdlattice diff BASELINE CANDIDATE` | Compare API surfaces before merging. |
| `crdlattice rules [--format text\|json]` | List the deterministic rule catalogue. |
| `crdlattice explain RULE_ID` | Show rationale and remediation. |
| `crdlattice version` | Print version and vendor attribution. |
| `crdlattice --version` / `--help` | Version and attributed help. |

Common output options: `--format text|json|sarif`, `--output PATH` (`-` for
stdout), `--fail-on error|warning|note|none`.

## Exit codes

| Code | Meaning |
|---:|---|
| `0` | Analysis completed; gate passed. |
| `1` | Analysis completed; at least one finding reached `--fail-on`. |
| `2` | Input, usage or output error. |

## Rules

### Identity, names and structure

| Rule | Severity | Check |
|---|---|---|
| `CRD001` | error | `metadata.name` equals `<plural>.<group>`. |
| `CRD002` | error | `spec.group` is a valid DNS subdomain. |
| `CRD003` | error | Names, short names, categories and version identifiers are valid. |
| `CRD004` | error | Category `all` is reserved. |
| `CRD023` | warning | `listKind` follows `<Kind>List`. |
| `CRD027` | error | `spec.scope` is `Namespaced` or `Cluster`. |
| `CRD013` | error | Schema is structural; no `$ref`, explicit types, valid `additionalProperties`, items and metadata. |
| `CRD015` | warning | Schema defaults validate against type, enum and nullable. |
| `CRD016` | warning | `x-kubernetes-validations` entries are well formed. |
| `CRD024` | error | List-map keys are unique, present and scalar. |
| `CRD025` | warning | List-map keys are only used with list-type `map`. |
| `CRD026` | error | Schema depth is within the analysis limit. |

### Version and storage lifecycle

| Rule | Severity | Check |
|---|---|---|
| `CRD005` | error | Versions are non-empty and uniquely named. |
| `CRD006` | error | Exactly one storage version. |
| `CRD007` | error | Storage version is served. |
| `CRD008` | error | Served versions declare `openAPIV3Schema`. |
| `CRD009` | error | Only `apiextensions.k8s.io/v1` is accepted. |
| `CRD014` | error | Spec-level `preserveUnknownFields` is not `true`. |
| `CRD020` | warning | Served versions agree on the status subresource. |
| `CRD021` | warning | Deprecated version is not used for storage. |
| `CRD022` | warning | Served versions agree on unknown-field preservation. |

### Conversion and evolution

| Rule | Severity | Check |
|---|---|---|
| `CRD010` | error | Conversion strategy is `None` or `Webhook`. |
| `CRD011` | error | Webhook has exactly one endpoint, valid service/URL, port, path and CA material. |
| `CRD012` | warning | Conversion review versions include `v1`. |
| `CRD017` | warning | Multi-version `conversion: None` schemas do not drift. |
| `CRD018` | error | No breaking change from storage schema to a served version. |
| `CRD019` | warning | No risky change from storage schema to a served version. |

### Baseline diff

| Rule | Severity | Check |
|---|---|---|
| `CRD101` | error | CRD is not removed. |
| `CRD102` | error | Served versions are not removed or unserved. |
| `CRD103` | warning | Storage version change is reviewed. |
| `CRD104` | error | Conversion webhook is not weakened while multiple versions remain. |
| `CRD105` | error | No breaking schema change in a common served version. |
| `CRD106` | warning | Risky schema changes are reviewed. |
| `CRD107` | note | New CRD is acknowledged. |

## GitHub Actions

Pin third-party actions to full commit SHAs in production; the tags below keep
the example readable.

```yaml
name: crd-lattice
on: [pull_request]
permissions:
  contents: read
  security-events: write
jobs:
  crds:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - run: pip install "git+https://github.com/yazilimbaysoz-svg/baysoz-crdlattice.git"
      - run: crdlattice scan manifests/crds/ --format sarif --output crdlattice.sarif
      - uses: github/codeql-action/upload-sarif@v3
        if: always()
        with:
          sarif_file: crdlattice.sarif
```

To diff a branch against the base revision, check out both trees and run
`crdlattice diff <baseline>/crds <candidate>/crds` on the generated manifests.

## Architecture

```
YAML/JSON
   |
   v
bounded loader (loader.py)  -- duplicate keys, aliases, size, depth
   |
   v
CRD extraction + rule engine (scanner.py)
   |-- structural.py   schema structure, defaults, CEL metadata, list maps
   |-- versions.py     storage/served/conversion accessors
   |-- schema_diff.py  directional breaking/risky change records
   |
   v
ScanReport (model.py)
   |-- report.py  text / stable JSON
   |-- sarif.py   SARIF 2.1.0, rules, fingerprints, locations
   |
   v
CLI exit code (cli.py)
```

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for module responsibilities,
pipeline stages and extension points.

## Security posture

- No network access, telemetry, subprocess execution or credential lookup.
- Input is capped at 8 MiB, 512 documents, 200,000 unique YAML nodes and
  nesting depth 256; expansion work is budgeted.
- Recursive aliases and duplicate mapping keys are rejected.
- Schema and diff recursion have independent depth caps.
- Reports may quote manifest content; treat SARIF artifacts as sensitive as the
  source.
- Report vulnerabilities privately to <baysozlabs@proton.me>. See
  [`SECURITY.md`](SECURITY.md).

## Development

```bash
uv venv
uv pip install -e . pytest
uv run pytest -q
ruff check --select E,F,W,S,B .
semgrep --config p/default --error .
```

The CI workflow runs the same gates on Python 3.12 and 3.13 with
`permissions: contents: read`.

## License

MIT. See [`LICENSE`](LICENSE).

---

**Baysöz Labs <baysozlabs@proton.me>**
https://github.com/yazilimbaysoz-svg/baysoz-crdlattice
