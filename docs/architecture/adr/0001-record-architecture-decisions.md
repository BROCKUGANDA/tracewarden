# 0001: Record architecture decisions

- Status: Accepted
- Date: 2026-12-08

## Context

TRACEWARDEN spans a TypeScript monorepo, Python services, a Bittensor subnet,
and an enterprise product. Decisions about contracts, scoring and external
integrations will be revisited repeatedly, and the reasoning behind each one
matters as much as the outcome.

## Decision

We record every architecturally significant decision as a numbered ADR in
`docs/architecture/adr/`, using `template.md`. ADRs are immutable once
accepted: to change a decision, add a new ADR that supersedes the old one and
mark the old one `Superseded by NNNN`.

## Consequences

- Newcomers can read the decision history in order.
- Reviewers can object to a decision once, in the ADR, instead of relitigating
  it in every pull request.
- Small overhead per decision; skip ADRs for reversible, local choices.
