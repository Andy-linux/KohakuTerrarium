# Round-3c verification and stabilization plan

> **Reviewed:** the six defects from `round3b-status.md`, the new round-3c fixes and exact regressions, adjacent routing/recovery/storage paths, focused tests, documentation, and Git state.
>
> **Verdict:** round 3c genuinely fixes the six exact round-3b reproductions. However, the implementation remains **not ready to merge** because adjacent paths still violate the same underlying invariants. At this stage, another set of branch-local patches is likely to create more neighboring defects. The next repair should consolidate reusable fail-closed primitives as described below.

## Executive summary

### Exact round-3b reproductions verified fixed

- Migration no longer uses project-controlled unlink/stale-takeover; `FileLock` holds an OS lock for the full migration and releases on handle close/process death.
- Sequential deferred recovery retains the uncertain row and later emits `drive_recovery` with `RECOVERY_WARNING`.
- Cold-cache duplicate-home fan-out validates before warming.
- Memory repository restores all canonical containers after a mid-apply failure.
- Saved viewing no longer constructs `SessionStore`; parent and absent sidecar remain untouched.
- Directory-fsync degradation now returns a boolean and documents content durability versus directory-entry durability.

### Remaining release blockers

1. Duplicate-home fan-out with a **pre-existing cache** leaves that route trusted; delivery replay still accepts the first claimant without uniqueness validation.
2. Recovery admission is evaluated outside the transaction, allowing status/dependency/assignment/backpressure changes and duplicate concurrent recovery admission before commit.
3. Immutable saved-sidecar reads ignore live WAL state, producing stale data or uncaught SQLite errors instead of the documented 409.

### Additional correctness/process issues

4. The directory-durability result is discarded by `save_settings()`, so callers are not informed of weakened durability.
5. The OS lock is safe against the project's former unlink races, but POSIX pathname replacement by another component can still split the lock; migration timeout can also exceed its configured bound, and failed migrations leave temp files.
6. Documentation still has stale four-pass/final-state boilerplate, the index is empty, and all reports under `plans/` remain ignored.

**Current release status: not ready to merge.**

---

# Findings and clean repair direction

## 1. Routing authority is still fragmented

### Remaining defect A: duplicate fan-out preserves a pre-existing trusted route

`fanout_list_views()` now collects and validates before warming, which fixes the cold-cache reproduction. But if the Drive was already cached, a duplicate-home result raises without invalidating or quarantining that route:

- `terrarium/drive/multi_node.py:293-341`
- cache fast path: `terrarium/drive/multi_node.py:223-226`

Direct reproduction:

```text
fanout-error
cache A A
write WROTE-A
calls ['A']
```

The new regression starts with an empty cache, so it does not cover this state.

### Remaining defect B: delivery replay accepts first claimant

`_resolve_delivery_home()` probes workers sequentially and returns/caches the first worker that reports the delivery:

- `terrarium/drive/multi_node_ops.py:515-529`

It never checks whether a second worker claims the same delivery. Replay can therefore be routed to an arbitrary writer under duplication.

### Underlying invariant

A cache entry is an optimization, not authority. A mutation may use a cached home only while the runtime has current evidence that exactly one connected worker owns the object. Any contradictory observation must revoke that authority.

### Why local fixes keep creating neighbors

Drive resolution, list fan-out, and delivery replay each implement home discovery and cache warming independently. Each repaired one sequence while retaining different rules for uniqueness, failures, cache invalidation, and movement.

### Clean repair

Introduce one shared primitive, used for Drive IDs and delivery IDs:

```python
@dataclass(frozen=True)
class VerifiedHome:
    node_id: str
    membership_generation: int

async def resolve_unique_home(
    object_kind: str,
    object_id: str,
    connected_nodes: Mapping[str, Service],
    probe: Callable[[Service], Awaitable[bool]],
) -> VerifiedHome:
    ...
```

Required semantics:

1. Probe every connected node before returning.
2. Zero claims → typed not-found/unavailable.
3. One claim → verified result.
4. Multiple claims → integrity error and quarantine/invalidate any existing cache entry.
5. Probe failure → `HomeIndeterminate`; never silently accept a partial one-claim result for writes.
6. Cache entries include a topology/membership generation and a state: `VERIFIED` or `QUARANTINED`.
7. A quarantined key cannot use the cache fast path until a complete later probe proves uniqueness.

`fanout_list_views()` may still return read data according to product policy, but it must send all home observations through the same authority update function after full validation. Delivery replay must use the identical resolver.

### Minimum adversarial test matrix

Run for both Drive and delivery IDs:

- cache: empty / verified A / quarantined;
- claims: none / A / B / A+B;
- probe results: all succeed / one fails / membership changes mid-probe;
- operations: direct write / fan-out read then write / replay;
- post-error assertion: cache state and subsequent mutation behavior, not only exception type.

---

## 2. Recovery admission is not transaction-current

### Remaining defect

`_recover_uncertain()` calls `_recovery_admitted()` before opening `_run_mutation()`:

