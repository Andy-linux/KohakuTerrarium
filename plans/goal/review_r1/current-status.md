# Round-1 fix verification — current status

> **Reviewed:** `fix-report.md`, updated `implementation-notes.md`, current implementation/tests, eight focused critic audits, and a direct targeted pytest run.
>
> **Verdict:** the statement “all 41 retained findings repaired” is **not accurate yet**.

## Summary

| Status | Count | IDs |
|---|---:|---|
| Verified fixed | 21 | R1-01, 03, 04, 07, 19, 20, 21, 22, 24, 25, 27, 31, 33, 35, 36, 37, 38, 39, 40, 42, 43 |
| Implementation appears fixed, demanded regression coverage incomplete | 4 | R1-10, 11, 12, 15 |
| Partially fixed | 15 | R1-02, 05, 06, 08, 09, 13, 16, 17, 18, 23, 28, 29, 30, 32, 41 |
| Not fixed | 1 | R1-14 |

**Current release status: not ready to merge.**

---

# Remaining implementation defects

## R1-02 — Proposal approval is not bound to the proposal's parent Drive/graph

`approve_proposal_record()` validates the URL's `drive_id` against the path graph, then approves the global `proposal_id` without proving that the proposal belongs to that Drive:

- `studio/sessions/drives.py:248-268`
- `drive/service.py:471-484`

A Drive in graph B can satisfy the URL check while a proposal for a Drive in graph A is approved. Bind approval using a persisted proposal lookup that asserts `proposal.drive_id == path drive_id` and graph membership before mutation. Add a real cross-graph approval negative test.

## R1-05 — Resume/recovery admission still bypasses registration readiness

Normal `_maybe_enqueue()` paths now consult readiness, but reconciliation calls `_enqueue_reason()` directly:

- `drive/manager_reconcile.py:163-186`

Both uncertain recovery and ordinary resume can deliver a registration-unready Drive. Reconciliation must use the same readiness-gated admission path, with an explicit policy for whether recovery may override readiness.

## R1-06 — Initial create assignment and reconciliation are not topology-validated

Explicit `assign_drive()` now validates creature existence, graph existence, membership, and canonical graph. However:

- `create_drive()` accepts `assignee_creature_id` without the same topology check;
- reconciliation does not revalidate a persisted assignment against live topology.

Apply the same trusted topology validation to initial assignment and reconciliation. Invalid persisted targets must become explicitly orphaned/blocked rather than delivered.

## R1-08 — Persisted proposals are lost on graph merge/split

Proposal persistence, revision/epoch pinning, resume rebuild, and atomic approval are implemented. But proposal rows are omitted from:

- repository `export_rows()` / `import_rows()`;
- topology `_ROW_KEYS` and child-row placement.

A topology replacement therefore drops pending proposals. Move proposals transactionally with their parent Drive and collision-check proposal IDs.

## R1-09 — Runtime spec cap is still not authoritative for Generic registration

Central payload validation now covers create, patch, terminal proposal evidence, and progress. `GenericDriveRegistration` still enforces its own independent default spec cap. A runtime `spec_max_bytes` larger than that default remains ineffective.

Remove the independent conflict or configure Generic from the effective runtime cap. Add exact at-limit/limit+1 tests for every configured field/path.

## R1-13 — Sidecar deletion failure is logged and ignored

`studio/persistence/store.py:333-349` catches a Drive sidecar unlink failure, logs it, then deletes the main session and returns success. A locked `.drives` file can survive and be reopened by same-name recreation.

Deletion must fail/return partial failure before removing the main session, or quarantine the undeletable sidecar so it cannot be associated with a new session name.

## R1-14 — Schema validation occurs after writes; concurrent migration is unsafe

This is the one retained finding classified as **not fixed**.

`drive/store.py:404-436` performs:

1. `PRAGMA journal_mode = WAL`;
2. `_SCHEMA` execution;
3. only then reads and validates the existing schema version.

A future-version database is modified before rejection. Validation must inspect existing metadata in read-only/non-mutating fashion before schema creation or WAL changes.

`drive/store_migration.py:180-222` also uses one shared `.migrating` path without an inter-process/thread migration lock. Concurrent opens race through unlink/create/replace and can raise `PermissionError` or duplicate metadata errors. Add a lock and an actual concurrent-open regression.

## R1-16 — Unfenced home movement is still possible while the old worker remains connected

The typed-disallow path checks a remembered old home only when that home is no longer connected:

- `drive/multi_node.py:239-247`

If the connected cached home returns not-found, routing invalidates it, discovers another connected worker, and retries there (`route_drive_write`, lines 264-276). This is still an unfenced A→B movement path and the existing test permits it.

Either disallow **all** home changes until fencing is integrated, or implement the fencing token path. Correct stale module comments and tests accordingly.

## R1-17 — Descriptor defaults can still be silently ignored

`apply_registration_options()` rejects missing `configure()` only when caller-supplied `options` is truthy. If a descriptor declares non-empty defaults but the caller supplies no override, `effective` is non-empty and still stamped as applied without invoking anything.

Reject when `effective` is non-empty and no `configure()` hook exists, not only when raw caller options are non-empty.

## R1-18 — Manifest compatibility metadata is retained but not enforced

Identity, schema range, roles, and verifier mode are compared. `descriptor.compatibility` is parsed but absent from `assert_implementation_compatible()`.

Define compatibility matching semantics and fail closed on mismatch; add a compatibility mismatch test.

## R1-23 — Plugin inventory/prompt refresh is not truly atomic

Commands refresh before system prompt. If prompt refresh fails:

1. the plugin enabled/disabled state is rolled back;
2. the already-committed command registry is not rebuilt after rollback.

