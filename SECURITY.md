# Security Policy — baysoz-crdlattice

**Baysöz Labs <baysozlabs@proton.me>**

## Supported versions

| Version | Supported |
|---|---|
| 1.x | Yes |
| < 1.0 | No |

Security fixes are issued for the latest 1.x release.

## Reporting a vulnerability

Report privately to **Baysöz Labs <baysozlabs@proton.me>**.

Include:

- Affected version and invocation.
- Minimal reproducer manifest or input (redact secrets).
- Observed behavior and expected behavior.
- Impact assessment (for example denial of service, incorrect gate result,
  SARIF injection, path handling).

Please do not open a public issue before a fix is available. We will acknowledge
receipt, validate the report, and coordinate disclosure. Do not include real
cluster credentials, private keys or customer data in a report.

## Threat model

`baysoz-crdlattice` is an offline analyzer that consumes untrusted manifest
files in CI.

**Assets**

- Integrity of gate decisions.
- Availability of the CI runner.
- Confidentiality of manifest content.
- Integrity of emitted SARIF/JSON artifacts.

**Adversary capabilities assumed**

- Can supply arbitrary YAML/JSON bytes, deeply nested structures, aliases,
  duplicate keys, huge documents and misleading field types.
- Can run the CLI with ordinary file permissions.
- Cannot modify the installed package or CI configuration.

**Out of scope**

- A compromised runner, package registry or GitHub account.
- Malicious plugins (the tool has no plugin execution).
- Secrets that the user embeds in manifests and then publishes in reports.

## Security controls

- **No network access.** The analyzer does not make network calls, fetch rules,
  contact clusters or send telemetry.
- **No subprocess execution.** Manifest content is never executed.
- **No credential access.** The tool reads only paths supplied by the caller.
- **Bounded input.** 8 MiB maximum input, 512 documents, 200,000 unique YAML
  nodes, nesting depth 256, 500,000 expansion/index operations.
- **Alias and recursion defenses.** Recursive aliases and duplicate mapping keys
  are rejected; alias expansion is budgeted.
- **Schema recursion caps.** Structural analysis stops at depth 64; schema diff
  stops at depth 64 and reports a deterministic depth-limit finding.
- **Safe YAML.** Construction uses `SafeLoader` semantics only; no arbitrary
  object construction.
- **Stable output.** Reports contain no timestamps or random data; findings are
  sorted deterministically.
- **Least-privilege CI.** The workflow uses `permissions: contents: read` and
  does not use repository secrets.
- **Small runtime surface.** One runtime dependency: PyYAML.

## Output sensitivity

Findings, witnesses and SARIF artifacts may quote manifest paths and values.
Treat reports as having at least the sensitivity of the input manifests. Do not
commit SARIF artifacts that contain sensitive field names or default values
unless your repository policy allows it.

## Dependency policy

- Runtime dependency versions are constrained in `pyproject.toml`.
- CI installs from public indexes and runs static and security scanners.
- Dependabot or equivalent review is recommended for PyYAML updates.

## Disclosure

We aim to:

1. Acknowledge a report within 5 business days.
2. Provide an initial assessment within 10 business days.
3. Release a fix and advisory for confirmed high-impact issues as soon as
   practical.

Credit is offered to reporters who wish to be named.

---

Baysöz Labs <baysozlabs@proton.me>
