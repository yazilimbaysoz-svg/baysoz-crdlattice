# SPDX-License-Identifier: MIT
# Baysöz Labs <baysozlabs@proton.me>
"""Scan and diff orchestration for Kubernetes CustomResourceDefinitions."""

from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from baysoz_crdlattice.loader import InputError, load_file
from baysoz_crdlattice.model import Emit, Finding, LoadedDocument, ScanReport
from baysoz_crdlattice.rules import RULES
from baysoz_crdlattice.schema_diff import diff_schemas
from baysoz_crdlattice.structural import validate_schema
from baysoz_crdlattice.versions import (
    DNS_LABEL_PATTERN,
    GROUP_PATTERN,
    KIND_PATTERN,
    VERSION_PATTERN,
    as_mapping,
    conversion_of,
    conversion_strategy,
    conversion_webhook,
    has_status_subresource,
    names_of,
    preserves_unknown_fields,
    served_versions,
    spec_of,
    storage_versions,
    version_name,
    versions_of,
)

CRD_API_VERSION = "apiextensions.k8s.io/v1"
CRD_KIND = "CustomResourceDefinition"
MANIFEST_SUFFIXES = frozenset({".yaml", ".yml", ".json"})


@dataclass(slots=True)
class CrdRef:
    """A CRD document with its location inside a possibly multi-resource file."""

    document: LoadedDocument
    crd: dict[str, Any]
    base_pointer: str = ""

    @property
    def spec(self) -> dict[str, Any]:
        return spec_of(self.crd)

    @property
    def name(self) -> str:
        metadata = as_mapping(self.crd.get("metadata"))
        name = metadata.get("name")
        if isinstance(name, str) and name:
            return name
        names = names_of(self.spec)
        plural = names.get("plural")
        group = self.spec.get("group")
        if isinstance(plural, str) and isinstance(group, str):
            return f"{plural}.{group}"
        return "<unnamed-crd>"

    @property
    def api_version(self) -> str:
        value = self.crd.get("apiVersion")
        return value if isinstance(value, str) else ""


def _iter_crd_refs(documents: list[LoadedDocument]) -> list[CrdRef]:
    refs: list[CrdRef] = []
    for document in documents:
        data = document.data
        if not isinstance(data, dict):
            continue
        kind = data.get("kind")
        if kind == CRD_KIND:
            refs.append(CrdRef(document=document, crd=data))
            continue
        if kind not in {"List", "CustomResourceDefinitionList"}:
            continue
        items = data.get("items")
        if not isinstance(items, list):
            continue
        for index, item in enumerate(items):
            if isinstance(item, dict) and item.get("kind") == CRD_KIND:
                refs.append(
                    CrdRef(
                        document=document,
                        crd=item,
                        base_pointer=f"/items/{index}",
                    )
                )
    return refs


def _emitter(report: ScanReport, ref: CrdRef) -> Emit:
    def emit(rule_id: str, message: str, pointer: str, witness: str) -> None:
        full_pointer = f"{ref.base_pointer}{pointer}"
        rule = RULES[rule_id]
        report.add(
            Finding(
                rule_id=rule_id,
                severity=rule.severity,
                message=message,
                source=ref.document.source,
                pointer=full_pointer,
                line=ref.document.line_for(full_pointer),
                resource=ref.name,
                witness=witness,
            )
        )

    return emit


