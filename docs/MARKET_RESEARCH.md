# Market Research — Kubernetes CRD Lifecycle Safety

**Baysöz Labs <baysozlabs@proton.me>**
Research date: 2026-11-30
Decision owner: Principal Engineering Division, `devops-platform`

## 1. Executive decision

`baysoz-crdlattice` is an offline Kubernetes CustomResourceDefinition (CRD)
version, conversion-webhook and storage-safety oracle. It evaluates CRD
manifests before they reach a cluster, reports deterministic findings on
structural-schema, pruning, multi-version, conversion and storage hazards, and
emits SARIF for code-scanning gates.

The project is intentionally not another generic YAML linter. Existing tools
validate whether a manifest is syntactically accepted; `crdlattice` models the
*API-evolution consequences* of the manifest: what happens to data already
stored under another version, what a conversion webhook is required to preserve,
and which changes become irreversible after rollout.

The selection is driven by four signals:

1. Kubernetes CRDs are the extension contract for every platform API, yet API
   evolution is still reviewed manually in most platform teams.
2. Kubernetes issues continue to document conversion, storage and pruning
   surprises in 2026, including CBOR/field-validation pruning and webhook call
   amplification.
3. Adjacent Baysöz Labs repositories cover admission CEL, OpenAPI breaking
   changes, RBAC, NetworkPolicy, Gateway API and OTel, but none models the CRD
   multi-version storage and conversion lifecycle.
4. A deterministic offline oracle fits CI: no cluster, no credentials, no
   network, no service dependencies.

## 2. Research method

Live GitHub queries were executed with the authenticated `gh` CLI on
2026-11-30. Representative commands:

```bash
gh search repos --topic devops --sort stars --limit 20
gh search issues "conversion webhook" --repo kubernetes/kubernetes --limit 6 \
  --json title,number,commentsCount,createdAt
gh search issues "storage version" --repo kubernetes/kubernetes --limit 6 \
  --json title,number,commentsCount,createdAt
gh search issues "structural schema" --repo kubernetes/kubernetes --limit 6 \
  --json title,number,commentsCount,createdAt
gh search issues "conversion" --repo kubernetes-sigs/controller-tools --limit 6 \
  --json title,number,commentsCount,createdAt
gh api repos/kubernetes/kubernetes --jq '.stargazers_count'
```

The search was constrained to the `devops-platform` domain: Kubernetes API
machinery, platform engineering, GitOps, observability and supply chain. Toy
utilities, wrappers around hosted APIs, local LLM agents and services requiring
stateful infrastructure were rejected.

## 3. Ecosystem signals

Repository popularity observed on 2026-11-30:

| Repository | Stars | Relevance |
|---|---:|---|
| `kubernetes/kubernetes` | 129,402 | CRD API machinery, storage and conversion semantics |
| `argoproj/argo-cd` | 24,725 | GitOps delivery of CRDs and platform APIs |
| `kubernetes-sigs/kustomize` | 12,222 | Manifest composition before CRD apply |
| `open-telemetry/opentelemetry-collector` | 7,823 | Example of config-heavy platform APIs |
| `yannh/kubeconform` | 3,275 | Adjacent schema validation, not lifecycle analysis |
| `kubernetes-sigs/controller-tools` | 869 | CRD generation; generated schemas still need review |

The size of the Kubernetes and GitOps ecosystems is not by itself a reason to
ship a tool. The relevant signal is the persistent gap between *schema
validation* and *stateful API evolution*. `kubectl apply --dry-run=server`,
`kubeconform`, `controller-gen` and `kubectl explain` answer "is this object
valid now?" They do not answer:

- Which fields disappear from data stored in another served version?
- Does a newly required field invalidate existing persisted objects?
- Is a conversion webhook configured with enough review and trust material?
- Will unknown fields be pruned before conversion can see them?
- Does a schema drift between versions with `conversion: None` silently reshape
  reads?

