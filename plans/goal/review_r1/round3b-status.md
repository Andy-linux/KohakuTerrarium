# Round-3b repair verification — current status

> **Reviewed:** the eight round-3 defects in `round3-status.md`, the claimed exact fail-first regressions, adjacent production paths and race windows, focused tests, direct deterministic reproductions, documentation, and Git state.
>
> **Verdict:** round 3b fixes the exact reproductions for several items, but the feature remains **not ready to merge**. Three release-blocking integrity defects remain, plus three medium correctness/contract defects.

## Summary

### Verified fixed

- The exact R1-16 write → list fan-out → write bypass now stays fenced when one worker reports the moved Drive.
- Provider-backed split cardinality remains fixed.
- Goal continuation inside cooldown no longer creates a stale-generation resume; the three-way readiness outcome works for this path.
- Graph-scoped observers now stamp Drive `EngineEvent.graph_id`; graph-filtered subscription isolation is tested.
- Malformed/future schema markers are rejected before quarantine or migration mutation.
- Existing Drive sidecars open through immutable SQLite with no migration/WAL/companion writes.
- Non-`EINVAL` directory-fsync errors propagate.
- JSON compatibility, TUI live registry/active context, frontend stale-probe guard, proposal/progress event declaration, and other prior verified repairs remain intact.

### Release blockers still open

1. R1-14 pathname lock remains vulnerable to fresh-lock deletion through the final stat→unlink window and a separate age→owner race.
2. Temporarily deferred uncertain recovery durably discards recovery intent and later downgrades to ordinary resume.
3. Duplicate-home fan-out raises an integrity error after caching the first home, authorizing a later write without re-probing the duplicate.

### Additional defects

4. Memory repository commit failure is not atomic despite the shared repository transaction contract.
5. Saved-session viewer still mutates the `.kohakutr` session database through `SessionStore(path)`.
6. `EINVAL` directory-fsync failure is explicitly accepted as success despite the stated enforced crash-durability contract.

**Current release status: not ready to merge.**

---

# Release blockers

## 1. R1-14 — path-based migration lock is still not ownership-safe

The round-3b inode guard fixes replacement before its final `stat()`, but the actual deletion remains pathname-based:

- `terrarium/drive/store_migration.py:283-311`
- `terrarium/drive/store_migration.py:378-394`

### Final stat→unlink race

`_unlink_if_same()`:

1. stats the path;
2. confirms `(st_dev, st_ino)` matches;
3. calls `_try_unlink(lock_path)`.

A new holder can replace the file after step 2 but before step 3. The unlink then deletes the new holder's pathname. A deterministic replacement at `_try_unlink()` produced:

```text
replacement_exists False
```

Both `_release_lock()` and `_break_stale_lock()` remain vulnerable. The new tests at `test_drive_store.py:723-766` replace the lock during `_read_lock_owner()`, before the final `stat()`, and therefore do not exercise this residual window.

### Age→owner race deletes a fresh unstamped lock

`_stale_lock_token()` obtains age and owner from separate pathname resolutions:

- `terrarium/drive/store_migration.py:265-280`

If the old lock is replaced after the age read by a newly created, not-yet-stamped lock, the function combines the old age with `owner=None`, returns the empty stale token, and `_break_stale_lock()` pins and deletes the fresh file.

Direct deterministic reproduction:

```text
stale_token ''
new_exists True
size 0
after_break_exists False
```

This bypasses the inode guard because the new inode itself is the file that gets pinned.

The disclosed “nanogap” is not acceptable for a correctness lock protecting schema migration. It can permit concurrent migrators and an opened-but-unlinked SQLite file while another process replaces the canonical sidecar. Replace the pathname protocol with an OS-backed lock held for the complete migration lifetime—`flock`/`fcntl`, Windows file locking, or an equivalent cross-platform primitive. If stale recovery is required, it must be implemented by that primitive's ownership semantics rather than unlink races.

## 2. R1-05 — deferred uncertain recovery loses recovery semantics