def _validate_names(spec: dict[str, Any], emit: Emit) -> None:
    names = names_of(spec)
    group = spec.get("group")
    plural = names.get("plural")
    singular = names.get("singular")
    kind = names.get("kind")
    list_kind = names.get("listKind")

    if isinstance(group, str) and group and not GROUP_PATTERN.match(group):
        emit("CRD002", f"spec.group {group!r} is not a DNS subdomain", "/spec/group", group)

    for field, value, pattern in (
        ("plural", plural, DNS_LABEL_PATTERN),
        ("singular", singular, DNS_LABEL_PATTERN),
        ("kind", kind, KIND_PATTERN),
        ("listKind", list_kind, KIND_PATTERN),
    ):
        if value is None:
            if field in {"plural", "kind"}:
                emit(
                    "CRD003",
                    f"spec.names.{field} is required",
                    f"/spec/names/{field}",
                    "",
                )
            continue
        if not isinstance(value, str):
            emit("CRD003", f"spec.names.{field} must be a string", f"/spec/names/{field}", "")
        elif not pattern.match(value):
            emit(
                "CRD003",
                f"spec.names.{field} {value!r} is not a valid identifier",
                f"/spec/names/{field}",
                value,
            )

    if isinstance(kind, str) and isinstance(list_kind, str) and list_kind != f"{kind}List":
        emit(
            "CRD023",
            f"listKind {list_kind!r} does not follow {kind!r} + 'List'",
            "/spec/names/listKind",
            f"expected={kind}List",
        )

    short_names = names.get("shortNames")
    if short_names is not None:
        if not isinstance(short_names, list):
            emit("CRD003", "spec.names.shortNames must be a list", "/spec/names/shortNames", "")
        else:
            seen: set[str] = set()
            for index, short_name in enumerate(short_names):
                pointer = f"/spec/names/shortNames/{index}"
                if not isinstance(short_name, str) or not DNS_LABEL_PATTERN.match(short_name):
                    emit(
                        "CRD003",
                        f"short name {short_name!r} is not a valid DNS label",
                        pointer,
                        "",
                    )
                elif short_name in seen:
                    emit("CRD003", f"duplicate short name {short_name!r}", pointer, "")
                else:
                    seen.add(short_name)

    categories = names.get("categories")
    if categories is not None:
        if not isinstance(categories, list):
            emit("CRD003", "spec.names.categories must be a list", "/spec/names/categories", "")
        else:
            seen_categories: set[str] = set()
            for index, category in enumerate(categories):
                pointer = f"/spec/names/categories/{index}"
                if not isinstance(category, str) or not DNS_LABEL_PATTERN.match(category):
                    emit("CRD003", f"category {category!r} is not a valid DNS label", pointer, "")
                elif category == "all":
                    emit("CRD004", "category 'all' is reserved by Kubernetes", pointer, "")
                elif category in seen_categories:
                    emit("CRD003", f"duplicate category {category!r}", pointer, "")
                else:
                    seen_categories.add(category)


def _validate_identity(ref: CrdRef, emit: Emit) -> None:
    metadata = as_mapping(ref.crd.get("metadata"))
    name_value = metadata.get("name")
    if not isinstance(name_value, str) or not name_value:
        emit("CRD001", "metadata.name is required", "/metadata/name", "")
        return
    names = names_of(ref.spec)
    plural = names.get("plural")
    group = ref.spec.get("group")
    if isinstance(plural, str) and isinstance(group, str):
        expected = f"{plural}.{group}"
        if name_value != expected:
            emit(
                "CRD001",
                f"metadata.name {name_value!r} does not equal {expected!r}",
                "/metadata/name",
                f"expected={expected}",
            )


def _validate_webhook(spec: dict[str, Any], emit: Emit) -> None:
    webhook = conversion_webhook(spec)
    if not webhook:
        emit(
            "CRD011",
            "conversion strategy Webhook requires spec.conversion.webhook",
            "/spec/conversion/webhook",
            "",
        )
        return
    reviews = webhook.get("conversionReviewVersions")
    if (
        not isinstance(reviews, list)
        or not reviews
        or any(not isinstance(item, str) or not item for item in reviews)
    ):
        emit(
            "CRD011",
            "conversionReviewVersions must be a non-empty list of strings",
            "/spec/conversion/webhook/conversionReviewVersions",
            "",
        )
    elif "v1" not in reviews:
        emit(
            "CRD012",
            "conversionReviewVersions should include 'v1'",
            "/spec/conversion/webhook/conversionReviewVersions",
            f"versions={reviews!r}",
        )

    client_config = as_mapping(webhook.get("clientConfig"))
    url = client_config.get("url")
    service = client_config.get("service")
    has_url = isinstance(url, str) and bool(url)
    has_service = isinstance(service, dict) and bool(service)
    if has_url == has_service:
        emit(
            "CRD011",
            "clientConfig must contain exactly one of url or service",
            "/spec/conversion/webhook/clientConfig",
            f"url={has_url} service={has_service}",
        )

    if has_url:
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.netloc:
            emit(
                "CRD011",
                "conversion webhook url must be an absolute https URL",
                "/spec/conversion/webhook/clientConfig/url",
                url,
            )

    if has_service:
        namespace = service.get("namespace")
        name = service.get("name")
        if not isinstance(namespace, str) or not namespace:
            emit(
                "CRD011",
                "conversion webhook service.namespace is required",
                "/spec/conversion/webhook/clientConfig/service/namespace",
                "",
            )
        if not isinstance(name, str) or not name:
            emit(
                "CRD011",
                "conversion webhook service.name is required",
                "/spec/conversion/webhook/clientConfig/service/name",
                "",
            )
        port = service.get("port")
        if port is not None and (
            not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535
        ):
            emit(
                "CRD011",
                "conversion webhook service.port must be an integer between 1 and 65535",
                "/spec/conversion/webhook/clientConfig/service/port",
                f"port={port!r}",
            )
        path = service.get("path")
        if path is not None and (not isinstance(path, str) or not path.startswith("/")):
            emit(
                "CRD011",
                "conversion webhook service.path must start with '/'",
                "/spec/conversion/webhook/clientConfig/service/path",
                f"path={path!r}",
            )

    ca_bundle = client_config.get("caBundle")
    if ca_bundle is not None:
        if not isinstance(ca_bundle, str) or not ca_bundle:
            emit(
                "CRD011",
                "caBundle must be a non-empty base64 string",
                "/spec/conversion/webhook/clientConfig/caBundle",
                "",
            )
        else:
            try:
                base64.b64decode(ca_bundle, validate=True)
            except (binascii.Error, ValueError):
                emit(
                    "CRD011",
                    "caBundle is not valid base64",
                    "/spec/conversion/webhook/clientConfig/caBundle",
                    "",
                )


