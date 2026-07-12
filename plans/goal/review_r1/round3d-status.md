# Round 3d stabilization implementation and verification

> **Scope:** invariant-level verification followed by direct implementation of the repairs. This round did not stop at the exact round-3c reproductions; it audited adjacent callers, concurrency windows, lifecycle paths, managed API/UI surfaces, and crash recovery.
>
> **Result:** the concrete release blockers reproduced during this round have been repaired. The final blocker-only audit reported no remaining concrete high blocker in the reviewed invariant areas.
>
> **Repository state:** changes remain uncommitted in a pre-existing large working tree. `plans/` is ignored, so this report is not included by ordinary Git status/add behavior.

## Implementation summary

### 1. One fail-closed routing authority

- Home arbitration now requires complete evidence from all connected workers.
- Probe failures quarantine the object and revoke mutation authority instead of counting as negative evidence.
- Membership is bound to a monotonic epoch and revalidated after awaited probes.
- Mutations force fresh arbitration so claim changes without membership changes cannot use a stale cache.
- Delivery replay and proposal approval use the same unique-home primitive.
- Proposal routing gained a read-only worker locate operation.
- Graph-home resolution now also validates a stable membership epoch.
- `get_drive()` uses fresh complete arbitration, preventing cached reads from hiding a duplicate or moved home.
- Refused home movement invalidates only the active route while retaining the sticky old-home fence.

### 2. Transaction-current recovery admission

- Recovery tokens bind Drive revision/status/epoch, full assignment identity and state, dependency states, acknowledged-turn count, and evaluation time.
- The transaction re-reads every superseding delivery and requires it still classify as uncertain.
- Supersession and claimed-row reset are built from transaction-current rows, preventing an acknowledged row from being overwritten by stale preflight data.
- Orphaned or otherwise non-live assignments are rejected.
- Existing live/recovery rows and graph backpressure are checked inside the transaction.
- Readiness callbacks remain outside the SQLite lock, with a short validity lease rather than an impossible zero-drift timestamp equality.

### 3. Coherent non-mutating saved-session views

- The viewer acquires the canonical session writer lock and refuses a live writer with a typed conflict.
- SQLite's backup API now creates a transactionally coherent private snapshot, including committed WAL state.
- The source session is never opened as a writable database; checkpointed sources use immutable open and WAL sources use read-only open.
- Missing sidecars remain an empty saved view, while companion churn, permission errors, busy state, schema problems, malformed row JSON, and other corruption are translated into typed Drive errors rather than HTTP 500.
- The parent session and Drive sidecar family remain unchanged by viewing.

### 4. Caller-visible settings durability and one writer

- Settings saves return a wrapper containing the saved settings and `FULL` or `FILE_ONLY` durability while preserving the historical `.revision` convenience.
- The durability result is propagated through local and remote node adapters, worker transport, HTTP, CLI, rich CLI, TUI, frontend store, and a visible frontend warning.
- Raw `drive-settings.yaml` editor writes now pass through the canonical parser, cross-process lock, optimistic check, unique temp, file fsync, atomic replace, and directory-barrier result.
- Managed HTTP and raw-editor saves require an explicit revision or expect-absent precondition.
- First creation has distinct `expected_exists=False` semantics; unconditional write remains available only to lower-level programmatic callers that deliberately omit a precondition.
- Invalid combinations are typed validation errors.
- Blocking file-lock polling is moved to worker threads from async API/worker handlers.
- Frontend catalog-status refresh no longer rebases a draft onto a revision whose content it never loaded.

### 5. Migration and deletion lifecycle

- Migration uses the persistent OS-backed lock for its full lifecycle.
- Completeness probes obey the configured deadline, abandoned UUID migration files are swept under lock, and incomplete main/WAL/SHM families are quarantined together.
- Session deletion first acquires session writer locks and then migration locks.
- Parent DB/WAL/SHM, Drive DB/WAL/SHM, and split intents are renamed aside as one namespace-atomic family. A rename failure restores every prior name before returning; unlink failure leaves an isolated orphan name rather than a reopenable canonical file.
- The persistent lock file is intentionally retained to avoid lock-inode split races.

### 6. Split publication and crash recovery

- Ordinary split installation keeps repository/provider identity and restores every touched destination after an installation failure, continuing restoration even if one rollback fails.
- Persistent splits write an fsync'd roll-forward intent before child publication.
- Intents record actual repository paths, including persistent provider repositories, child session paths, and complete child payloads.
- Startup, graph-store binding, and the final restoration barrier recover unfinished intents before dispatchers start.
- Recovery is idempotent through repository `replace_rows()` and deletes the intent only after every destination succeeds.
- If required child sessions were deleted, recovery cancels the intent instead of recreating deleted Drive state.
- Session deletion includes committed and temporary split-intent files, preventing same-name recreation from replaying stale data.

## Verification performed

### Python

- Combined affected Drive/API/Studio/integration slice: **1,111 passed**.
- File-size guard: **1,578 passed**.
- Additional focused runs throughout the audit covered routing, recovery, saved viewing, settings, migration, persistence deletion, topology split/merge, and resume.
- Ruff passed for all touched backend modules in the stabilization set.
- `git diff --check` passed; only existing line-ending warnings were emitted.

### Frontend

- Drive settings Vitest slice: **18 passed**.
- Production frontend build: **passed**.
- Build emitted existing component-name and bundle-size warnings, not failures.

### Independent audit loop

Multiple blocker-only reviews were run after each consolidation step. They found and drove repairs for:

- partial routing evidence and graph membership races;
- impossible zero-drift recovery admission;
- incoherent file-by-file WAL snapshots;
- CAS bypasses and event-loop blocking;
- migration/deletion resurrection races;
- split rollback and process-crash publication gaps;
- provider-path recovery mistakes;
- stale split intents surviving deletion.

The final focused audit of intent naming/deletion/recovery reported **no remaining concrete high blocker**.

## Residual scope and caveats

- This is not a repository-wide clean-tree claim. The working tree already contains hundreds of tracked and untracked changes; the index remains outside the scope of this implementation report.
- The known unrelated baseline e2e issue and repository-wide Prettier debt were not repaired here.
- POSIX advisory locks cannot prevent unrelated external code with directory-write authority from unlinking/replacing a lock pathname; official project lifecycle paths now preserve lock files.
- The durable split-intent test pins exact repository targets, cancellation on deleted sessions, and filename matching. A subprocess kill at every publication boundary would be valuable additional fault-injection coverage, but no concrete high defect remained after the final audit.

## Final status

For the routing, recovery, offline snapshot, settings durability/CAS, migration/deletion, and Drive split invariants reviewed in round 3d, the stabilization implementation is **ready for integration testing and commit preparation**.

It should not be described as a clean repository-wide release until the pre-existing working-tree, full-e2e, and formatting debt are handled separately.
