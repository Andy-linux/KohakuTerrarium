# Round-3 repair verification — current status

> **Reviewed:** all seven release blockers and four incomplete items from `round2-status.md`, the round-3 implementation and claimed fail-first regressions, focused backend/frontend/e2e results, direct behavioral reproductions, ship-gate provenance, and report/inventory claims.
>
> **Verdict:** round 3 fixes several exact round-2 reproductions, but the statement “all reproduced blockers fixed” is still **not sufficient for release**. Adjacent production paths bypass R1-16, migration-lock ownership remains racy, Goal reconcile still emits stale-generation work under temporary deferral, recovery is not crash-atomic, and Drive events lack graph identity.

## Summary

### Round-2 items verified fixed

- Provider-backed split now prunes moved records from the retained repository and preserves exactly-one-child ownership across both memory and SQLite provider repositories.
- The direct repeated-call R1-16 cache-poisoning reproduction is fixed when no intervening read occurs.
- Production Goal happy-path restart continuation now has a real-registration, dispatching generation+1 regression after cooldown expiry.
- Manual Goal uncertain recovery works across one uninterrupted reconcile call.
- `DRIVE_PROPOSAL_PENDING` and `DRIVE_PROGRESS` are declared and reach a real `Terrarium.subscribe()` subscriber.
- JSON compatibility comparison now distinguishes booleans from numbers recursively.
- TUI engine commands use the active creature's live command registry and context; plugin `/goal` appears/disappears with plugin state.
- Saved-viewer Drive-tab probing rejects stale out-of-order frontend responses.
- Settings atomic-write tests now cover temp-file fsync and replace ordering/failures.
- `out.log` is absent.

### Still defective or incomplete

1. R1-16 can still be bypassed by an intervening fan-out read.
2. Migration lock release/takeover has a token-check/unlink TOCTOU race.
3. Malformed schema markers are quarantined before read-only rejection.
4. Goal reconcile falls back to stale-generation resume during cooldown/dependency/backpressure deferral.
5. Uncertain recovery supersede + recovery enqueue is not crash-atomic.
6. Drive events lose `graph_id`, breaking graph filtering and frontend session isolation.
7. Saved-session read-only viewing can migrate/create/mutate sidecars.
8. POSIX directory-fsync failure is silently treated as successful durability.

**Current release status: not ready to merge.**

---

# Release blockers

## 1. R1-16 — fan-out reads can authorize a previously refused home movement

The direct repeated-write fix correctly refuses A→B before updating the cache:

- `terrarium/drive/multi_node.py:243-255`

However, `fanout_list_views()` still calls `put_drive_home()` unconditionally for every listed Drive:

- `terrarium/drive/multi_node.py:293-320`

This overwrites both the active and sticky home after a refused movement. Direct reproduction on the settled tree:

```text
first DriveHomeMovedError A B
after_first None A
after_list B B
second WROTE-B
calls ['A', 'B']
```

Sequence:

1. trusted/sticky home is A; only B now reports the Drive;
2. first write refuses the unfenced movement and leaves `(active=None, last=A)`;
3. unscoped `list_drives()` fan-out rewrites the cache to `(active=B, last=B)`;
4. the next write executes on B without fencing.

The round-3 regression at `test_drive_multi_node.py:236-265` proves only repeated writes with no intervening read. Any cache warmer must preserve the same home-movement invariant. Add a write → fan-out read → write regression and ensure reads cannot promote a conflicting observed home into trusted routing state.

## 2. R1-14 — lock token verification and unlink are not atomic

`_break_stale_lock()` and `_release_lock()` read the token and then separately unlink the pathname:

- `terrarium/drive/store_migration.py:282-298`

Another process can replace the lock between those two filesystem operations. The waiter or superseded holder then deletes the new holder's lock. Deterministic direct probes that replace the lock inside the read/unlink window produced:

```text
release_new_lock_exists False
break_new_lock_exists False
```

The regression at `test_drive_store.py:672-684` tests only a sequential token mismatch, not replacement between verification and deletion.

Use a locking mechanism with atomic ownership semantics rather than a pathname read-then-unlink protocol. The repair must prove both takeover and release cannot remove a replacement lock under an adversarial interleaving.

## 3. R1-05 — temporary re-arm deferral incorrectly falls back to stale-generation resume

Reconcile treats `_reevaluate_readiness() == False` as “this registration does not re-arm”:

- `terrarium/drive/manager_reconcile.py:194-205`

But `_reevaluate_readiness()` also returns `False` when the registration does re-arm and continuation is merely deferred by cooldown, dependency conditions, live work, or backpressure:

- `terrarium/drive/manager_readiness.py:351-425`