def _validate_versions(ref: CrdRef, emit: Emit) -> None:
    spec = ref.spec
    versions = versions_of(spec)
    if not versions:
        emit("CRD005", "spec.versions must contain at least one version", "/spec/versions", "")
        return

    seen: dict[str, int] = {}
    for index, version in enumerate(versions):
        name = version_name(version)
        if not name:
            emit("CRD005", "version name is required", f"/spec/versions/{index}/name", "")
        elif VERSION_PATTERN.match(name) is None:
            emit(
                "CRD003",
                f"version name {name!r} is not a valid Kubernetes version identifier",
                f"/spec/versions/{index}/name",
                name,
            )
        if name in seen:
            emit(
                "CRD005",
                f"duplicate version name {name!r}",
                f"/spec/versions/{index}/name",
                f"first_index={seen[name]}",
            )
        else:
            seen[name] = index

    storage = storage_versions(versions)
    if len(storage) != 1:
        emit(
            "CRD006",
            f"expected exactly one storage version, found {len(storage)}",
            "/spec/versions",
            f"storage_versions={[version_name(item) for item in storage]!r}",
        )
    elif storage[0].get("served") is not True:
        emit(
            "CRD007",
            f"storage version {version_name(storage[0])!r} is not served",
            "/spec/versions",
            f"storage={version_name(storage[0])}",
        )

    served = served_versions(versions)
    for index, version in enumerate(versions):
        if version.get("served") is True and version.get("schema") is None:
            emit(
                "CRD008",
                f"served version {version_name(version)!r} has no schema",
                f"/spec/versions/{index}/schema",
                "",
            )
        elif version.get("served") is True:
            schema = as_mapping(version.get("schema"))
            if "openAPIV3Schema" not in schema:
                emit(
                    "CRD008",
                    f"served version {version_name(version)!r} has no openAPIV3Schema",
                    f"/spec/versions/{index}/schema",
                    "",
                )

    if storage and storage[0].get("deprecated") is True:
        emit(
            "CRD021",
            f"deprecated version {version_name(storage[0])!r} is used for storage",
            "/spec/versions",
            f"storage={version_name(storage[0])}",
        )

    served_status = {has_status_subresource(version) for version in served}
    if len(served_status) > 1:
        emit(
            "CRD020",
            "served versions disagree on the status subresource",
            "/spec/versions",
            f"status_subresource={sorted(served_status)!r}",
        )

    preserved = {
        preserves_unknown_fields(version) for version in served if version.get("schema") is not None
    }
    if len(preserved) > 1:
        emit(
            "CRD022",
            "served versions disagree on x-kubernetes-preserve-unknown-fields",
            "/spec/versions",
            f"preserve_unknown_fields={sorted(preserved)!r}",
        )


