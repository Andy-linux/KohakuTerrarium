# Round-2 repair verification — current status

> **Reviewed:** the round-2 claims in `fix-report.md` and `implementation-notes.md`, every item left open by `current-status.md`, the new required-prompt edge, the post-round-2 Goal restart catch, current implementation and tests, focused backend/frontend/e2e runs, and direct behavioral reproductions.
>
> **Verdict:** round 2 closes many residuals, but the statement “all residuals closed” is **not accurate**. The current tree still has release-blocking correctness/integrity defects.

## Summary

### Previously open items

| Status | Items |
|---|---|
| Verified fixed | R1-02, R1-06, R1-08, R1-09, R1-12, R1-13, R1-15, R1-17, R1-23, R1-28 core locking behavior, R1-29, R1-30, R1-41, required-prompt fail-closed edge |
| Still incomplete or defective | R1-05, R1-10/R1-11 provider-backed split behavior, R1-14 migration locking, R1-16, R1-18, R1-32 |
| Coverage still incomplete | R1-28 fsync ordering/failure coverage |

R1-10 and R1-11 have substantially more coverage than after round 1, and R1-12/R1-15 coverage debts are paid. However, the new provider split test does not assert absence from the retained parent repository, so a single-owner/cardinality defect remains undetected.

### Newly discovered defects

- Pending proposal events are silently dropped before reaching frontend/TUI consumers.
- Saved-session Drive-tab probing has a stale async-response race.

**Current release status: not ready to merge.**

---

# Release blockers

## 1. R1-16 — a rejected home move becomes allowed on the next call

`route_drive_write()` correctly refuses the first stale-cache re-resolution from connected worker A to worker B. But `resolve_drive_home()` writes B into both active and sticky caches before `route_drive_write()` raises:

- `terrarium/drive/multi_node.py:243-252`
- `terrarium/drive/multi_node.py:278-286`

The next write sees B as the ordinary cached home and executes there without fencing. Direct reproduction on the settled tree produced:

```text
attempt 1 DriveHomeMovedError A B
attempt 2 ok
calls ['A', 'B'] active B last B
```

The regression at `tests/unit/terrarium/drive/test_drive_multi_node.py:214-234` checks only the first invocation and never checks cache state or a subsequent write.

The move must not mutate trusted/sticky home state until fenced movement is accepted. Add a repeated-call regression proving every later write remains refused.

## 2. R1-10/R1-11 — provider-backed split duplicates a Drive across children

During split, `_install_child()` resolves the retained child to its existing provider repository. When `same_repo` is true, it imports that child's subset but never removes rows placed in other children:

- `terrarium/drive/topology.py:457-480`
- `terrarium/drive/repository_ops.py:372-427` (`import_rows()` is upsert-only)

Direct reproduction using the same provider factory as the new test produced:

```text
parent_has True
child_has True
same_parent_provider True
```

The moved Drive therefore exists in both `gP` and `gC`, violating canonical single ownership and cardinality. The added provider split regression at `tests/unit/terrarium/drive/test_drive_topology.py:544-575` asserts presence in `gC` but not absence from `gP`.

Split must transactionally replace/prune the retained repository to its child subset, not merely upsert that subset. The regression must assert every Drive appears in exactly one child after split, including proposals, idempotency, deliveries, history, and side rows.

## 3. R1-05 — restart continuation fix does not match production Goal readiness

The post-round-2 fix calls `_maybe_enqueue()` before `_reevaluate_readiness()`:

- `terrarium/drive/manager_reconcile.py:188-197`

For production `GoalDriveRegistration` in `continue_when_ready` mode, readiness returns both `ready=True` and `re_arm=True`:

- `terrarium/drive/goal.py:215-240`

Consequently, reconcile first enqueues a `resume` delivery using the already-settled generation. The re-arm path is skipped because `_maybe_enqueue()` returned a delivery. Dispatch later supersedes that duplicate; continuation resumes only if a later periodic scan happens to re-arm it.