During production Goal cooldown, reconcile therefore enqueues an ordinary same-generation `resume`. Direct reproduction:

```text
after_reconcile [('activated', 0, 'acknowledged'), ('resume', 0, 'pending')]
after_dispatch [('activated', 0, 'acknowledged'), ('resume', 0, 'superseded')]
sink_calls 0
```

The new production Goal test advances the clock 60 seconds before reconcile, avoiding this path.

Re-arm evaluation needs a tri-state result such as `NOT_APPLICABLE`, `DEFERRED`, and `ENQUEUED`. Reconcile may fall back to ordinary resume only for `NOT_APPLICABLE`, never for a re-arm-capable Drive that is temporarily deferred. Add real Goal tests for cooldown, unmet dependency, and backpressure.

## 4. R1-05 — uncertain recovery is not crash-durable

Reconcile performs two separate repository mutations:

1. mark the uncertain admitted delivery `superseded`;
2. later enqueue a `recovery` delivery.

Relevant flow:

- `terrarium/drive/manager_reconcile.py:178-205`

If the process crashes between those operations, the next restart no longer sees an uncertain delivery. It admits ordinary `resume` work instead of `drive_recovery`, losing the recovery warning and uncertain-side-effect semantics.

The current real manual Goal regression exercises one uninterrupted reconcile call. It does not restart after supersede and before recovery enqueue.

Supersede and recovery admission must be represented transactionally or by durable recovery intent/state. Add a failpoint restart test at the mutation boundary and assert the eventual delivered event remains `drive_recovery` with `RECOVERY_WARNING`.

## 5. Drive events lack graph identity

The new event kinds are declared and emitted, but `DriveRuntime._emit_engine_event()` creates:

```python
EngineEvent(kind=kind, payload=payload)
```

without `graph_id`:

- `terrarium/drive/runtime.py:505-511`

The per-graph manager construction currently passes one shared observer without binding its graph:

- `terrarium/drive/partition.py:319-329`

Direct observation:

```text
[('drive_created', None, '<drive-id>'), ('drive_ready', None, '<drive-id>')]
```

Consequences:

- `EventFilter(graph_ids=...)` cannot match Drive events;
- runtime graph WebSocket frames carry `graph_id: null`;
- frontend Drive stores accept null-graph events because they reject only an explicit mismatched graph ID;
- pending proposal IDs and refetch triggers can leak across open session/graph panels.

The integration regression at `test_terrarium.py:1504-1542` asserts event kind and proposal ID but not graph identity or graph filtering.

Bind each manager observer to its canonical graph and emit `EngineEvent(graph_id=...)`. Add two-graph subscriber and WebSocket tests proving each graph sees only its own proposal/progress events.

---

# Additional correctness defects

## 6. Malformed schema markers bypass read-only rejection during attach

`SqliteDriveRepository._validate_existing_schema()` correctly rejects malformed/future schema markers before WAL or DDL. But attach first calls migration:

- `terrarium/drive/store.py:500-518`

`_sidecar_is_complete()` maps malformed/zero markers to `False`, and `_migrate_same_file_drives()` quarantines every existing “incomplete” sidecar before repository validation:

- `terrarium/drive/store_migration.py:123-151`
- `terrarium/drive/store_migration.py:365-388`

Direct reproduction with `schema_version='broken'`:

```text
active_exists False
quarantine_exists True
active_unchanged False
```

The invalid database was renamed before the promised read-only `DriveSchemaVersionError`. Future positive integer versions happen to pass `_sidecar_is_complete()` and reach validation, but malformed and zero versions do not.

Distinguish an interrupted destination—missing table/row or zero-byte—from an explicitly present but invalid schema marker. Invalid markers must reach read-only validation untouched.

## 7. Saved-session “read-only” viewer mutates Drive storage

`_read_saved_drives()` opens a normal `SessionStore` and calls `open_session_drive_repository()`:

- `api/routes/persistence/saved_drives.py:63-75`

That helper performs migration and constructs a writable repository:

- `terrarium/drive/store.py:500-518`

Opening/listing initializes WAL/schema and can create a missing sidecar. Direct reproduction against an otherwise empty SQLite session file:

```text
before False
after_read True 4096
```

Merely probing the saved-session Drives tab can therefore mutate storage, fail on read-only media, or race another process. Use `SessionStore.open_readonly()` and a genuinely read-only sidecar reader that performs no migration, schema initialization, WAL switch, or companion registration. If no sidecar exists, return no Drives without creating one.

## 8. POSIX directory-fsync failure is suppressed

`_fsync_dir()` catches and ignores both directory-open and `os.fsync()` errors:

- `studio/identity/drive_settings_io.py:64-81`