def _validate_conversion(ref: CrdRef, emit: Emit) -> None:
    spec = ref.spec
    conversion = conversion_of(spec)
    if not conversion:
        strategy = "None"
    else:
        strategy = conversion_strategy(spec)
    if strategy not in {"None", "Webhook"}:
        emit(
            "CRD010",
            f"invalid conversion strategy {strategy!r}",
            "/spec/conversion/strategy",
            f"strategy={strategy!r}",
        )
        return
    if strategy == "Webhook":
        _validate_webhook(spec, emit)

    versions = versions_of(spec)
    storage = storage_versions(versions)
    if len(storage) != 1:
        return
    storage_version = storage[0]
    storage_schema = as_mapping(storage_version.get("schema")).get("openAPIV3Schema")
    storage_name = version_name(storage_version)
    for index, version in enumerate(versions):
        name = version_name(version)
        if version.get("served") is not True or name == storage_name:
            continue
        if not isinstance(storage_schema, dict):
            continue
        version_schema = as_mapping(version.get("schema")).get("openAPIV3Schema")
        if not isinstance(version_schema, dict):
            continue
        if strategy == "None":
            if version_schema != storage_schema:
                changes = diff_schemas(storage_schema, version_schema)
                first = changes[0] if changes else None
                witness = (
                    f"first_change={first.kind}@{first.pointer}"
                    if first is not None
                    else "schemas differ only by additive or non-material fields"
                )
                emit(
                    "CRD017",
                    f"version {name!r} schema differs from storage {storage_name!r} "
                    "while conversion is None",
                    f"/spec/versions/{index}/schema/openAPIV3Schema",
                    witness,
                )
        else:
            for change in diff_schemas(storage_schema, version_schema):
                rule_id = "CRD018" if change.breaking else "CRD019"
                emit(
                    rule_id,
                    f"{change.kind}: {change.detail}",
                    f"/spec/versions/{index}/schema/openAPIV3Schema{change.pointer}",
                    f"storage={storage_name} target={name} path={change.pointer}",
                )


def scan_ref(ref: CrdRef, report: ScanReport) -> None:
    """Run every single-document rule against one CRD reference."""

    emit = _emitter(report, ref)
    _validate_identity(ref, emit)
    if ref.api_version != CRD_API_VERSION:
        emit(
            "CRD009",
            f"unsupported apiVersion {ref.api_version!r}; expected {CRD_API_VERSION!r}",
            "/apiVersion",
            ref.api_version,
        )
        return

    spec = ref.spec
    group = spec.get("group")
    if not isinstance(group, str) or not group:
        emit("CRD002", "spec.group is required", "/spec/group", "")
    _validate_names(spec, emit)

    scope = spec.get("scope")
    if scope not in {"Namespaced", "Cluster"}:
        emit(
            "CRD027",
            f"invalid spec.scope {scope!r}",
            "/spec/scope",
            f"scope={scope!r}",
        )

    if spec.get("preserveUnknownFields") is True:
        emit(
            "CRD014",
            "spec.preserveUnknownFields must not be true in apiextensions v1",
            "/spec/preserveUnknownFields",
            "",
        )
    elif "preserveUnknownFields" in spec and not isinstance(
        spec.get("preserveUnknownFields"), bool
    ):
        emit(
            "CRD014",
            "spec.preserveUnknownFields must be a boolean",
            "/spec/preserveUnknownFields",
            "",
        )

    _validate_versions(ref, emit)

    versions = versions_of(spec)
    for index, version in enumerate(versions):
        schema = as_mapping(version.get("schema")).get("openAPIV3Schema")
        if isinstance(schema, dict):
            validate_schema(
                schema,
                f"/spec/versions/{index}/schema/openAPIV3Schema",
                emit,
                is_root=True,
            )

    _validate_conversion(ref, emit)


def _expand_manifest_paths(paths: list[Path]) -> list[Path]:
    expanded: list[Path] = []
    for path in paths:
        if not path.is_dir():
            expanded.append(path)
            continue
        files = sorted(
            item
            for item in path.rglob("*")
            if item.is_file() and item.suffix.lower() in MANIFEST_SUFFIXES
        )
        if not files:
            raise InputError(
                "no YAML or JSON manifests found in directory",
                source=str(path),
            )
        expanded.extend(files)
    return expanded


def _load_documents(paths: list[Path]) -> list[LoadedDocument]:
    documents: list[LoadedDocument] = []
    for path in _expand_manifest_paths(paths):
        documents.extend(load_file(path))
    return documents


def _collect_refs(paths: list[Path]) -> tuple[list[CrdRef], ScanReport]:
    expanded = _expand_manifest_paths(paths)
    report = ScanReport(command="scan", sources=[str(path) for path in expanded])
    refs: list[CrdRef] = []
    for path in expanded:
        refs.extend(_iter_crd_refs(load_file(path)))
    if not refs:
        source = str(paths[0]) if paths else "<input>"
        raise InputError("no CustomResourceDefinition documents found", source=source)
    seen: set[str] = set()
    for ref in refs:
        if ref.name not in seen:
            seen.add(ref.name)
            report.crd_names.append(ref.name)
    return refs, report


def scan_paths(paths: list[Path]) -> ScanReport:
    """Scan one or more local files and return a deterministic report."""

    refs, report = _collect_refs(paths)
    for ref in refs:
        scan_ref(ref, report)
    return report


