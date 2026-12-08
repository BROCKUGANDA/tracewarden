# Security policy

## Supported versions

TRACEWARDEN is pre-1.0. Only the latest release on `main` receives security
fixes.

## Reporting a vulnerability

**Do not open a public issue.** Report privately to the security team (see
`SECURITY.md` for the contact and PGP details). Include:

- affected component and version,
- a description and impact assessment,
- reproduction steps or a proof of concept,
- any suggested fix.

## What to expect

| Stage                     | Target                |
| ------------------------- | --------------------- |
| Acknowledgement           | within 3 business days |
| Triage and severity       | within 7 business days |
| Fix or mitigation plan    | within 30 days (high), 90 days (medium/low) |
| Public disclosure         | coordinated, after a fix ships |

## Severity

We use CVSS v3.1 as a starting point and adjust for context (a scoring
manipulation in the subnet may outweigh a nominal CVSS score). Severity maps
to the shared `Severity` contract: `critical`, `high`, `medium`, `low`,
`info`.

## Scope

In scope: the API, web app, SDKs, the Python core, and subnet services in this
repository. Out of scope: the Bittensor chain itself, third-party images, and
customer-owned agents.

## Safe harbor

Good-faith research that follows this policy, avoids privacy violations and
service disruption, and gives us reasonable time to respond will not be
pursued legally.

## Hardening guidelines for contributors

- Never commit secrets; `.env*` is ignored except `.env.example`.
- Treat every miner response and every trace as untrusted input.
- Validate at boundaries with the shared contracts (`TraceSchema`,
  `validateTrace`, pydantic models).
- Keep dependencies pinned; run CodeQL (`.github/workflows/codeql.yml`).