Thus `_atomic_write()` can return success after `os.replace()` even though rename durability was not established. Current tests cover temp-file fsync and replace failures but not directory-fsync failure.

If directory fsync is part of the stated durability contract, surface an uncertain-commit/storage error rather than silently reporting success. Add a selective second-fsync failure regression. If best-effort directory durability is the intended contract, document that weaker guarantee and stop claiming it as an enforced successful gate.

---

# Items verified fixed in detail

## Provider split ownership

`_install_child()` now uses `replace_rows()`, which imports and prunes in one transaction. Focused memory and SQLite provider reproductions showed each moved Drive and Drive-scoped side row in exactly one child; idempotency is intentionally replicated. This closes the round-2 provider split reproduction.

## R1-18 JSON compatibility

`json_type_equal()` recursively handles dicts/lists and rejects bool-vs-number equality. Scalar and nested probes pass. Additional list/container-shape tests would improve coverage but no implementation defect was found in this slice.

## R1-32 TUI registry and targeting

The runner now resolves the active creature per invocation, reads its live aggregated registry, builds a fresh trusted context, and targets notices to that creature. Focused tests cover plugin `/goal` enable/disable, active-tab targeting, and safe unprivileged defaults.

## Saved-viewer frontend race

The request-generation guard prevents an older session probe from committing after navigation to a newer session. The frontend stale-response defect from round 2 is fixed; this is separate from the backend read-only mutation defect above.

---

# Ship-gate and report findings

## The disclosed e2e failure is independently substantiated as pre-existing

`test_bug_145_cross_node_output_wire_url_variants` reproduces a 404 on the cluster-primary graph URL. History inspection confirms:

- the regression test predates the Drive feature;
- commit `cde9a8b3` changed session-scoped creature resolution and touched the wiring route/helper;
- those route/helper/test files are not modified by this feature;
- the Drive change in `multi_node_routing.py` concerns graph-home duplicate detection and is off this request path.

It is reasonable to track this separately from Drive. Nevertheless, the full e2e gate is objectively red; readiness must explicitly accept that baseline failure rather than call all gates green.

## Prettier failures are untouched baseline debt, but the gate is still red

The 39 failing files are tracked, untouched, non-Drive frontend files. Their provenance spans more commits than the two families named in `implementation-notes.md`, including identity/login, admin, account, custom-Codex, and chat-stability work. This can be accepted as baseline debt, but `format:check` did not pass.

## Working tree is not staged in Git

The user report says the whole tree is staged. Current Git state shows:

```text
cached_diff_lines 0
```

No changes are in the index. There are currently 239 porcelain entries: 153 tracked modifications and 171 individual untracked files, or 324 actual changed/untracked files. `git status --porcelain` collapses untracked directories, so calling its entry count “paths” understates the actual file footprint.

The review reports and implementation notes are under ignored `plans/`; they will not ship unless explicitly force-added or the ignore policy is changed.

## Documentation references

- `fix-report.md:157` refers to `implementation-notes.md` as though it were in the same directory; the correct relative path is `../implementation-notes.md`.
- Reports cite “§4b” while the actual heading is `§4a-b`.
- `implementation-notes.md` should describe the e2e and Prettier results as accepted baseline failures, not passing gates.
- Round-3 completion claims must be revised for the defects above.

---

# Verification performed

Focused auditors independently covered routing/provider topology, Goal reconcile/recovery, store migration/schema behavior, registration/settings durability, event/subscriber/frontend flow, TUI/plugin dispatch, saved viewer behavior, ship-gate provenance, and report accuracy.

Reported focused runs included:

- 57 tests for multi-node routing and provider topology;
- 27 store tests plus 12 ownership/schema selectors;
- 8 Goal continuation tests and the two new exact regressions;
- 14 event/subscriber/WS tests;
- 124 TUI/plugin/context tests;
- 51 saved Drive route/store/resume tests;
- 96 registration/settings tests plus settings e2e;
- 70 frontend tests across seven relevant files;
- independent reproduction of the disclosed pre-existing e2e failure.

The orchestrator independently ran:

```text
259 passed
```

across multi-node, topology, manager, store, registration, TUI, settings, and Terrarium integration slices. It also directly reproduced:

1. R1-16 write → fan-out read → successful unfenced write;
2. lock replacement between token read and unlink deleting the new lock;
3. Goal cooldown reconcile creating and superseding generation-0 resume;
4. Drive events emitted with `graph_id=None`;
5. malformed schema sidecar quarantine before validation;
6. saved-viewer read creating a missing sidecar.

Broad green suites do not cover these interleavings and cross-layer invariants, or assert them too weakly.

No implementation source or tests were modified during this verification. Only this report was added.