Those are the questions this project automates.

## 4. Live pain points from open issues

The following issues were observed through live `gh search issues` calls. They
are cited as demand evidence, not as claims that every scenario is a bug.

| Issue | Opened | Comments | Why it matters |
|---|---|---:|---|
| `kubernetes/kubernetes#138101` — kube-apiserver regularly calls conversion webhook for objects even at stable state | 2026-03-30 | 16 | Conversion webhooks are on the hot path; malformed or incomplete conversion configuration has operational cost. |
| `kubernetes/kubernetes#102641` — owned Custom Resources not garbage collected after CRD API version removal | 2021-06-06 | 27 | Removing a served version can orphan stored objects. The diff gate flags served-version removal. |
| `kubernetes/kubernetes#130235` — CRD discovery inconsistent with storage due to a race | 2025-02-18 | 9 | Discovery, serving and storage are distinct states; manifests must declare them coherently. |
| `kubernetes/kubernetes#144490` — CBOR custom resource requests silently prune unknown fields with Strict or Warn field validation | 2026-11-26 | 1 | Very recent evidence that pruning and field validation interaction remains subtle. |
| `kubernetes/kubernetes#142927` — Condition Type field is both `+optional` and a required list-map key, producing invalid CRD schema | 2026-10-12 | 2 | Generated CRD schemas can be structurally invalid; review must happen before apply. |
| `kubernetes/kubernetes#52185` — Storage upgrade mechanism | 2017-09-08 | 31 | Long-running demand for safe storage migration. Storage version changes deserve explicit review. |
| `kubernetes-sigs/controller-tools#1137` — Pathological CRD generation when struct names clash | 2025-01-29 | 7 | Generation is not a proof of correctness; an independent oracle adds defense in depth. |
| `kubernetes-sigs/controller-tools#1531` — `k8s:enum` ignores enum values that are not string literals | 2026-11-21 | 0 | Newly observed generator edge case; schema diffs must be reviewed independently. |

The 2026 issues are especially relevant to the 2026–2027 roadmap: Kubernetes
now supports richer field-validation modes, CBOR request encoding and CEL
validation, while CRD schemas are increasingly generated by controllers and
platform frameworks. The number of moving parts increased; the review surface
did not.

## 5. Competitive landscape

| Capability | `kubeconform` / schema validators | `controller-gen` | `kubectl` dry-run | `crdlattice` |
|---|---|---|---|---|
| OpenAPI schema syntax validation | Yes | Generates schema | Server-side | Structural subset + defaults + CEL metadata |
| Exactly-one storage version | No | Partial | Admission | Yes |
| Storage version served | No | Partial | Admission | Yes |
| Conversion webhook completeness | No | Partial | Admission | Yes |
| Cross-version data-loss analysis | No | No | No | Yes |
| Conversion `None` schema-drift detection | No | No | No | Yes |
| Unknown-field pruning asymmetry | No | No | No | Yes |
| Baseline-to-candidate API diff | No | No | No | Yes |
| Deterministic SARIF output | Some | No | No | Yes |
| Offline, no cluster, no network | Yes | Yes | No | Yes |

Schema validators remain useful and complementary. `crdlattice` consumes
manifests, not live clusters, and focuses on evolution semantics that schema
validation intentionally leaves to humans.

## 6. Why this is not redundant in the Baysöz Labs portfolio

The existing portfolio already contains adjacent but materially different
oracles:

- `baysoz-contractlattice` analyzes OpenAPI breaking changes for HTTP APIs.
  It does not model Kubernetes storage versions, CRD structural schemas,
  conversion webhooks or pruning.
- `baysoz-admissioncel` evaluates CEL admission policy behavior. This project
  checks CEL validation metadata for well-formedness but does not execute CEL.