The added test uses `_InitialRearmReg`, whose readiness deliberately returns `ready=False`, unlike the production Goal implementation:

- `tests/unit/terrarium/drive/test_drive_manager.py:127-153`
- `tests/unit/terrarium/drive/test_drive_manager.py:692-718`

It also asserts only that a pending `resume` row exists; it does not dispatch the row and prove that the next generation is admitted rather than superseded.

Reconcile must detect a settled current generation and run re-arm evaluation before ordinary resume admission. Pin the production contract with `GoalDriveRegistration`, run dispatch, and assert an acknowledged generation+1 delivery with no superseded resume duplicate.

## 4. R1-05 — uncertain manual Goal recovery can be permanently suppressed

Reconcile marks an admitted/unacknowledged delivery superseded before readiness evaluation. Manual Goal readiness grants `initial=True` only. Initial admission then fails because a prior delivery exists in the lifecycle epoch:

- `terrarium/drive/manager_reconcile.py:178-197`
- `terrarium/drive/manager_readiness.py:249-266`
- `terrarium/drive/goal.py:227-234`

The result is an active manual Goal with no recovery delivery. The current recovery tests use an always-unready synthetic registration, not the actual manual/initial contract.

The recovery policy must explicitly distinguish an uncertain attempt from an acknowledged initial generation. Add a real manual Goal regression proving the intended recovery behavior after an admitted-but-unacknowledged restart.

## 5. Pending proposal notifications are dropped by the engine event bridge

`DriveManager` emits `drive_proposal_pending`:

- `terrarium/drive/manager_ops.py:241-250`

`EventKind` does not declare that value:

- `terrarium/events.py:40-56`

`DriveRuntime._on_observation()` catches the resulting `ValueError` and silently returns:

- `terrarium/drive/runtime.py:456-469`

Direct check:

```text
EventKind('drive_proposal_pending')
# ValueError: 'drive_proposal_pending' is not a valid EventKind
```

The frontend explicitly depends on this event to learn another actor's `proposal_id`:

- `kohakuterrarium-frontend/src/stores/drives.js:252-258`

Thus cross-actor approval cannot be discovered through the product UI. `drive_progress` is handled by the same frontend store but is likewise absent from `EventKind`, so progress live updates should be audited at the same time.

Declare and transport the intended structural events, and add an end-to-end backend-event-to-store test rather than testing the frontend handler with a manually fabricated event only.

## 6. R1-32 — TUI `/goal` is absent from the runner registry

The TUI runner snapshots built-in commands only:

- `terrarium/engine_cli.py:306-309`

`/goal` is plugin-contributed and intentionally not built in:

- `builtins/plugins/goal/plugin.py:65-73`

Direct inspection on the settled tree showed:

```text
goal_in_builtin_registry False
plugin_contribution_keys ['goal']
goal_needs_engine True
```

Therefore `_dispatch_engine_command()` cannot find `/goal`, returns `False`, and the command falls through to the agent path without the trusted Drive service context. The runner also does not refresh this snapshot when plugins are toggled.

Use the active creature's live aggregated registry, not a built-in-only snapshot, and subscribe/rebuild when plugin command contributions change.

## 7. R1-32 — engine-aware TUI commands target launch focus, not active creature

`cmd_context` is created once using `focus_creature_id` and reused for every input:

- `terrarium/engine_cli.py:306-309`
- `terrarium/engine_cli.py:349-355`

The active tab is consulted only after engine-command dispatch. `/drives ...` entered on a sibling creature tab therefore operates with the root/launch creature ID and renders to that tab.

Build/refresh the command context from the current active creature before each engine-aware dispatch. Add a two-creature TUI regression asserting both service target and notice target follow the active tab.

---

# Other incomplete items

## R1-14 — stale migration-lock takeover is not ownership-safe

Read-only schema validation before WAL/DDL is verified, and fast racing opens are serialized. The stale-lock path remains unsafe:

- `terrarium/drive/store_migration.py:192-231`