This can leave plugin state, prompt, and command inventory inconsistent. Precompute both results before commit, or explicitly refresh commands again after rollback. Add a prompt-refresh failure test, not only collision tests.

## R1-28 — Optimistic settings save is only process-local, and its regression test is flawed

`_SAVE_LOCK` is a Python `threading.Lock`; separate server processes can both pass revision comparison and overwrite each other. Use an OS/file lock or a compare-and-swap persistence mechanism. Fsync the containing directory after `os.replace` if crash durability is part of the atomic-save contract.

Independent targeted execution also found the claimed concurrent-writer regression currently fails:

```text
FAILED tests/unit/studio/test_drive_settings.py::
TestOptimisticConcurrency::test_concurrent_writers_exactly_one_conflicts
1 failed, 187 passed
```

The test lets one writer write content identical to the baseline, so the content-hash revision does not change and both writers can legitimately return `ok`. Change both candidates so each produces a distinct revision, then add a cross-process test.

## R1-29 — Running revision hashes descriptors, not actual implementation identity

The revision includes name/kind/schema/source/compatibility/verifier/options/tuning, but not the actual loaded class/module/code identity. Replacing implementation code while keeping the same descriptor produces the same running revision.

Include stable implementation identity such as resolved module + qualname + package/version/artifact fingerprint. Avoid unstable process-local object representations.

## R1-30 — L4 apply evicts pooled engines even when application failed or requires restart

`api/routes/identity/settings.py:122-137` evicts all other pooled engines after every local apply result, including `rejected` and `restart_required`, and reports `applied_live_engine: "request"` regardless of outcome.

Only report/apply live scope when the result is actually `applied_live`. For restart-required changes, explicitly evict/restart the complete intended scope—including the request engine—or report that no running engine was updated. For rejected changes, evict none.

## R1-32 — TUI subcommands fall through but do not execute with Drive context

Bare `/drives` correctly opens the panel, and subcommands correctly stop being intercepted. However the TUI-created `UserCommandContext` contains only agent/session/registry:

- `terrarium/engine_cli.py:305-308`

It lacks `service`, `drive_service`, `creature_id`, principal, and explicit operator authority. `/drives list/show/...` therefore reaches the command but returns the honest “unavailable” result. That is not functional command parity.

Inject the same trusted local-console context used by Rich CLI, while retaining the safe default-false behavior for contexts that are not explicit local consoles.

## R1-41 — Tool summaries still report aggregate `mixed` durability per record

Per-graph `durability_for(graph_id)` exists, and aggregate status can report `mixed`. But record tools still use `runtime.durability`:

- `drive/tools.py:140`
- `drive/tools_group.py:94`

In mixed engines, every record summary says `mixed` rather than its graph's actual persistence guarantee. Pass the graph ID and use `durability_for()` for per-record views.

---

# Implementation fixed, but regression obligations remain incomplete

These code fixes look correct in direct inspection, but `fix-report.md` overstates the demanded regression coverage.

## R1-10

Explicit-store resolution is cached and topology destinations use the shared resolver. Add merge/split provider tests plus ownership/leak/double-close assertions.

## R1-11

Idempotency travels through export/import, and audit/progress dedupe is implemented. Add split coverage, idempotency collision coverage, and repeated persistent merge cardinality coverage.

## R1-12

`ensure_same_graph()` now drains Drive topology. Add the demanded behavioral regression: two Drive-bearing graphs merged specifically through privileged `group_wire`, then immediately verify row union and obsolete-manager removal.

## R1-15

Operator forwarding is present through MultiNode/Remote/wire/worker. Add successful remote proposal approval and assert the remote `operator_grant` audit row, not only create/assign/default denial.

---

# Newly observed edge case outside the retained 41

## Required prompt callable failure does not fail registration availability

R1-26 was removed from the retained review, so this is not counted as a failed retained item. However, for a descriptor declaring `prompt` as required, a prompt callable that raises, returns `None`, or returns a non-string is silently omitted while the registration remains available. Required-role semantics should fail closed consistently, just as required prompt byte-budget overflow does.

---

# Documentation/report correctness

The following claims must be corrected before the next handoff:

- `fix-report.md:3-5` and `implementation-notes.md:18-21` must not say all 41 are repaired or all demanded fail-first tests were proven.
- `fix-report.md:154-159` already admits the broken typed TUI path, contradicting the completion claim.
- `implementation-notes.md:310-317` still says stable creature resume and registration option injection are deferred, contradicting the implemented R1-43 and R1-17 work.
- `implementation-notes.md:327-333` still shows obsolete pre-round verification counts, while §1 shows newer counts.
- R1-16 documentation/module comments must consistently say fencing is unintegrated and **all** replacement-home routing is disallowed if option 2 remains the chosen fix.

---

# Verification performed for this status review

Focused auditors reported successful targeted runs across security, manager/repository, topology, Laboratory, CLI/frontend, plugins/settings, and resume paths. One auditor ran 224 focused tests plus the R1-43 integration journey; others reported 13, 54, 113, 163, and smaller focused passes.

The orchestrator independently ran:

```text
pytest -q
  tests/unit/api/test_drives_route_scope.py
  tests/unit/terrarium/drive/test_drive_manager.py
  tests/unit/terrarium/drive/test_drive_multi_node.py
  tests/unit/terrarium/drive/test_drive_registration.py
  tests/unit/terrarium/drive/test_drive_topology.py
  tests/unit/terrarium/test_engine_cli_drive_intercept.py
  tests/unit/studio/test_drive_settings.py
```

Result: **187 passed, 1 failed**. The failure is the R1-28 concurrent-writer test described above.

This targeted result supersedes the current report's statement that the exact current tree is fully green. A full ship-gate rerun is required after the remaining repairs.
