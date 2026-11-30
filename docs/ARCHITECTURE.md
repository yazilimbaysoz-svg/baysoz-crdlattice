# Architecture — baysoz-crdlattice

**Baysöz Labs <baysozlabs@proton.me>**

## 1. Goals and non-goals

**Goals**

- Deterministic, offline analysis of Kubernetes CRD manifests.
- Directional API-evolution analysis: stored schema → read schema.
- Actionable findings with rule id, severity, source line and JSON pointer.
- First-class SARIF 2.1.0 and stable JSON for automation.
- Hard resource bounds for untrusted YAML in CI.
- No cluster, network, credentials, daemon or external service.

**Non-goals**

- Reading etcd, a live API server or cluster state.
- Replacing admission control, integration tests or migration jobs.
- Executing CEL expressions or applying Kubernetes defaulting end to end.
- Supporting removed `apiextensions.k8s.io/v1beta1` manifests.
- Rendering Helm or Kustomize; feed the resulting CRD manifests instead.

## 2. Runtime shape

```
                 +---------------------------+
   YAML / JSON ->| bounded loader            |
                 | loader.py                 |
                 +-------------+-------------+
                               |
                               v
                 +---------------------------+
                 | CRD extraction + emitter  |
                 | scanner.py                |
                 +----+---------+---------+--+
                      |         |         |
          +-----------+   +-----+-----+   +----------------+
          v               v           v                    v
   +-------------+ +-------------+ +----------------+ +-------------+
   | structural  | | versions    | | conversion     | | schema diff |
   | structural  | | versions.py | | scanner.py     | | schema_diff |
   +------+------+ +------+------+ +--------+-------+ +------+------+
          |               |                 |                |
          +---------------+--------+--------+----------------+
                                   v
                        +----------------------+
                        | ScanReport / findings|
                        | model.py             |
                        +----+------------+----+
                             |            |
                             v            v
                     +-----------+  +-----------+
                     | text/json |  | SARIF     |
                     | report.py |  | sarif.py  |
                     +-----------+  +-----------+
```

## 3. Module responsibilities

| Module | Responsibility |
|---|---|
| `src/baysoz_crdlattice/loader.py` | Size-bounded UTF-8 read, safe YAML composition, duplicate-key and recursive-alias rejection, pointer-to-line indexing, construction budgets. |
| `src/baysoz_crdlattice/model.py` | Immutable rule and finding records, document locations, report aggregation, severity ranking. |
| `src/baysoz_crdlattice/versions.py` | apiextensions v1 accessors, version ordering, storage/served selection, conversion and subresource helpers. |
| `src/baysoz_crdlattice/structural.py` | Structural-schema checks, default validation, CEL metadata checks, list-map metadata, depth guard. |
| `src/baysoz_crdlattice/schema_diff.py` | Directional schema comparison producing typed `SchemaChange` records with breaking/risky classification. |
| `src/baysoz_crdlattice/scanner.py` | CRD extraction, identity/name/scope checks, version lifecycle checks, conversion-webhook validation, cross-version analysis, baseline diff orchestration. |
| `src/baysoz_crdlattice/rules.py` | Stable rule catalogue: id, title, severity, rationale, remediation. |
| `src/baysoz_crdlattice/report.py` | Human and JSON rendering. |
| `src/baysoz_crdlattice/sarif.py` | SARIF 2.1.0 rendering, rule descriptors, fingerprints, logical and physical locations. |
| `src/baysoz_crdlattice/cli.py` | Argument parsing, exit codes, output routing, rule explanations. |

## 4. Analysis pipeline

1. **Load.** `_expand_manifest_paths` resolves files and directories in sorted
   order. `load_file` reads at most 8 MiB, decodes strict UTF-8 and uses
   `yaml.compose_all` with `SafeLoader` semantics. A pre-construction inspection
   rejects duplicate mapping keys, recursive aliases, excessive unique nodes and
   excessive nesting. A bounded loader then constructs each document while
   counting expansion work. Pointer-to-line indexes are built before
   construction.
2. **Extract.** `scanner._iter_crd_refs` accepts direct
   `CustomResourceDefinition` documents and `List`/`CustomResourceDefinitionList`
   wrappers. Each CRD carries a base JSON pointer so line resolution works for
   nested list items.
