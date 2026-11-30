# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>
"""Deterministic rule catalogue for the CRD lattice oracle."""

from __future__ import annotations

from baysoz_crdlattice.model import Rule, Severity

_RULE_LIST: tuple[Rule, ...] = (
    Rule(
        "CRD001",
        "metadata.name must equal <plural>.<group>",
        Severity.ERROR,
        "Kubernetes resolves a CRD by the exact <plural>.<group> identity; a mismatch "
        "creates a resource that discovery cannot address reliably.",
        "Set metadata.name to spec.names.plural + '.' + spec.group.",
    ),
    Rule(
        "CRD002",
        "spec.group must be a valid DNS subdomain",
        Severity.ERROR,
        "The API group is part of every GroupVersionKind and must satisfy DNS subdomain rules.",
        "Use lowercase alphanumeric labels separated by dots or hyphens.",
    ),
    Rule(
        "CRD003",
        "spec.names contains an invalid identifier",
        Severity.ERROR,
        "Plural, singular, kind, listKind, shortNames and categories participate in discovery "
        "and must follow apiextensions validation rules.",
        "Use lowercase DNS labels for plural/singular/shortNames and PascalCase for kind.",
    ),
    Rule(
        "CRD004",
        "category 'all' is reserved",
        Severity.ERROR,
        "The category 'all' is reserved by Kubernetes and must not be claimed by a CRD.",
        "Remove 'all' from spec.names.categories.",
    ),
    Rule(
        "CRD005",
        "spec.versions must be non-empty and unique",
        Severity.ERROR,
        "Duplicate or missing versions make storage selection and discovery ambiguous.",
        "Declare each version exactly once in spec.versions.",
    ),
    Rule(
        "CRD006",
        "exactly one storage version is required",
        Severity.ERROR,
        "Kubernetes requires one and only one version with storage: true for each CRD.",
        "Mark exactly one version storage: true and all others storage: false.",
    ),
    Rule(
        "CRD007",
        "storage version must be served",
        Severity.ERROR,
        "A storage version that is not served cannot be read or written through the API.",
        "Set served: true on the storage version or choose another storage version.",
    ),
    Rule(
        "CRD008",
        "served version is missing openAPIV3Schema",
        Severity.ERROR,
        "Every served apiextensions.k8s.io/v1 version must carry a structural OpenAPI v3 schema.",
        "Add spec.versions[].schema.openAPIV3Schema for the served version.",
    ),
    Rule(
        "CRD009",
        "unsupported CustomResourceDefinition apiVersion",
        Severity.ERROR,
        "apiextensions.k8s.io/v1beta1 was removed from Kubernetes; only v1 is accepted.",
        "Migrate the manifest to apiextensions.k8s.io/v1.",
    ),
    Rule(
        "CRD010",
        "conversion.strategy is invalid",
        Severity.ERROR,
        "Only 'None' or 'Webhook' are valid conversion strategies.",
        "Set spec.conversion.strategy to None or Webhook.",
    ),
    Rule(
        "CRD011",
        "conversion webhook configuration is invalid",
        Severity.ERROR,
        "A Webhook conversion strategy needs a reachable service or URL, review versions and "
        "trust material.",
        "Provide exactly one of clientConfig.service or clientConfig.url with valid fields.",
    ),
    Rule(
        "CRD012",
        "conversion webhook omits Kubernetes v1 review",
        Severity.WARNING,
        "v1 is the supported ConversionReview API; omitting it risks incompatibility with "
        "current and future API servers.",
        "Include 'v1' in spec.conversion.webhook.conversionReviewVersions.",
    ),
    Rule(
        "CRD013",
        "schema is not structural",
        Severity.ERROR,
        "Non-structural schemas disable reliable pruning, defaulting and conversion semantics.",
        "Use explicit types, avoid $ref, and make additionalProperties false or a schema.",
    ),
    Rule(
        "CRD014",
        "spec.preserveUnknownFields must be false in v1",
        Severity.ERROR,
        "apiextensions.k8s.io/v1 forbids spec-level preserveUnknownFields: true.",
        "Remove spec.preserveUnknownFields or set it to false; use field-level extension only "
        "where justified.",
    ),
    Rule(
        "CRD015",
        "schema default does not validate",
        Severity.WARNING,
        "A default that violates its own schema causes admission or conversion surprises.",
        "Align the default value with type, enum and nullable constraints.",
    ),
    Rule(
        "CRD016",
        "x-kubernetes-validations is malformed",
        Severity.WARNING,
        "CEL validation entries need a non-empty rule and only supported metadata fields.",
        "Provide a list of objects with a non-empty string 'rule'.",
    ),
    Rule(
        "CRD017",
        "conversion None leaves multi-version schemas drifted",
        Severity.WARNING,
        "With conversion: None different version schemas are not translated; data can be "
        "silently reshaped or pruned on read.",
        "Use a conversion webhook or keep all served version schemas equivalent.",
    ),
    Rule(
        "CRD018",
        "incompatible schema change across versions",
        Severity.ERROR,
        "Removed fields, type changes, newly required fields and tightened nullability destroy "
        "data or make previously valid objects unreadable.",
        "Provide a conversion webhook and a tested, lossless mapping for every served version.",
    ),
    Rule(
        "CRD019",
        "risky schema change across versions",
        Severity.WARNING,
        "Enum narrowing, default changes, format changes and stricter additionalProperties can "
        "reject or reinterpret existing objects.",
        "Audit the conversion mapping and add compatibility tests for affected paths.",
    ),
    Rule(
        "CRD020",
        "status subresource differs across versions",
        Severity.WARNING,
        "Inconsistent status subresources change update semantics between versions and confuse "
        "clients and controllers.",
        "Enable or disable the status subresource consistently for all served versions.",
    ),
    Rule(
        "CRD021",
        "deprecated version is the storage version",
        Severity.WARNING,
        "Storing data in a deprecated version prolongs migration risk and blocks removal.",
        "Move storage to a supported version and migrate existing objects.",
    ),
    Rule(
        "CRD022",
        "unknown-field preservation is asymmetric across versions",
        Severity.WARNING,
        "If one version preserves unknown fields and another prunes them, round-trip data can be "
        "lost before conversion runs.",
        "Align x-kubernetes-preserve-unknown-fields or model unknown data explicitly.",
    ),
    Rule(
        "CRD023",
        "listKind does not follow Kind+'List'",
        Severity.WARNING,
        "The conventional list kind is <Kind>List; deviations break generic tooling assumptions.",
        "Set spec.names.listKind to <Kind>List or omit it and let Kubernetes default it.",
    ),
    Rule(
        "CRD024",
        "list-map keys are invalid",
        Severity.ERROR,
        "A map list needs a non-empty, unique key set whose properties are scalar and present.",
        "Declare x-kubernetes-list-map-keys referencing scalar item properties.",
    ),
    Rule(
        "CRD025",
        "list-map keys declared without list-type map",
        Severity.WARNING,
        "x-kubernetes-list-map-keys has no effect unless x-kubernetes-list-type is 'map'.",
        "Set x-kubernetes-list-type: map or remove the unused keys.",
    ),
    Rule(
        "CRD026",
        "schema exceeds the analysis depth limit",
        Severity.ERROR,
        "Extremely deep schemas are rejected deterministically to protect offline analyzers "
        "from resource exhaustion.",
        "Flatten the schema or split the API into smaller resources.",
    ),
    Rule(
        "CRD027",
        "spec.scope is invalid",
        Severity.ERROR,
        "scope must be Namespaced or Cluster.",
        "Set spec.scope to Namespaced or Cluster.",
    ),
    Rule(
        "CRD101",
        "CRD exists in baseline but not in candidate",
        Severity.ERROR,
        "Deleting a CRD deletes all custom resources of that type and breaks clients.",
        "Keep the CRD or execute a documented, backed-up migration before removal.",
    ),
    Rule(
        "CRD102",
        "served version was removed or unserved",
        Severity.ERROR,
        "Removing a served version breaks clients and can orphan stored objects, as seen in "
        "Kubernetes issue #102641.",
        "Keep the version served until all clients and stored objects are migrated.",
    ),
    Rule(
        "CRD103",
        "storage version changed",
        Severity.WARNING,
        "Changing storage requires a controlled rewrite and rollback plan; an unconverted "
        "rollback can read the wrong shape.",
        "Verify the storage migration, rollout order and rollback path.",
    ),
    Rule(
        "CRD104",
        "conversion webhook was weakened to None",
        Severity.ERROR,
        "Removing conversion while multiple schemas differ causes silent data loss.",
        "Restore the conversion webhook or make all served schemas equivalent.",
    ),
    Rule(
        "CRD105",
        "breaking schema change versus baseline storage version",
        Severity.ERROR,
        "The candidate storage schema removes or retypes data that existing stored objects rely "
        "on.",
        "Use a lossless storage migration and keep old fields readable through conversion.",
    ),
    Rule(
        "CRD106",
        "risky schema change versus baseline storage version",
        Severity.WARNING,
        "Enum, default, format and additionalProperties changes can reject or reinterpret "
        "already-persisted objects.",
        "Add migration fixtures that exercise every affected schema path.",
    ),
    Rule(
        "CRD107",
        "new CRD is not present in baseline",
        Severity.NOTE,
        "A new API surface needs ownership, documentation and upgrade tests before production.",
        "Review the new CRD against platform API conventions and publish its contract.",
    ),
)

RULES: dict[str, Rule] = {rule.rule_id: rule for rule in _RULE_LIST}


def get_rule(rule_id: str) -> Rule:
    """Return rule metadata or raise a clear lookup error."""

    try:
        return RULES[rule_id]
    except KeyError as exc:
        raise KeyError(f"unknown rule id: {rule_id}") from exc


def all_rules() -> tuple[Rule, ...]:
    """Return rules in stable catalogue order."""

    return _RULE_LIST