- preflight: `terrarium/drive/manager_reconcile.py:232-235`
- transaction build: `terrarium/drive/manager_reconcile.py:235-285`

The transaction rechecks only record and assignment existence. It does not re-evaluate:

- deliverable status;
- record revision/lifecycle epoch;
- assignment identity/state;
- dependency state;
- current queue/backpressure capacity;
- whether another recovery already exists for the same logical generation.

Audited reproductions found:

- Drive transitions to `BLOCKED` after preflight but before commit; transaction still supersedes the uncertain row and enqueues recovery. Dispatch later supersedes that recovery, allowing eventual warning-less resume.
- Concurrent reconciles can create two pending recovery rows for one uncertain attempt under an interleaving that bypasses the manager's ordinary sequential behavior.

Sequential deferred recovery and mid-commit rollback are fixed; transaction-current admission is not.

### Underlying invariant

The decision to supersede an uncertain attempt and reserve its recovery delivery must be made from one serialized, current repository snapshot. If recovery cannot be admitted at commit time, the uncertain intent must remain durable.

### Why local fixes keep creating neighbors

The code moved supersede and enqueue into one mutation but left eligibility in preflight. This made the write atomic without making the decision atomic.

### Clean repair

Add a repository-level operation such as:

```python
async def try_admit_recovery(
    drive_id: str,
    uncertain_delivery_ids: frozenset[str],
    expected_revision: int,
    expected_epoch: int,
    readiness_token: ReadinessToken,
) -> RecoveryAdmissionResult:
    ...
```

Inside one SQLite `BEGIN IMMEDIATE` / memory transaction:

1. Re-read record, assignment, and delivery rows.
2. Verify revision, epoch, deliverable status, assignment identity, and that the named rows remain uncertain.
3. Re-evaluate repository-owned predicates: existing live/recovery delivery and graph queue capacity.
4. Verify dependency/status version tokens captured by the external readiness calculation. Registration callbacks should **not** run while holding the database lock; instead return a versioned readiness token tied to record/dependency revisions.
5. Enforce a unique logical recovery key, e.g. `(drive_id, lifecycle_epoch, readiness_generation, reason='recovery')`.
6. Only then supersede uncertain rows and enqueue recovery/outbox atomically.
7. Return `ADMITTED`, `DEFERRED`, or `STALE`; on `DEFERRED` leave uncertain rows unchanged.

The memory backend must use the same operation and transactional semantics.

### Minimum adversarial test matrix

At a barrier between readiness evaluation and transaction commit, mutate each of:

- status active→blocked/paused;
- assignment changed/unassigned;
- record revision/epoch;
- dependency unresolved/resolved;
- queue below/at capacity;
- another reconcile inserts recovery;
- uncertain row acknowledged/superseded by another actor.

For each: assert either exactly one recovery with warning or no recovery with uncertain intent retained. Never allow supersede without durable recovery intent.

---

## 3. Offline saved-session reads lack a defined consistency contract

### Exact round-3b defect fixed

The viewer no longer opens the parent `SessionStore`; direct verification shows a 0-byte parent remains byte/mtime-identical. Missing sidecars remain absent, and existing sidecars are not directly mutated.

### Remaining defect

The sidecar reader uses SQLite `immutable=1`:

- `terrarium/drive/store.py:454-470`
- caller: `api/routes/persistence/saved_drives.py:64-87`

`immutable=1` deliberately ignores WAL state. Against a live or incompletely checkpointed database this can:

- return a stale checkpointed snapshot while newer committed rows remain in WAL;
- fail with `sqlite3.OperationalError`, such as missing tables when schema/data are WAL-only;
- bypass the route's documented “live/locked session → 409” behavior.

The route catches only `SessionError`, so raw SQLite errors become HTTP 500.

### Underlying invariant

An offline viewer must either return a complete, committed snapshot or explicitly refuse the read. It must never silently return a stale subset while presenting it as authoritative.

### Why local fixes keep creating neighbors

“Read-only” was treated as synonymous with “immutable and no companions.” SQLite read consistency and filesystem non-mutation are separate concerns. Avoiding WAL/SHM interaction also excluded committed state.

### Clean repair

Create a dedicated persistence-layer API:

```python
async def open_saved_drive_snapshot(session_path: Path) -> SavedDriveSnapshot:
    ...
```

Recommended policy:

1. Check in-process engine/session ownership where available.
2. Perform a nonblocking probe of the session writer lock. If held, return typed `OfflineSessionBusy` and HTTP 409. Do not delete or mutate the lock file.
3. If no sidecar exists, return an empty snapshot.
4. Open the sidecar with SQLite `mode=ro`, **not** `immutable=1`, and begin one read transaction so committed WAL contents are included consistently.
5. Do not run migration, schema creation, WAL mode changes, or checkpointing.
6. Translate errors:
   - busy/live → 409;
   - missing → 404/empty according to endpoint contract;
   - malformed/future schema → 422 or typed incompatibility;
   - corruption/I/O → stable 500/422, never raw exception leakage.