After 30 seconds, a waiter unconditionally unlinks the lock without checking holder liveness or ownership. A legitimate slow migration can therefore be broken and run concurrently. The original holder's `finally` then unlinks whatever lock occupies that pathname, potentially a newer holder's lock.

Use an ownership token plus process/liveness/age validation, and only unlink when the token still matches. Add a slow-live-holder regression and a takeover regression proving the old holder cannot delete the new holder's lock.

## R1-18 — compatibility equality is not JSON type-exact

Compatibility markers are now enforced, but matching uses Python equality:

- `terrarium/drive/registration.py:259-266`

Python treats `True == 1` and `False == 0`; nested dict/list equality inherits this behavior. A manifest marker `{"api": 1}` therefore accepts implementation `{"api": true}` despite distinct JSON types and the fail-closed contract.

Use recursive JSON type-aware equality. Add scalar and nested bool-vs-number mismatch regressions.

## R1-28 — fsync behavior is implemented but not pinned

Cross-process file locking and non-vacuous concurrent-writer behavior are verified. `drive_settings_io.py` fsyncs the temp file, replaces it, and fsyncs the containing directory, but focused tests do not assert ordering or cleanup on fsync/replace failure.

Add a focused sequence test covering temp fsync → replace → directory fsync, plus failure cleanup and preservation of the previous settings file.

## Saved-session Drive tab has a stale response race

`SessionViewerPage.vue::probeDrives(name)` commits every completed request to shared `hasDrives` without checking that `name` is still the current session:

- `kohakuterrarium-frontend/src/components/sessions/pages/SessionViewerPage.vue:99-110`
- invocation at lines 145-153

A slow response for session A can arrive after switching to B and incorrectly show/hide B's Drives tab. Add an abort or generation/current-name guard and a delayed out-of-order response test.

---

# Documentation and inventory drift

The reports are more honest about the two-pass history, but several final-state claims remain stale:

- `implementation-notes.md:16` says “post round-1 repair” although the table is presented as the post-round-2 final tree.
- `implementation-notes.md:36-38` says approximately 203 changed paths. Current `git status --porcelain` contains 236 changed/untracked paths.
- `implementation-notes.md:67-98` says 35 Drive modules and 29 test modules, one per source module. Current inventory is 40 source modules excluding `__init__.py` and 30 `test_*.py` modules; the mapping is not one-to-one.
- `implementation-notes.md:86` abbreviates the saved viewer route as `api/persistence`; the actual route is `api/routes/persistence/saved_drives.py`.
- `fix-report.md:216-219` records `studio/sessions/drives.py` as 474 lines and `drive/service.py` as 538. They are currently 496 and 593 lines respectively.
- `fix-report.md:165-170`, `:179-190`, and `implementation-notes.md:18-21` must not claim R1-16, R1-32, every residual, and every demanded fail-first regression are complete.

The untracked root `out.log` is a stale failed test transcript from an earlier dependency-broken environment and should not ship as a repository artifact.

---

# Verification performed

Focused auditors independently inspected security/routing, manager/reconcile, topology/provider behavior, schema/migration, settings/registrations/plugins, CLI/TUI, frontend/e2e, persistence/durability, and report correctness.

Reported focused green runs included:

- backend slices: 13, 47, 68, 106, and 117 tests;
- frontend: 84 tests across 10 files plus production build;
- Goal continuation e2e: 1 journey;
- additional persistence/durability selectors: 8 tests.

The orchestrator independently ran a combined high-risk backend slice:

```text
330 passed, 1 warning
```

It also directly reproduced:

1. R1-16 succeeds on the second write after the first move rejection;
2. provider split leaves the same Drive in both parent and child repositories;
3. `drive_proposal_pending` is not a valid `EventKind`;
4. `/goal` is absent from the built-in-only TUI registry;
5. Python compatibility equality accepts JSON-distinct bool/number markers.

The green ship-gate totals are plausible—unit collection is consistent with 12,680 passed + 11 skipped—but broad green suites do not override these concrete behavioral reproductions. The missing sequences are either not tested or asserted too weakly.

No implementation source or tests were modified during this verification. Only this report was added.
