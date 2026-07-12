# Drive implementation review — round 1

> **Reviewed tree:** uncommitted working tree based on `f3ad97e44bf7693d33b144f6e19ab30d1d97e127`
>
> **Review inputs:** [`../design.md`](../design.md), [`../impl-plan.md`](../impl-plan.md), [`../implementation-notes.md`](../implementation-notes.md), the complete tracked diff, all new untracked files, and ten focused critic audits.
>
> **Scope:** review only. No implementation source or test was edited by this audit.

## Verdict

**Not ready to merge.** The implementation is broad and mostly follows the intended ownership model, but the audit confirms release-blocking defects in authorization, Laboratory trust boundaries, graph/store integrity, durable lifecycle behavior, registration resolution, command dispatch, and frontend optimistic concurrency.

The findings are split into:

- [`findings.md`](findings.md) — confirmed, prioritized defects and required regression tests;
- [`coverage-and-verification.md`](coverage-and-verification.md) — verification performed, gaps, and the required rerun matrix;
- [`accepted-deviations.md`](accepted-deviations.md) — deviations or suggestions that were reviewed and are not treated as defects.

## Severity summary

| Severity | Count | Meaning |
|---|---:|---|
| Critical | 4 | Security boundary bypass or canonical data integrity/lifecycle loss |
| High | 18 | Broken core behavior, parity, durability, or user-visible correctness |
| Medium | 19 | Important correctness, robustness, observability, or UX defects |

## Mandatory repair order

1. **Security boundary:** R1-01 through R1-04.
2. **Canonical runtime/storage/distributed correctness:** R1-05 through R1-16 plus R1-43.
3. **Managed registration/settings/command correctness:** R1-17 through R1-21.
4. **Product surfaces and hardening:** all retained Medium findings (R1-22 through R1-42, excluding removed R1-26 and R1-34).
5. Add fail-first regression coverage for every repaired finding.
6. Run the full audit loop from `CLAUDE.md`, including unit, integration, required local E2E journeys, frontend Vitest/build, Black, Ruff, file-size and dependency-graph gates.

## Important review rule applied

A plan mismatch was **not** automatically classified as a defect. Each reported item was retained only when:

1. the underlying design invariant remains reasonable for this codebase;
2. the implementation demonstrably violates that invariant or its own public contract; and
3. the violation has a concrete behavioral, integrity, security, or release-completeness consequence.

Duplicates from the focused audits were consolidated. Reasonable deviations are documented separately rather than criticized.