- `baysoz-rbacpaths`, `baysoz-netpol-oracle`, `baysoz-routegate` and
  `baysoz-disruption-oracle` cover authorization, network reachability, Gateway
  API routing and disruption budgets. None covers CRD lifecycle.
- `baysoz-valuecontract`, `baysoz-composelattice` and `planradius` cover Helm
  values, Compose and Terraform plans. None analyzes CRD API evolution.
- `baysoz-provenancegate` covers SLSA/DSSE supply-chain trust, not conversion
  webhooks.

`baysoz-crdlattice` therefore occupies a distinct position: the API-storage
contract layer that sits between manifest validation and cluster admission.

## 7. Target users and jobs to be done

**Primary personas**

1. **Platform API owners** who publish CRDs as a product and must not break
   tenants during version upgrades.
2. **GitOps reviewers** who approve CRD changes in Argo CD, Flux or a monorepo
   and need machine-checkable evidence of data-loss risk.
3. **SRE and release engineers** who want a fast, offline pre-merge gate rather
   than a staging cluster experiment.
4. **Security and compliance reviewers** who need deterministic artifacts and
   no credential handling in CI.

**Jobs to be done**

- When I add a version, show me whether the new schema can read what is already
  stored.
- When I change a field type or required set, fail the PR before data is
  persisted in a shape I cannot read back.
- When I rely on `conversion: None`, prove that my served schemas are
  equivalent or fail loudly.
- When I add a webhook, verify review versions, service/URL exclusivity, port,
  path and CA material.
- When I compare a release branch to `main`, produce a deterministic API
  change report for reviewers and code scanning.

## 8. 2026–2027 technology trends

- **Generated APIs are the default.** Controller frameworks generate CRDs, but
  generation bugs and struct-tag mistakes still surface. Independent,
  generator-agnostic analysis is a durable control.
- **Field validation and pruning are becoming stricter.** New validation modes
  and encoding paths make unknown-field handling a first-class concern.
- **GitOps review is the control point.** Platform teams increasingly enforce
  policy before merge, not only at admission. An offline diff gate fits this
  workflow.
- **Security dashboards standardize on SARIF.** Code scanning expects stable
  rule identifiers, locations and fingerprints. `crdlattice` provides all three.
- **Supply-chain scrutiny extends to API contracts.** A CRD is a long-lived
  public contract; changing it is a supply-chain event for every tenant.

## 9. Success metrics

- Zero false negatives on the adversarial fixture corpus for the encoded rule
  set.
- Deterministic output across repeated runs and dictionary insertion orders.
- Sub-second analysis for typical CRD manifests on a CI runner.
- A PR author can identify the exact JSON pointer and source line for every
  finding.
- Adopters can gate at `error`, `warning` or `note` without custom parsing.

## 10. Risks and mitigations

| Risk | Mitigation |
|---|---|
| False positives erode trust | Rules are conservative and documented; uncertain heuristics are warnings, not errors. |
| Schema analysis drifts from Kubernetes behavior | Rules track apiextensions v1 structure and cite observed upstream issues; fixtures cover adversarial cases. |
| YAML parser resource exhaustion | Hard byte, document, node, nesting and alias-expansion budgets; duplicate keys and recursive aliases rejected. |
| Silent data loss is inherently stateful | The oracle reports *manifest-level incompatibility*; it does not claim to read etcd or replace a staging migration test. |
| Tool overlap with validators | Positioning is explicit: evolution and storage semantics, complementary to schema validation. |
| Vendor lock-in or hidden telemetry | MIT license, no network calls, no telemetry, no credential access. |

## 11. Decision

Proceed with `baysoz-crdlattice` as a production-quality, offline Python 3.12+
CLI and library. Ship a stable rule catalogue, SARIF 2.1.0 output, adversarial
tests, enterprise documentation and CI gates. Treat the tool as a pre-merge
API-evolution oracle, not as a replacement for cluster admission or migration
testing.

---

Baysöz Labs <baysozlabs@proton.me>