3. **Validate.** Single-document rules run first: identity, names, scope,
   deprecated API version, spec-level `preserveUnknownFields`, version
   uniqueness, storage cardinality, served storage, schema presence, status and
   preservation consistency.
4. **Analyze schemas.** Every available `openAPIV3Schema` is checked for
   structural properties, defaults, CEL metadata and list-map metadata. A
   depth cap prevents adversarial recursion.
5. **Analyze evolution.** For each served non-storage version, the tool compares
   the storage schema (source) to the target schema. With
   `conversion: None`, any drift is reported as `CRD017`. With a webhook,
   directional changes become `CRD018` (breaking) or `CRD019` (risky).
6. **Diff baselines.** `diff` command matches CRDs by `metadata.name`, detects
   removal, served-version loss, storage migration and per-version schema
   changes, then reports `CRD101`–`CRD107`.
7. **Render.** Text, JSON or SARIF. Findings are sorted by source, rule id,
   JSON pointer and line so repeated runs are byte-identical.

## 5. Severity and gate model

| Severity | Meaning | Default gate |
|---|---|---|
| `error` | Data loss, unreadable objects or invalid API configuration | Fails |
| `warning` | Risky but potentially intentional evolution | Passes unless `--fail-on warning` |
| `note` | Informational lifecycle event | Passes unless `--fail-on note` |

Exit codes:

- `0` — completed and gate passed.
- `1` — completed and at least one finding met the `--fail-on` threshold.
- `2` — input, usage or output error.

## 6. Directional compatibility semantics

The diff is intentionally directional. Source is the schema under which data is
stored; target is the schema that reads it.

- Target removes a source property → stored data is no longer exposed → breaking.
- Target changes a type → stored representation is reinterpreted → breaking.
- Target adds a required field → stored objects may not validate → breaking.
- Target narrows enum values → stored values may become invalid → risky.
- Target changes defaults or formats → interpretation changes → risky.
- Target closes `additionalProperties` that previously matched a schema →
  previously accepted objects may be rejected → risky.
- Target drops unknown-field preservation → stored unknown data is pruned →
  breaking.

Safe additions and widenings deliberately produce no finding.

## 7. Determinism

- Findings sort by `(source, rule_id, pointer, line)`.
- Rule catalogues have stable order and stable ids.
- JSON uses sorted keys and a trailing newline.
- SARIF rule descriptors are emitted in sorted rule-id order.
- Fingerprints hash rule id, resource, pointer and message with SHA-256.
- No timestamps, random ids, environment values or network data enter reports.
- YAML mapping insertion order does not affect rule emission order.

## 8. Security model

- No network access, telemetry, subprocess execution or credential lookup.
- All file reads are local and size-capped.
- YAML aliases, merge keys and anchors are handled under explicit budgets.
- Recursive aliases and duplicate keys are rejected.
- Schema and diff recursion have independent depth caps.
- Reports may contain manifest content in messages and witnesses; treat SARIF
  artifacts with the same sensitivity as the source manifests.
- Dependencies are limited to PyYAML at runtime; pytest and ruff are development
  extras; semgrep is a CI-only scanner.

See `SECURITY.md` for reporting and disclosure.

## 9. Extension points

To add a rule:

1. Add a `Rule` entry in `rules.py` with a unique `CRD###` id.
2. Emit it through the `Emit` callable (`rule_id`, `message`, `pointer`,
   `witness`).
3. Add positive and negative tests, including an adversarial fixture.
4. Update the README rule table and `CHANGELOG.md`.

To add a new report format, implement a renderer that accepts `ScanReport` and
return a newline-terminated string; keep `cli._render` as the only dispatch
point.

## 10. Testing strategy

- Loader tests cover multi-document input, pointer lines, duplicate keys,
  recursive aliases, alias amplification, nesting, encoding and size limits.
- Structural tests cover valid schemas and each invalid construct.
- Version tests cover cardinality, serving, deprecation and inconsistency.
- Conversion tests cover service and URL webhooks, review versions, trust
  material and schema drift.
- Diff tests cover each baseline rule and per-version comparison.
- CLI tests cover attribution, help, formats, output routing, exit codes and
  error paths.
- Report tests cover determinism, SARIF indices and fingerprints.

The suite runs with `filterwarnings = ["error"]` and is part of the CI gate.

---

Baysöz Labs <baysozlabs@proton.me>
