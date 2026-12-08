# Security Policy

TRACEWARDEN takes the security of the platform and of the agents it protects
seriously.

## Reporting a vulnerability

**Please do not file public issues for security problems.**

Report privately to the maintainers through GitHub's private vulnerability
reporting on this repository (Security tab → "Report a vulnerability"), or
contact the security owners listed in `.github/CODEOWNERS`.

Include: affected component, version/commit, impact, reproduction steps, and
any proof of concept. We will acknowledge within 3 business days and keep you
updated through triage and fix.

## Supported versions

Pre-1.0: only the latest release on `main` receives fixes.

## Scope

In scope: the API, web app, SDKs, the Python core, and subnet services in
this repository. Out of scope: the Bittensor chain, third-party images, and
customer-owned agents.

Full policy, severity handling and safe harbor:
[`docs/security/security-policy.md`](docs/security/security-policy.md).
Threat model: [`docs/security/threat-model.md`](docs/security/threat-model.md).
