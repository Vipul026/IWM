# Contributing & Engineering Standards

IWM$ is a private project. These standards apply to every change,
human or AI-assisted.

## Workflow

- `main` is the protected baseline. No direct commits to `main` once
  branch protection is enabled.
- Work on short-lived branches: `feat/<slug>`, `fix/<slug>`,
  `docs/<slug>`, `chore/<slug>`, `spec/<slug>`.
- Every change lands via pull request with a clear summary, test
  evidence, and known limitations.
- Conventional Commits: `feat:`, `fix:`, `docs:`, `test:`, `refactor:`,
  `chore:`, with scope where useful, e.g. `feat(guardian): fail closed on stale data`.
- Small, reviewable commits. No unrelated changes bundled together.

## Code standards (apply once implementation is authorised)

- Typed interfaces at every module boundary; no untyped `dict`/`any`
  crossing service contracts.
- Deterministic calculations separated from AI interpretation.
- Risk and Guardian code: 100% branch coverage target, property-based
  tests for sizing/limits, failure-injection tests mandatory.
- Lint, format, and type-check must pass in CI before merge.
- No secrets in code, config, logs, or commits. Environment/secret
  store only. Secret scanning enabled.
- Dependencies pinned with lockfiles; updates via reviewed PRs.
- Every decision/execution path must be reproducible from recorded
  versions and snapshots (see Phase 1 spec).

## Documentation

- Architecture decisions recorded as ADRs in `docs/adr/`.
- Design changes update the relevant spec in the same PR.
- README and runbooks kept current with behaviour.

## Safety gates

- Design approval ≠ implementation approval ≠ live-trading authorisation.
- Paper and live execution contexts stay isolated; live adapter remains
  disabled until separately authorised.
- The Execution Risk Guardian fails closed. Uncertainty is never approval.