7. Decide explicitly whether read-only WAL access that creates/needs SHM is acceptable. If zero filesystem side effects are mandatory, refuse sessions with WAL rather than returning stale data.

The route should depend on this snapshot API, not instantiate repository/runtime objects directly.

### Minimum adversarial test matrix

- absent sidecar;
- main-file-only sidecar;
- committed rows present only in WAL;
- live same-process writer;
- external process holding writer lock;
- busy SQLite lock;
- corrupt DB;
- future/malformed schema;
- WAL/SHM permissions denied;
- verify parent, sidecar, WAL, and SHM bytes/mtime according to the selected contract.

---

## 4. Durability degradation is computed but not propagated

### Exact round-3b defect partly fixed

`_atomic_write()` now distinguishes:

- strict file-content durability;
- best-effort directory-entry durability;

and returns `False` when the directory barrier is unavailable.

### Remaining defect

`save_settings()` discards that boolean:

- `_atomic_write()` call: `studio/identity/drive_settings.py:332`

The API/CLI still return a normal successful settings object with no warning. On Windows, `_fsync_dir_fd(None)` returns `False` without logging. Therefore the new durability signal does not reach any consumer.

### Underlying invariant

If durability is part of the operation's contract, degraded durability must be visible at the public boundary. An internal boolean that all callers ignore is not a contract.

### Clean repair

Return a typed result:

```python
class SaveDurability(str, Enum):
    FULL = "full"
    FILE_ONLY = "file_only"

@dataclass(frozen=True)
class SaveSettingsResult:
    settings: DriveSettings
    durability: SaveDurability
```

Propagate through Studio, HTTP, CLI, and frontend. CLI/UI should warn on `FILE_ONLY`. If compatibility requires `save_settings()` to continue returning `DriveSettings`, emit a structured warning and expose a parallel detailed method, but do not silently discard the result.

### Test matrix

- POSIX directory fsync success → `FULL`;
- `EINVAL` → `FILE_ONLY` plus caller-visible warning;
- Windows → documented `FILE_ONLY` or platform-specific guarantee;
- `EIO` → raised uncertain-commit/storage error;
- replace/content fsync failure → old file preserved and no success result.

---

## 5. Migration lock hardening and cleanup

The OS-backed `FileLock` eliminates the project's own unlink/stale-token races, and focused tests prove kernel exclusion and release on process death. That is a real improvement.

Residual hardening items:

1. On POSIX, if any component renames/unlinks the persistent lock file while held, another opener can create and lock a different inode. The migration code itself no longer does this, but the lock file must be declared protected from cleanup/deletion. Consider placing locks in a controlled lock directory and ensuring all cleanup code excludes them.
2. `_migration_lock()` checks `_sidecar_is_complete()` before its deadline. SQLite open/busy behavior can make a nominal short timeout take seconds longer. Check the monotonic deadline before potentially blocking probes and use a bounded SQLite connection timeout.
3. `_rebuild_sidecar_from_legacy()` does not remove its unique `.migrating.<uuid>` file on failure or process kill. Clean it in `finally` after ordinary exceptions and add age-based safe cleanup for abandoned temps.

These are medium hardening issues rather than the former direct ownership race, but should be addressed before calling migration behavior fully settled.

---

# Verification performed

Focused auditors covered kernel locking/migration, recovery/repository behavior, multi-node routing, saved storage, settings durability, documentation, Git state, and test provenance.

Reported focused results included:

- 940 Drive/multi-node tests;
- 844 Drive unit tests;
- 928 store/session tests;
- 177 manager/repository tests;
- 46 saved-viewer/settings tests;
- targeted round-3c tests and the known baseline e2e/Prettier reproductions.

The orchestrator independently ran:

```text
249 passed, 1 warning
```

across store, manager, routing, repository, saved viewer, settings I/O, and Terrarium integration slices. Direct checks confirmed:

- parent session immutability is fixed;
- memory mid-commit rollback is fixed;
- pre-cached duplicate fan-out still permits a write;
- exact kernel lock tests pass;
- collection is currently 12,903 unit+integration tests, consistent with 12,891 passed + 12 skipped.

---

# Documentation and Git state

- `fix-report.md` header still says all four passes are final and omits round 3c from the history/companions, despite §4d existing.
- `implementation-notes.md` references five passes, but other boilerplate still says “all three repair passes.”
- `round3b-status-response.md` substantially duplicates the full fix report rather than serving as a focused six-item response.
- Git index remains empty.
- `git status --porcelain` reports 239 collapsed entries; `-uall` reports 324 paths, including 171 untracked files.
- `plans/` is ignored, so fix reports, responses, and implementation notes will not ship unless force-added or the ignore policy changes.
- The known full-e2e bug #145 and 39 non-Drive Prettier failures remain baseline repository debt, not green repository-wide gates.

No implementation source or tests were modified during this verification. Only this report was added.