`_recover_uncertain()` evaluates readiness/dependencies/backpressure and then always supersedes every uncertain attempt, even when no recovery row is admitted:

- `terrarium/drive/manager_reconcile.py:213-280`
- `terrarium/drive/manager_readiness.py:320-357`

Once the uncertain row is superseded, there is no durable recovery intent. When the temporary condition clears, a later reconcile sees no uncertain delivery and enqueues ordinary `resume`, losing:

- the `drive_recovery` event type;
- `RECOVERY_WARNING`;
- the explicit uncertain-side-effect semantics required by §6.1.

Direct backpressure reproduction:

```text
after_deferred [('activated', 'superseded')]
after_later_reconcile [('activated', 'superseded'), ('resume', 'pending')]
```

A readiness/dependency deferral has the same shape. The existing test at `test_drive_manager.py:519-541` explicitly expects an unready uncertain row to be superseded with no recovery delivery, masking the defect.

The atomic mutation repair is correct only when recovery is admitted immediately. If admission is deferred, preserve the uncertain row or persist a durable recovery-pending marker that later admission consumes. Add real Goal regressions for backpressure, dependency, and readiness deferral, clear the condition, then assert the eventual delivered event remains `drive_recovery` with `RECOVERY_WARNING` and never becomes plain `resume`.

## 3. R1-16 — duplicate-home fan-out leaves an authorized cached route

`fanout_list_views()` validates duplicates incrementally while warming each observed home immediately:

- `terrarium/drive/multi_node.py:293-330`

When A reports a Drive first, A is cached. When B reports the same Drive, the function raises `DriveRouteIntegrityError` but does not roll back the cache. `resolve_drive_home()` then trusts the cached connected A without probing B, so the next write executes despite the known double-writer condition.

Direct reproduction:

```text
fanout integrity error
cache A A
write WROTE-A
calls ['A']
```

The duplicate regression at `test_drive_multi_node.py:332-337` asserts only the exception, not cache state or the next write.

Collect and validate the complete fan-out result before warming any cache. On duplicate integrity failure, no involved Drive may gain an active/sticky trusted route. Add a fan-out duplicate → cache inspection → write regression proving the write remains blocked or re-probes and raises integrity error.

---

# Additional correctness and contract defects

## 4. Memory repository transactions are not atomic on commit failure

The memory backend claims the same atomic transaction semantics as SQLite:

- `terrarium/drive/memory.py:1-7`

But `_MemoryDriveTransaction.commit()` applies pending mutations directly and sequentially to canonical state:

- `terrarium/drive/memory.py:42-48`
- `terrarium/drive/memory.py:139-169`

If a later row application raises, earlier writes remain committed. Rollback only clears the pending list.

Direct reproduction staged a Drive update followed by a delivery object that raises while its ID is read:

```text
RuntimeError late commit failure
before_title watch
after_title PARTIALLY-COMMITTED
partial True
```

The new uncertain-recovery crash test monkeypatches `_apply()` to raise before calling the real `_apply()`, so no canonical mutation begins. It does not prove rollback after a mid-commit failure.

Commit against a copied state and swap only after complete success, or snapshot/restore every canonical collection on failure. Add the same mid-commit failure contract test to both memory and SQLite backends.

## 5. Saved-session viewer still mutates the session database

The sidecar repair is only partial. `_read_saved_drives()` still opens the parent session using the writable constructor:

- `api/routes/persistence/saved_drives.py:67-91`

`SessionStore.__init__()` opens/initializes all KVault/TextVault tables:

- `session/store.py:102-184`

Direct reproduction using the round-3 empty-session shape:

```text
rows []
before 0
after 106496
mutated True
```

No Drive sidecar was created, but the `.kohakutr` file itself was expanded and initialized by a nominally read-only viewer. Existing tests assert sidecar absence/immutability, not parent-session byte/mtime stability.

