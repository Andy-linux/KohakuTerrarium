# Round-3d repair — response to `round3c-status.md`

> **Reviewed:** the five stabilization defects in
> [`round3c-status.md`](./round3c-status.md) (SHA-256
> `c898c4e68731af7cc95a05b874db8755d681a9ac863ead1266c282e49a8ef334`), plus the
> documentation and Git-state notes.
>
> **Result:** all five are fixed along the architectural lines the reviewer
> proposed — reusable primitives, not one-off patches — each with a fail-first
> regression encoding the exact reproduction. Per-finding record in
> [`fix-report.md`](./fix-report.md) §4e. Nothing committed. The framing that
> the same invariants were violated one boundary over is accepted; the fixes
> are written to hold across the neighboring paths, not just the reproduced one.

## Release blockers

| # | Invariant | Fix | Fail-first regression |
|---|-----------|-----|----------------------|
| 1 | Cache authority — one uniqueness primitive | New `resolve_unique_home(cache, kind, object_id, nodes, probe, *, generation, fence)` probes ALL nodes, returns only on exactly one claimant, and on a duplicate **quarantines the id + invalidates any cached route**; probe failure → `DriveRouteIndeterminateError` (never trusts partial); cache entries bound to topology generation; quarantined ids get no fast path. Drive resolution, fan-out, and delivery replay all route through it — including the production caller `multi_node_ops._resolve_delivery_home` (`drive/multi_node.py`, `drive/multi_node_ops.py`) | `test_prewarmed_route_duplicate_fanout_quarantines_and_reprobes` (1a: pre-warmed cache A → duplicate fan-out clears+quarantines, next write re-probes/raises, `calls == []`); `test_duplicate_delivery_is_integrity_not_first_wins` (1b) |
| 2 | Transaction-current recovery admission | Admission moved INSIDE the `_run_mutation` transaction: it re-reads txn-current status / assignment / live rows, enforces a **unique recovery key** (≤1 non-superseded recovery per drive+epoch), re-checks backpressure, and validates an externally-computed readiness **version token** — the registration readiness callback never runs under the SQLite lock. Uncertain rows are superseded only when admission returns true (`drive/manager_reconcile.py`, `manager_readiness.py`, new `manager_admit.py`) | `test_block_between_preflight_and_commit_defers_recovery` (BLOCKED between preflight and commit → no recovery, uncertain retained); `test_concurrent_reconciles_admit_exactly_one_recovery` (barrier past preflight → exactly one recovery row) |
| 3 | Offline SQLite consistency | The read-only sidecar open is WAL-aware: `?mode=ro` when a `-wal` companion exists (committed WAL rows read consistently), `?immutable=1` only when fully checkpointed (nothing in a WAL to miss, and no `-wal`/`-shm` companions spawned — preserving the round-3c non-mutation guard); one deferred read transaction; raw SQLite mapped to typed `DriveConflictError`/`DriveError` → HTTP **409, never 500** (`drive/store.py`, `api/routes/persistence/saved_drives.py`) | `test_committed_wal_rows_are_read_offline` (WAL-only committed row is returned; `immutable=1` missed it); `test_route_busy_sidecar_returns_409` (live writer → 409, not a stale 200 or a 500) |

## Additional defects

| # | Invariant | Fix | Fail-first regression |
|---|-----------|-----|----------------------|
| 4 | Caller-visible durability | `save_settings()` returns a typed `SaveSettingsResult(durability=SaveDurability.FULL \| FILE_ONLY)` (subclassing `DriveSettings` so `dataclasses.replace` callers keep working) and emits a structured WARNING when only file-content durability held (`studio/identity/drive_settings.py`) | `test_dir_barrier_einval_reports_file_only_and_warns` (EINVAL → `FILE_ONLY` + WARNING); `test_normal_save_reports_full_durability` |
| 5 | Migration-lock lifecycle | (a) deadline checked BEFORE the slow completeness probe → `_MIGRATE_LOCK_TIMEOUT_S` is a strict bound; (b) failed migration cleans its `.migrating.<uuid>` temp (try/finally); (c) pinned that the migrate-lock file is excluded from every sidecar-family teardown path (`drive/store_migration.py`) | `test_deadline_enforced_before_slow_completeness_probe`; `test_failed_migration_leaves_no_migrating_temp`; `test_migrate_lock_survives_sidecar_family_teardown` |

## Two judgment calls, disclosed

- **Snapshot open (blocker 3):** the reviewer asked for `mode=ro` *unconditionally*. A pure `mode=ro` open **spawns `-wal`/`-shm` companions on a checkpointed sidecar**, which would re-break the round-3c non-mutation guard (`test_reading_existing_sidecar_does_not_mutate`). The WAL-presence hybrid uses `mode=ro` exactly when there is a WAL to respect and `immutable=1` only when there is demonstrably nothing in a WAL to miss — satisfying both the WAL-consistency requirement and the no-mutation invariant, with no defect scenario (stale / miss / error / 500) reintroduced. If the product requires *zero* WAL/SHM interaction even for consistency, the alternative is to refuse WAL-backed live sessions with 409 outright; flagged for a decision.
- **`SaveSettingsResult` shape (defect 4):** returned as a `DriveSettings` **subclass** rather than a composition wrapper, because in-repo callers do `dataclasses.replace(result, ...)` and read `.revision`/`.runtime`/`.registrations`. Full propagation of `durability` through HTTP / CLI / frontend is a follow-up noted in the type's docstring; the studio boundary now carries it.

## Ship-gate

| Gate | Result |
|---|---|
| `pytest tests/unit/` + `tests/integration/` (combined) | **12,907 passed, 12 skipped** |
| `pytest tests/e2e/` required-6 | **50 passed** |
| `black --check` / `ruff check` (src + tests) | clean (1,387 files) |
| File-size guard | green; every touched file ≤600 (`drive_settings.py` and `store.py` sit exactly at 600 — a follow-up split is advisable before either grows again) |
| Frontend | unchanged this round (all five fixes backend); vitest 788 / build green stand from round-3 |

`manager_readiness.py` grew past 600 while adding the in-txn admission; it was
split by extracting `manager_admit.py` (readiness-token machinery), so both stay
under the cap.

## On the documentation and Git-state notes

- **`fix-report.md` header** — corrected to five passes; the history now records
  round-3c (§4d) and this round (round-3d, §4e), and the companion list includes
  `round3b-status.md` and `round3b-status-response.md`.
- **Stale "three repair passes" boilerplate** — the only remaining instance was
  the "corrected to four" line in `round3b-status-response.md`, now corrected to
  five; `implementation-notes.md` carries no stale count.
- **Empty index / `plans/` ignored / e2e #145 + 39 Prettier baseline** —
  unchanged and not claimed otherwise; these remain the maintainer's calls.
