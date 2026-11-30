# Changelog — baysoz-crdlattice

All notable changes to this project are documented here. The format follows
Keep a Changelog and the project uses semantic versioning.

**Baysöz Labs <baysozlabs@proton.me>**

## [1.0.0] — 2026-11-30

### Added

- Offline scanner for `apiextensions.k8s.io/v1` CustomResourceDefinitions.
- Identity, group, names, category, scope and list-kind validation.
- Version lifecycle rules: uniqueness, exactly-one storage, served storage,
  schema presence, deprecated storage, status-subresource consistency and
  unknown-field preservation asymmetry.
- Conversion strategy and webhook validation: service/URL exclusivity, review
  versions, port, path, HTTPS and CA bundle checks.
- Structural-schema validation: explicit types, `$ref` rejection,
  `additionalProperties`, array items, defaults, nullable, embedded resources,
  list-map metadata and CEL validation metadata.
- Directional cross-version schema compatibility analysis with breaking and
  risky classifications.
- Baseline-to-candidate `diff` command with removed CRD, served-version loss,
  storage migration, conversion removal and per-version schema changes.
- Deterministic text, JSON and SARIF 2.1.0 reports with stable fingerprints.
- CLI commands: `scan`, `diff`, `rules`, `explain`, `version`, `--version`,
  `--help`.
- Bounded YAML/JSON loader with duplicate-key and recursive-alias rejection,
  alias-expansion budgets and pointer-to-line indexing.
- Recursive, deterministic directory scanning for `scan` and `diff`.
- Adversarial test suite and example manifests.
- CI workflow, security policy, architecture, market research and release plan.

### Security

- No network, subprocess, credential or telemetry behavior.
- Hard input, node, depth and expansion limits for untrusted CI inputs.

---

Baysöz Labs <baysozlabs@proton.me>
