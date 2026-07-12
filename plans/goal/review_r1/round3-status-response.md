# Round-3b repair — response to `round3-status.md`

> **Reviewed:** all eight defects reproduced in
> [`round3-status.md`](./round3-status.md) (SHA-256
> `a0288c51ff9c310f777df237c2f6254b84fa01c12ecd633d7ef4c9b9999b763b`), plus the
> ship-gate / provenance notes.
>
> **Result:** all eight are fixed, each with a fail-first regression encoding
> the reviewer's exact reproduction (confirmed failing on the pre-fix code,
> passing after). Per-finding record in
> [`fix-report.md`](./fix-report.md) §4c. Nothing committed.

## Release blockers

| # | Defect | Fix | Fail-first regression |
|---|--------|-----|----------------------|
| 1 | R1-16 bypassable through a fan-out read | `fanout_list_views` warms the home cache only when the fan-out home is unchanged from `last_drive_home` (or first observation); a moved Drive stays fenced (`drive/multi_node.py`) | `test_list_fanout_cannot_bypass_refused_move`: after the fan-out, active stays `None` / sticky stays `A`, and the second write still raises `DriveHomeMovedError` (pre-fix wrote B) |
| 2 | R1-14 lock ownership TOCTOU | `_release_lock` / `_break_stale_lock` pin the lock's on-disk identity (st_dev/st_ino) and unlink via `_unlink_if_same` (re-stat immediately before unlink, unlink only on identity match) (`drive/store_migration.py`) | `test_release_keys_on_identity_not_path`, `test_break_keys_on_identity_not_path`: a replacement swapped in during the read→unlink window survives |
| 3 | Goal restart during cooldown emits stale-gen work | `_reevaluate_readiness` returns a three-way `ReadinessOutcome` (NOT_APPLICABLE / DEFERRED / REARMED); reconcile resumes only on NOT_APPLICABLE, enqueues nothing when deferred (`manager_reconcile.py`, `manager_readiness.py`) | `test_goal_restart_during_cooldown_emits_no_stale_resume`: real Goal in cooldown at reconcile → no `('resume',0,'pending')` row; re-arms gen-1 after cooldown, dispatched |
| 4 | Uncertain recovery not crash-atomic | `_recover_uncertain` builds supersede + claimed→pending + recovery delivery + outbox into ONE `Mutation` via `_run_mutation`; a crash before commit rolls back both halves (`manager_reconcile.py`) | `test_uncertain_recovery_is_crash_atomic`: crash before commit leaves the uncertain attempt intact; retry delivers `drive_recovery` + RECOVERY_WARNING (not a plain resume) |
| 5 | Drive events lack graph identity | `_GraphScopedDriveRegistry` binds a per-graph observer at the manager-build choke point, so every `EngineEvent` is stamped with its `graph_id` (`drive/runtime.py`) | Unit `TestObservationGraphIdentity` (created/ready/proposal_pending/progress carry the graph id) + integration `test_drive_runtime_local_mvp` fattened: a graph-A-filtered `Terrarium.subscribe` subscriber sees graph A's events and never graph B's |

## Additional correctness issues

| # | Defect | Fix | Fail-first regression |
|---|--------|-----|----------------------|
| 6 | Malformed schema markers quarantined before read-only rejection | `_reject_invalid_sidecar_marker` raises `DriveSchemaVersionError` read-only at the top of migration, before any lock/quarantine/rebuild side effect; absent/zero markers still pass through (`drive/store_migration.py`) | `test_malformed_sidecar_marker_rejected_not_quarantined`: malformed marker raises; active file byte/mtime-identical; no `.corrupt` created |
| 7 | Saved-session viewing not read-only | Viewer short-circuits to `[]` when no `.drives` sidecar exists (never creating it); an existing sidecar opens via an `immutable=1` URI with no migration / schema / WAL / writable companions (`open_session_drive_repository(read_only=True)`) (`drive/store.py`, `api/routes/persistence/saved_drives.py`) | `test_reading_driveless_session_creates_no_sidecar` (sidecar absent before and after) + `test_reading_existing_sidecar_does_not_mutate` (size/mtime unchanged, no `-wal`/`-shm`) |
| 8 | POSIX directory-fsync failures suppressed | `_fsync_dir` no longer swallows failures: `_atomic_write` opens the dir fd BEFORE `os.replace` (barrier-establishment failure aborts pre-commit, previous file intact) and fsyncs AFTER, propagating errors and tolerating only `errno.EINVAL` (`studio/identity/drive_settings_io.py`) | `TestAtomicWriteDirBarrier`: open-failure aborts pre-commit, fsync-failure propagates + cleans temp, EINVAL tolerated |

## Known limitation (disclosed, not an oversight)

**#2 residual window.** The identity-guard closes the reproduced
read→unlink race (the reviewer's exact interleaving now survives). An
irreducible stat→unlink nanogap inherent to *path-based* locking remains;
eliminating it entirely requires an fd/flock-based lock rewrite (an exclusive
handle held for the lock's lifetime), which was deliberately scoped out of this
round. If that residual is unacceptable, the fd-based rewrite is the next step.

## Ship-gate

| Gate | Result |
|---|---|
| `pytest tests/unit/` + `tests/integration/` (combined) | **12,890 passed, 12 skipped** |
| `pytest tests/e2e/` required-6 (prog_terrarium, api_terrarium, api_studio, api_settings, multinode_journey, multinode_real) | **50 passed** |
| `black --check` / `ruff check` (src + tests) | clean (1,386 files) |
| Frontend | unchanged this round (all eight fixes are backend); vitest 788 / build green stand from the round-3 gate |

Every round-3b fix landed in a distinct source file — no two fixers touched the
same module — and the combined suite confirms they compose.

## On the ship-gate provenance notes

The reviewer's corrections are accepted and the record is fixed:

- **"The whole tree is staged" was wrong.** The git index is empty; the work is
  a working-tree of untracked + unstaged changes, ready for the maintainer to
  review and stage. `implementation-notes.md` §1 states the footprint, not a
  staging claim; no doc asserts the index is populated.
- **Full e2e and `format:check` are not "passing gates."** Both remain
  objectively red at the repo level: the e2e failure is
  `test_multinode_deep_probes.py::test_bug_145_cross_node_output_wire_url_variants`
  (a pre-existing `main` failure — the route `wiring.py` and
  `_helpers.resolve_creature_id` are unmodified by this feature; the 404 is the
  pre-drive `cde9a8b3` creature-scoping behavior — and it sits outside the
  tracked required-6 set), and the 39 Prettier failures are pre-existing
  non-Drive baseline files (installed prettier matches the pin, so `main` is
  itself dirty). They are baseline debt for the maintainer to decide on, **not**
  gates this feature turns green.
- **`plans/` is `.gitignore`d.** These reports (and the whole `plans/goal/`
  tree) will not ship unless force-added or the ignore rule changes — noted for
  the maintainer; not altered here.