Avoid opening the session database entirely when only its path is required for sidecar resolution, or provide a truly immutable session reader. `SessionStore.open_readonly()` is not sufficient today because it calls the writable constructor before setting `_readonly`; that method prevents close-time metadata updates but not open-time initialization.

## 6. `EINVAL` directory-fsync failure is accepted as a durable success

`_fsync_dir_fd()` propagates most errors but explicitly suppresses `errno.EINVAL`:

- `studio/identity/drive_settings_io.py:78-91`

The regression at `test_drive_settings_io.py:204-214` codifies successful return when the filesystem rejects directory fsync.

If the contract is “the rename durability barrier is established or the operation does not report success,” an unsupported barrier cannot be treated as a successful durable commit. Return an explicit weakened-durability/uncertain-commit result or raise. If best-effort durability is the intended contract, revise the documentation and repair claims accordingly rather than saying all real failures propagate and crash durability is enforced.

---

# Exact round-3b fixes independently verified

## Fan-out moved-home sequence

The demanded single-home sequence now behaves correctly:

```text
first DriveHomeMovedError A B
after_first None A
after_list None A
second DriveHomeMovedError A B
calls ['A']
```

This closes the exact round-3 reproduction but not the duplicate-home cache mutation described above.

## Goal cooldown tri-state

`ReadinessOutcome.NOT_APPLICABLE / DEFERRED / REARMED` correctly prevents a stale generation-0 resume while a production Goal remains inside cooldown. After cooldown, scan produces and dispatches generation 1. The new test does not advance the clock before initial reconcile and is non-vacuous.

## Event graph identity

Per-graph observer binding stamps Drive events with the manager's graph. Unit and integration tests cover created/ready/proposal/progress identity and graph-filtered two-graph isolation.

## Malformed markers

`_reject_invalid_sidecar_marker()` runs before migration locking/quarantine and leaves malformed/future sidecars unchanged while raising `DriveSchemaVersionError`.

## Immutable Drive sidecar

An existing sidecar is opened with SQLite `immutable=1`, with no migration, WAL, SHM, or companion registration. This part is fixed; the remaining mutation is in the parent `SessionStore` open.

---

# Verification performed

Focused auditors covered:

- multi-node cache invariants and migration-lock interleavings;
- Goal continuation, deferred recovery, and repository atomicity;
- event graph identity and schema validation;
- saved-viewer storage mutation and settings durability;
- docs, Git state, and test/gate counts.

Reported focused runs included 175 manager/repository tests, 143 combined high-risk tests, 76 saved-viewer/event tests, 52 routing/store tests, and additional targeted integration/settings runs.

The orchestrator independently ran:

```text
248 passed, 1 warning
```

across manager, repository, store, multi-node, saved-viewer, settings-I/O, and Terrarium integration slices. It directly reproduced:

1. final-stat→unlink replacement deleting the new migration lock;
2. age→owner replacement deleting a fresh unstamped migration lock;
3. deferred uncertain recovery later becoming ordinary resume;
4. duplicate-home fan-out caching A and allowing a later write;
5. memory transaction partial commit after a late failure;
6. saved viewer expanding the parent session file.

Current collection reports 12,902 unit+integration tests, consistent with the stated 12,890 passed + 12 skipped. Broad green results do not exercise these missing interleavings and post-error invariants.

---

# Documentation and Git state

- `round3-status-response.md` accurately discloses the final stat→unlink nanogap, but that disclosure does not make the migration lock safe enough for release.
- Its statement that all eight are fixed must be qualified for deferred recovery and the parent-session mutation.
- `fix-report.md §4c` similarly overstates lock ownership, recovery semantics, saved-viewer read-only behavior, and final R1-16 safety.
- `implementation-notes.md:41` says “all three repair passes” despite documenting four passes.
- `implementation-notes.md:46` calls 239 porcelain entries “paths”; untracked directories are collapsed. The current index remains empty and `plans/` remains ignored.
- Full e2e and Prettier baseline failures remain accepted external debt, not green repository-wide gates.

No implementation source or tests were modified during this verification. Only this report was added.