def _index_by_name(refs: list[CrdRef]) -> dict[str, CrdRef]:
    indexed: dict[str, CrdRef] = {}
    duplicates: set[str] = set()
    for ref in refs:
        if ref.name in indexed:
            duplicates.add(ref.name)
        else:
            indexed[ref.name] = ref
    if duplicates:
        raise InputError(
            f"duplicate CRD names in input: {sorted(duplicates)!r}",
            source=refs[0].document.source,
        )
    return indexed


def diff_paths(baseline_path: Path, candidate_path: Path) -> ScanReport:
    """Compare CRD API surfaces from a baseline to a candidate revision."""

    baseline_documents = _load_documents([baseline_path])
    candidate_documents = _load_documents([candidate_path])
    baseline_refs = _iter_crd_refs(baseline_documents)
    candidate_refs = _iter_crd_refs(candidate_documents)
    if not baseline_refs and not candidate_refs:
        raise InputError(
            "no CustomResourceDefinition documents found",
            source=str(baseline_path),
        )
    baseline = _index_by_name(baseline_refs)
    candidate = _index_by_name(candidate_refs)
    report = ScanReport(
        command="diff",
        sources=[str(baseline_path), str(candidate_path)],
        crd_names=sorted(set(baseline) | set(candidate)),
    )

    for name in sorted(baseline):
        old_ref = baseline[name]
        new_ref = candidate.get(name)
        old_emit = _emitter(report, old_ref)
        if new_ref is None:
            old_emit(
                "CRD101",
                f"CRD {name!r} is removed from the candidate",
                "/metadata/name",
                name,
            )
            continue
        new_emit = _emitter(report, new_ref)

        old_versions = versions_of(old_ref.spec)
        new_versions = versions_of(new_ref.spec)
        old_served = {version_name(version) for version in served_versions(old_versions)}
        new_served = {version_name(version) for version in served_versions(new_versions)}
        for removed in sorted(old_served - new_served):
            new_emit(
                "CRD102",
                f"served version {removed!r} was removed or unserved",
                "/spec/versions",
                f"version={removed}",
            )

        old_storage = storage_versions(old_versions)
        new_storage = storage_versions(new_versions)
        old_storage_name = version_name(old_storage[0]) if len(old_storage) == 1 else ""
        new_storage_name = version_name(new_storage[0]) if len(new_storage) == 1 else ""
        if old_storage_name and new_storage_name and old_storage_name != new_storage_name:
            new_emit(
                "CRD103",
                f"storage version changed from {old_storage_name!r} to {new_storage_name!r}",
                "/spec/versions",
                f"baseline={old_storage_name} candidate={new_storage_name}",
            )

        old_strategy = conversion_strategy(old_ref.spec)
        new_strategy = conversion_strategy(new_ref.spec)
        if old_strategy == "Webhook" and new_strategy in {"", "None"} and len(new_served) > 1:
            new_emit(
                "CRD104",
                "conversion webhook was removed while multiple served versions remain",
                "/spec/conversion",
                f"baseline={old_strategy} candidate={new_strategy or 'None'}",
            )

        old_by_name = {version_name(version): version for version in old_versions}
        new_by_name = {version_name(version): version for version in new_versions}
        new_index_by_name = {
            version_name(version): index for index, version in enumerate(new_versions)
        }
        for version_name_value in sorted(old_served & new_served):
            if not version_name_value:
                continue
            old_version = old_by_name[version_name_value]
            new_version = new_by_name[version_name_value]
            old_schema = as_mapping(old_version.get("schema")).get("openAPIV3Schema")
            new_schema = as_mapping(new_version.get("schema")).get("openAPIV3Schema")
            if not isinstance(old_schema, dict) or not isinstance(new_schema, dict):
                continue
            new_index = new_index_by_name[version_name_value]
            for change in diff_schemas(old_schema, new_schema):
                rule_id = "CRD105" if change.breaking else "CRD106"
                new_emit(
                    rule_id,
                    f"{change.kind}: {change.detail}",
                    f"/spec/versions/{new_index}/schema/openAPIV3Schema{change.pointer}",
                    f"version={version_name_value} path={change.pointer}",
                )

    for name in sorted(set(candidate) - set(baseline)):
        new_ref = candidate[name]
        new_emit = _emitter(report, new_ref)
        new_emit(
            "CRD107",
            f"CRD {name!r} is new relative to the baseline",
            "/metadata/name",
            name,
        )
    return report
