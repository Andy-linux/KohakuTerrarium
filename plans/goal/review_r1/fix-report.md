# Round-1 review — fix report (six repair passes)

> **History:** the first repair pass claimed all 41 retained findings fixed;
> the verification audit ([`current-status.md`](./current-status.md))
> confirmed 21, found 4 with missing demanded regression coverage, 15
> partial, and 1 unfixed. A second repair pass then closed every residual
> item from `current-status.md` (including the R1-14 not-fixed item and the
> newly observed required-prompt edge case). A THIRD verification
> ([`round2-status.md`](./round2-status.md)) then reproduced seven release
> blockers plus four incomplete items that the round-2 completion claim did
> not survive; the third repair pass (§4b) closed all of them. A FOURTH
> verification ([`round3-status.md`](./round3-status.md)) then reproduced eight
> sequence/interleaving defects in adjacent production paths and race windows;
> the fourth repair pass (§4c) closed all eight (response:
> [`round3-status-response.md`](./round3-status-response.md)). A FIFTH
> verification ([`round3b-status.md`](./round3b-status.md)) then reproduced six
> atomicity/durability defects in adjacent paths (the same invariants, one
> boundary over); the fifth repair pass (§4d) closed all six (response:
> [`round3b-status-response.md`](./round3b-status-response.md)). A SIXTH
> verification ([`round3c-status.md`](./round3c-status.md)) converged to
> stabilization mode and reproduced five defects at the same invariants one
> boundary over; the sixth repair pass (§4e) closed them with reusable
> primitives (response:
> [`round3c-status-response.md`](./round3c-status-response.md)). The per-finding
> sections below describe the FINAL state after all six passes; §4a records
> the round-2 residual fixes, §4b the round-3 fixes, §4c the round-3b fixes,
> §4d the round-3c fixes, and §4e the round-3d fixes. Ship-gate results in §4.
> Nothing committed.
>
> Companion docs: [`findings.md`](./findings.md),
> [`current-status.md`](./current-status.md) (round-2 verification),
> [`round2-status.md`](./round2-status.md) (round-3 verification),
> [`round3-status.md`](./round3-status.md) (round-3b verification),
> [`round3-status-response.md`](./round3-status-response.md) (round-3b response),
> [`round3b-status.md`](./round3b-status.md) (round-3c verification),
> [`round3b-status-response.md`](./round3b-status-response.md) (round-3c response),
> [`round3c-status.md`](./round3c-status.md) (round-3d verification),
> [`round3c-status-response.md`](./round3c-status-response.md) (round-3d response),
> [`accepted-deviations.md`](./accepted-deviations.md),
> [`../implementation-notes.md`](../implementation-notes.md).

## 1. Critical (all fixed)

| ID | Fix | Key files |
|---|---|---|
| R1-01 | Saved-drive viewer now enters L4 routing: `resolve_request_session_dir` dep mirrors `get_service` (required+anonymous → 401; per-user namespace; **no global fallback**); saved sessions resolve via `resolve_session_path_in` | `api/deps.py`, `api/routes/persistence/saved_drives.py`, `studio/persistence/store.py` |
| R1-02 | Graph scope enforced **in the service layer** (`assert_drive_in_graph` + `_require_manager_in_graph`) so every adapter inherits it; façade `_bind_graph` threads `graph_id` through every ID-addressed op; progress/delivery/audit reads are actor-authorized; cross-node parity (worker `drive_assert_in_graph`, actor on history reads) | `terrarium/drive/service.py`, `studio/sessions/drives.py`, `api/routes/sessions_v2/drives.py`, `drive/remote_ops.py`, `drive/multi_node_ops.py` |
| R1-03 | `_actor_privilege(user, l4_enabled)` + `drive_principal` dep distinguish "L4 disabled local console" from "L4 optional anonymous"; anonymous-optional gets no privilege/operator | `api/routes/sessions_v2/drives.py`, `api/deps.py` |
| R1-04 | Host-level ACL (`laboratory/_internal/app_acl.py`) drops client→client forwards for `studio.settings` / `terrarium.runtime` at the routing hop (peer `from_node` is forgeable, so the host is the enforcement point) + worker-side `sender == "_host"` guards; privilege/operator/actor never trusted from peer payloads | `laboratory/_internal/host.py`, `laboratory/adapters/*` |

## 2. High (all fixed)

- **R1-05** — the initial-vs-rearm contract is now explicit: `Readiness.initial`
  grants one initial delivery; `_maybe_enqueue` consults registration
  `readiness()` on **every** admission, fail-closed on errors; Goal manual mode
  = one initial event, no continuation. (`manager_readiness.py`,
  `registration.py`, `drive/goal.py`)
- **R1-06** — assignment targets validated against live topology at the service
  boundary (`_validate_assignment_target`: creature exists, graph exists,
  membership, canonical graph). (`drive/service.py`)
- **R1-07** — memory repository deep-copies on store **and** read; both
  backends now have identical mutation isolation. (`drive/memory.py`)
- **R1-08** — terminal proposals persist in a new `drive_proposals` table,
  pinned to the proposal-time revision/epoch; approval conflicts on any
  incompatible change; removal is atomic with the terminal transition; the
  in-memory map is a mirror rebuilt on `start()`. (`drive/store.py`,
  `repository*`, `manager_ops.py`)
- **R1-09** — one central payload validator (byte caps + JSON-safety) on
  create/patch/proposal-evidence/progress; manager cap authoritative.
  (`drive/manager.py`)
- **R1-10** — explicit `drive_store` provider resolved exactly once and cached;
  a single destination-repository resolver shared by bind/merge/split.
  (`drive/partition.py`, `topology.py`)
- **R1-11** — idempotency rows travel through export/import and merge/split
  with `(actor, key)` collision checks; append-only audit/progress dedup by id
  (no survivor duplication on repeated persistent merges).
  (`repository_ops.py`, `topology.py`)
- **R1-12** — `channels.ensure_same_graph` drains Drive topology movement
  before returning, covering `group_wire` and every other caller.
  (`terrarium/channels.py`)
- **R1-13** — session deletion removes the `.drives`/`-wal`/`-shm` sidecar
  family before the main file (inlined suffixes, no cross-layer import);
  same-name recreation starts with zero Drives.
  (`studio/persistence/store.py`)
- **R1-14** — sidecar schema version parsed and future/invalid versions
  rejected before writes (`DriveSchemaVersionError`); interrupted/zero-byte
  migration destinations quarantined and rebuilt. (`drive/store.py`,
  `store_migration.py`)
- **R1-15** — `operator: bool = False` threaded through MultiNode/Remote/wire
  DTO/worker adapter with the same `operator_grant` audit semantics; only
  meaningful combined with R1-04 origin enforcement. (`drive/remote_ops.py`,
  `multi_node_ops.py`, `terrarium/wire.py`, lab worker adapter)
- **R1-16** — **option 2 (typed disallow)**: `DriveHomeMovedError` refuses an
  unfenced home replacement after the old home departs; `FencingRegistry`
  remains unintegrated and the release claims were corrected in
  `implementation-notes.md`. Real fencing is future work tied to the worker
  delivery-claim path. (`drive/multi_node.py`)
- **R1-17** — registration options are real: descriptor-validated
  (`option_schema`/`option_defaults`), injected via `configure(effective)` at
  the single `instantiate_registration(name, options)` boundary, surfaced as
  `effective_options` in status, folded into the runtime revision hash;
  declared-but-unconsumed options are rejected (no silent no-op).
  (`drive/registration_options.py` NEW, `studio/identity/drive_settings.py`,
  `studio/catalog/drive_registrations.py`)
- **R1-18** — `from_manifest` parses the full descriptor contract; resolution
  enforces identity + schema range + required roles + verifier mode
  (`assert_implementation_compatible`), failing closed on mismatch.
  (`drive/registration.py`)
- **R1-19** — enabled-registration resolution calls
  `ensure_package_importable(source_package)` first (module-scope import,
  mirrors the existing bootstrap precedent); catalog scans stay import-free.
  (`studio/catalog/drive_registrations.py`)
- **R1-20** — service-level command execution uses the target agent's **live
  aggregated registry** and a trusted context DTO (service / focused creature /
  principal / operator) threaded through Local/Remote/MultiNode/worker; the
  HTTP adapter derives principal+operator from auth; worker `execute_command`
  is `_host`-gated. (`terrarium/creature_ops.py`, `service.py`,
  `remote_service.py`, `multi_node_service.py`, lab worker)
- **R1-21** — `extra.get("is_operator", False)` in both commands; only the
  trusted local console dispatch sets it true explicitly.
  (`builtins/plugins/goal/plugin.py`, `builtins/user_commands/drives.py`,
  `builtins/cli_rich/app_multi.py`)
- **R1-43** — deterministic **audited remap** on resume: a stale persisted
  assignee is matched to the resumed creature via the name encoded in its old
  id; unique match → audited `remap_assignee` (assignee/scope/graph rehomed,
  no epoch bump); ambiguous or missing → explicit orphaned/blocked
  (`resume_unresolved_assignee`) — never a silent guess. Recipe-managed
  creatures already had stable ids; only standalone-agent resume re-mints.
  (`drive/runtime.py` + `manager_reconcile.py` NEW, `terrarium/creature_ids.py`
  NEW, `creature_host.py`)

## 3. Medium (all fixed except the two the review itself removed)

- **R1-22** `/goal` explicit-ID verbs require `kind == "goal"`.
- **R1-23** plugin enable/disable/add preflights contributions, refreshes
  prompt **and** commands atomically, rolls back on collision with a typed
  error.
- **R1-24** canonical names and aliases validated in one namespace with
  provenance; losing contributions contribute no aliases.
- **R1-25** registrations declare `extra_transitions()`; approved edges are
  threaded into repository transitions (controlled reopen works; generic
  still rejects).
- **R1-27** required prompt overflow at the **aggregate** budget now also
  fail-closes availability.
- **R1-28** settings save: lock + unique temp + fsync + atomic replace +
  cleanup; concurrent-writer test proves exactly one stale conflict.
- **R1-29** running revision hashes implementation identity (kind/schema
  range/source/compat/verifier) + normalized effective options + tuning.
- **R1-30** L4 settings apply evicts other pooled engines and reports
  `pooled_scope` honestly.
- **R1-31** rich CLI single-creature runs get engine/service/focus wiring
  (`setup_single_creature`).
- **R1-32** Textual intercepts only bare `/drives`; subcommands reach the
  registry.
- **R1-33** `kt drive`: explicit creature for creature scope, explicit graph
  for graph ops, no `creatures[0]` fallback, global reads stay
  graph-independent (façade rejects creature scope without `scope_id`).
- **R1-35** editor's captured `expectedRevision` flows to the API unchanged;
  stale drafts 409.
- **R1-36** settings conflicts latch: stale draft keeps the original revision;
  save disabled until reload/adopt/merge.
- **R1-37** repair-defaults only on the explicit malformed-file response;
  transient failures are retryable, never saveable defaults.
- **R1-38** creature picker for creature scope; `home_node` field fixed; no
  silent generic fallback; Wake calls the dedicated wake op (new backend
  route); detail loads progress + audit (new ACL'd audit endpoint).
- **R1-39** request-generation/abort guards, state cleared before load,
  reconnect timers tracked/cancelled, shutdown rechecked.
- **R1-40** operator-grant audit rides the elevated mutation's transaction.
- **R1-41** per-graph durability (`durability_for(graph_id)`; aggregate
  `"mixed"`), consumed by record views.
- **R1-42** graph-home resolution probes all workers; duplicate homes raise
  `GraphHomeIntegrityError`.

## 4. Ship-gate results (final tree)

See `implementation-notes.md` §1 for the refreshed numbers recorded from the
final verification run on this exact tree (unit / integration / six required
e2e journeys / black / ruff / file-size / dep-graph / pollution / frontend
vitest + build). The pre-existing legacy prettier-dirty files on `main`
(untouched by this work) remain the only `format:check` noise.

## 4a. Round-2 residual fixes (closing current-status.md)

- **R1-14** (was not fixed): `_open_conn` validates existing schema
  READ-ONLY before any WAL pragma/DDL (future-version stores rejected
  untouched); migration serialized by an O_CREAT|O_EXCL inter-process lock
  with unique per-attempt temps; racing-opens regression (8 threads,
  exactly one migration).
- **R1-02/06/16/30** (security residuals): proposal approval bound to the
  URL Drive + graph via persisted-proposal lookup; create-time assignee
  topology validation; ALL home movement disallowed (a re-resolve landing
  on a different connected worker is `DriveHomeMovedError`); pool eviction
  keyed on the actual apply outcome (rejected → none; restart_required →
  honest scope incl. the request engine).
- **R1-05/08/09/13/41** (runtime residuals): reconcile (resume AND
  recovery) readiness-gated with a documented no-override policy; reconcile
  revalidates persisted assignments against live topology (invalid →
  orphaned/blocked); proposals travel through export/import + split
  placement with ID-collision conflicts; Generic's independent spec cap
  removed (runtime cap authoritative; at-limit/limit+1 tests per field);
  locked sidecars are quarantined (or block main-file deletion); per-record
  durability via `durability_for(graph_id)` in both tools.
- **R1-17/18/23/28/29/32** (settings residuals): defaults-without-
  `configure()` rejected on EFFECTIVE options; manifest `compatibility`
  markers enforced fail-closed; plugin rollback re-syncs the command
  registry after a prompt-refresh failure; settings save cross-process
  file-locked (repo `FileLock` primitive) with a de-vacuoused concurrency
  test + subprocess test; running revision includes implementation identity
  (module + qualname + distribution version); TUI typed `/drives`/`/goal`
  execute against the trusted local-console context (explicit
  `is_operator=True`; flagless contexts stay unprivileged).
- **R1-10/11/12/15** (coverage debts): the demanded provider-lifecycle,
  idempotency/cardinality, group_wire-merge, and remote operator-audit
  regressions all added.
- **New edge case**: a REQUIRED prompt callable that raises / returns
  None / non-string now fails the registration closed (parity with the
  byte-budget rule).
- **Ship-gate catch (post-R2, lead-fixed)**: the R1-05 reconcile gating
  broke restart continuation for `re_arm`-style goals — reconcile checked
  current-generation readiness (False between generations) but never ran
  the post-ack re-arm evaluation, so `continue_when_ready` pursuit died
  across restart. Fix: reconcile falls back to the same re-arm path the
  live ack callback uses (reason `resume`/`recovery`); pinned fail-first in
  `test_drive_manager.py::TestContinuation::
  test_reconcile_rearms_settled_continuation_after_restart`. The Goal e2e
  journey was simultaneously corrected to the repaired contract: a
  BUDGET-EXHAUSTED goal is deliberately NOT redelivered on restart
  (readiness gates every admission); reviving it is an explicit user
  budget-raise + wake, which the journey now exercises end-to-end.

## 4a-b. Round-3 fixes (post round-2 verification, `round2-status.md`)

The round-2 completion claim did not survive a third verification, which
reproduced seven release blockers plus four incomplete items. All are now
fixed, each with a fail-first regression test encoding the reviewer's exact
reproduction (verified against the demanded shape: absence-not-just-presence,
repeated-call-not-first-call, real-registration-with-dispatch,
backend-to-subscriber):

- **R1-16 (second-call bypass)** — `resolve_drive_home` refused the first
  stale-home re-resolution but wrote the replacement into the active+sticky
  caches *before* `route_drive_write` raised, so the next write saw it as an
  ordinary cached home and executed unfenced. The move is now refused BEFORE
  any cache write and the refusal holds on every subsequent write.
  (`drive/multi_node.py`; `test_refused_move_stays_refused_on_every_later_write`
  asserts both attempts raise and the caches stay unmoved.)
- **Provider-backed split duplication (R1-10/R1-11)** — `_install_child`
  upsert left the moved Drive in the retained parent repository as well. Added
  `Mutation.deleted_drives` with cascade delete in both backends and
  `repository_ops.replace_rows` (import + prune in one transaction); split now
  uses it. Regression asserts absence from the parent plus exactly-one-child
  cardinality across drives / assignments / deliveries / progress / audit /
  proposals. (`drive/repository.py`, `memory.py`, `store.py`,
  `repository_ops.py`, `topology.py`)
- **R1-05 production-Goal restart** — reconcile enqueued a stale-generation
  `resume` before evaluating re-arm, so production `GoalDriveRegistration`
  (`ready=True` + `re_arm=True`) got a superseded duplicate instead of a
  continuation. Reconcile now tries re-arm FIRST when the current generation is
  settled (`_current_generation_settled`), falling back to ordinary resume for
  non-re_arm registrations. The round-2 `_InitialRearmReg` test (synthetic
  `ready=False`) is superseded by a REAL-Goal test that dispatches and asserts
  an acknowledged generation+1 with no superseded resume duplicate.
  (`drive/manager_reconcile.py`, `manager_readiness.py`;
  `test_production_goal_restart_rearms_generation_not_superseded`)
- **R1-05 uncertain manual-Goal recovery** — a superseded (uncertain) delivery
  consumed the one-per-epoch `initial` grant, permanently suppressing recovery
  of an admitted-but-unacknowledged manual Goal. `_readiness_admits` now
  excludes superseded deliveries from the initial-consumed check. Real
  manual-Goal regression proves recovery re-admission after restart.
  (`drive/manager_readiness.py`;
  `test_manual_goal_uncertain_recovery_readmits_after_restart`)
- **Dropped structural events** — `drive_proposal_pending` and `drive_progress`
  were emitted but absent from `EventKind`, so `_on_observation` swallowed the
  `ValueError` and the frontend never learned the `proposal_id`. Both kinds are
  now declared; `_on_observation` drops only an explicit internal-kinds set and
  logs loudly on any other unknown kind. Integration test asserts both events
  arrive at a real `Terrarium.subscribe` subscriber (backend-to-store, not a
  fabricated frontend event). (`terrarium/events.py`, `drive/runtime.py`)
- **R1-14 lock ownership** — stale-lock takeover unlinked unconditionally after
  30s, so a live slow migration could be broken and the old holder's `finally`
  could delete a newer holder's lock. The lock now stamps `<pid>:<uuid>`;
  takeover requires the holder be provably dead (portable liveness via
  `os.kill` / Windows `OpenProcess`) AND aged; unlink happens only on token
  match. (`drive/store_migration.py`; `TestMigrationLockOwnership`)
- **R1-18 JSON type-exact equality** — compatibility matching used Python
  equality (`True == 1`, `False == 0`). Recursive `json_type_equal` now rejects
  bool-vs-number even when nested. (`drive/registration_options.py`;
  `TestManifestImplementationCompatibility`)
- **R1-32 TUI `/goal` + active-tab targeting** — the runner snapshotted
  built-in commands only (so the plugin-contributed `/goal` was invisible) and
  reused a launch-focus command context for every tab. The runner now reads the
  active creature's live aggregated registry per dispatch and rebuilds the
  trusted context (service / creature_id / principal / `is_operator=True`) from
  the active tab. (`terrarium/engine_cli.py`, `engine_cli_commands.py`)
- **fsync coverage + saved-viewer probe race** — `drive_settings_io` fsync
  ordering (temp fsync → replace → dir fsync) and failure-cleanup are pinned;
  `SessionViewerPage.probeDrives` is guarded with a generation token against
  stale out-of-order responses.

## 4c. Round-3b fixes (post round-3 verification, `round3-status.md`)

The round-3 verification reproduced eight further defects — adjacent production
paths and race interleavings the round-3 tests did not cover. All eight are
fixed, each with a fail-first regression encoding the reviewer's exact
reproduction (each confirmed failing on the pre-fix code, passing after).

> **Correction (see §4d, round-3c):** the round-3b verification
> (`round3b-status.md`) showed several of these claims were premature — the lock
> fix (#2, the disclosed nanogap plus a second age/owner race), the fan-out
> R1-16 fix (#1, a duplicate-home path still poisoned the cache), the
> saved-viewer read-only fix (#7, the parent `SessionStore` was still opened
> writable), and the dir-fsync fix (#8, `EINVAL` was silently swallowed); the
> crash-atomic recovery fix (#4) was correct for a crash but did not cover the
> *deferred* recovery case (recovery blocked by readiness/backpressure), which
> still lost the warning. Round-3c (§4d) closed all of them properly. The
> bullets below describe the round-3b state; read them together with §4d.

- **R1-16 fan-out read bypass (#1)** — the `list_drives()` fan-out
  (`fanout_list_views`) unconditionally `put_drive_home()`'d every Drive,
  re-warming the active + sticky caches to the new worker after a refused move,
  so the next write executed there unfenced. The warm now writes only when the
  fan-out home is unchanged from `last_drive_home` (or is the first
  observation); a moved Drive stays fenced. (`drive/multi_node.py`;
  `test_list_fanout_cannot_bypass_refused_move` asserts active stays `None` /
  sticky stays `A` after the fan-out and the second write still raises.)
- **R1-14 lock TOCTOU (#2)** — `_release_lock` / `_break_stale_lock` read and
  validated the token, then unlinked by pathname, so a holder that replaced the
  file between those steps got its lock deleted. Both now pin the lock's on-disk
  identity (st_dev/st_ino) and unlink through `_unlink_if_same`, which re-stats
  immediately before unlinking and unlinks only on identity match.
  (`drive/store_migration.py`; `test_release_keys_on_identity_not_path`,
  `test_break_keys_on_identity_not_path` interpose a replacement in the
  read→unlink window and assert it survives.) **Known limitation:** this closes
  the reproduced window, but an irreducible stat→unlink nanogap inherent to
  path-based locking remains; eliminating it entirely needs an fd/flock-based
  lock rewrite (deliberately scoped out this round).
- **Malformed schema markers quarantined before rejection (#6)** — a
  present-but-invalid marker (unparseable / `<1` / future) was classified
  incomplete and quarantined before validation. `_reject_invalid_sidecar_marker`
  now raises `DriveSchemaVersionError` read-only at the very top of migration,
  before any lock/quarantine/rebuild side effect; a genuinely absent/zero marker
  still returns silently. (`drive/store_migration.py`;
  `test_malformed_sidecar_marker_rejected_not_quarantined` asserts the active
  file is byte/mtime-identical and no `.corrupt` is created.)
- **Goal restart during cooldown emits stale-generation work (#3)** — reconcile
  could not distinguish "registration does not support re-arm" from "re-arm
  supported but deferred by cooldown / dependency / backpressure", so it fell
  back to a gen-0 `resume` that dispatch superseded. `_reevaluate_readiness` now
  returns a three-way `ReadinessOutcome` (NOT_APPLICABLE / DEFERRED / REARMED);
  reconcile resumes only on NOT_APPLICABLE and enqueues nothing stale when
  deferred. (`drive/manager_reconcile.py`, `manager_readiness.py`;
  `test_goal_restart_during_cooldown_emits_no_stale_resume` — a real Goal still
  in cooldown at reconcile produces no resume row and re-arms gen-1 after
  cooldown elapses.)
- **Uncertain recovery not crash-atomic (#4)** — superseding the uncertain
  delivery and enqueueing its recovery were separate repository ops; a crash
  between them lost the recovery intent, so the next restart delivered a
  warning-less resume. `_recover_uncertain` now builds the supersede +
  claimed→pending + recovery delivery + outbox into ONE `Mutation` committed via
  `_run_mutation`, so a crash before commit rolls back both halves.
  (`drive/manager_reconcile.py`; `test_uncertain_recovery_is_crash_atomic` —
  crash before commit leaves the uncertain attempt intact, retry delivers
  `drive_recovery` + RECOVERY_WARNING.)
- **Drive events lack graph identity (#5)** — `DriveRuntime` emitted every
  EngineEvent with `graph_id=None` because a single shared observer served all
  graphs. A `_GraphScopedDriveRegistry` subclass binds a per-graph observer at
  the manager-build choke point, so every event is stamped with its graph.
  (`drive/runtime.py`; unit `TestObservationGraphIdentity` + integration
  `test_drive_runtime_local_mvp` fattened with a graph-A-filtered
  `Terrarium.subscribe` subscriber that must see graph A's events and never
  graph B's.)
- **Saved-session viewing not read-only (#7)** — the viewer opened a writable
  `SessionStore` and ran the migrating repository helper, creating a sidecar on
  read. It now short-circuits to `[]` when no `.drives` sidecar exists (never
  creating it) and, when one exists, opens it via an `immutable=1` URI with no
  migration / schema / WAL / writable companions
  (`open_session_drive_repository(read_only=True)`). (`drive/store.py`,
  `api/routes/persistence/saved_drives.py`;
  `test_reading_driveless_session_creates_no_sidecar`,
  `test_reading_existing_sidecar_does_not_mutate`.)
- **POSIX directory-fsync failures suppressed (#8)** — `_fsync_dir` swallowed
  dir-open + fsync errors, so `_atomic_write` could report success without the
  rename-durability barrier. The rewrite opens the dir fd BEFORE `os.replace`
  (a barrier-establishment failure aborts pre-commit, previous file intact) and
  fsyncs AFTER, propagating real failures and tolerating only `errno.EINVAL`.
  (`studio/identity/drive_settings_io.py`; `TestAtomicWriteDirBarrier` covers
  open-failure abort, fsync-failure propagation, and the EINVAL carve-out.)

## 4d. Round-3c fixes (post round-3b verification, `round3b-status.md`)

The round-3b verification reproduced six further defects — three release
blockers and three correctness/contract issues in atomicity and durability
paths, several of them deeper versions of round-3b claims that were premature.
All six are fixed, each with a fail-first regression encoding the reviewer's
exact reproduction (response: `round3b-status-response.md`):

- **R1-14 migration lock — OS-backed rewrite (blocker 1)** — the round-3b
  identity-guard still deleted by pathname (a replacement after the final
  `stat()` was unlinked) and had a second age/owner-read race (an unstamped
  replacement was classified stale-by-empty-token and deleted). The pathname /
  token / stale-takeover-by-unlink machinery is deleted entirely and replaced
  with the repo's `utils/file_lock.py` `FileLock` (fcntl.flock / msvcrt.locking)
  — an OS-level exclusive lock held via an open handle for the full migration
  lifetime, auto-released by the kernel on process death, never unlinked. Both
  races vanish by construction (no unlink to race). (`drive/store_migration.py`
  510→344 lines; `TestMigrationLockOwnership` replaced with OS-lock-invariant
  tests: mutual exclusion, no foreign deletion, release-does-not-unlink,
  reacquire-after-free, OS auto-release on holder death via subprocess kill.)
- **Deferred uncertain recovery keeps semantics (blocker 2)** — when recovery
  was blocked by readiness / dependency / backpressure, reconcile still
  superseded the uncertain attempt without persisting recovery intent, so a
  later reconcile emitted a warning-less `resume`. The uncertain-supersede is
  now done ONLY inside the same atomic mutation that admits the recovery
  delivery; a deferred recovery leaves the uncertain row intact for the next
  reconcile to recover with `RECOVERY_WARNING`. (`drive/manager_reconcile.py`;
  the bug-encoding readiness-gated test corrected to assert retention, plus
  `test_deferred_recovery_retains_uncertain_then_recovers_when_cleared`.)
- **Duplicate-home fan-out leaves no trusted route (blocker 3)** — the fan-out
  warmed the first home before discovering another worker claimed the same
  Drive; it raised `DriveRouteIntegrityError` but the first home stayed cached
  and the next write trusted it. `fanout_list_views` is restructured into
  collect-all → validate → warm: a duplicate-home Drive is never cached (fails
  closed). (`drive/multi_node.py`;
  `test_duplicate_home_fanout_leaves_no_trusted_route` asserts the raise, both
  caches stay `None`, and the next write re-probes/refuses.)
- **Memory repository atomic commit (defect 4)** — the in-memory transaction
  applied mutations incrementally, so a mid-`_apply` failure left a partial
  commit. `commit` now snapshots the nine canonical containers before the apply
  loop and restores them on any exception (shallow copy suffices — `_apply`
  replaces records via `dataclasses.replace`, never mutating in place, so R1-07
  isolation is preserved). (`drive/memory.py`;
  `test_mid_commit_failure_restores_full_precommit_state` fails the last
  `_apply` step and asserts the full pre-commit state.)
- **Saved viewer no longer opens the parent session (defect 5)** — the viewer
  still constructed a writable `SessionStore(path)`, which initialised the
  parent `.kohakutr` merely by viewing. `_read_saved_drives` now derives the
  sidecar path directly (`drive_sidecar_path(Path(path).expanduser())`,
  byte-identical to the old `store.path` derivation) and opens the sidecar via a
  new path-based `open_drive_repository_readonly` — no `SessionStore`
  constructed. (`drive/store.py`, `api/routes/persistence/saved_drives.py`;
  `test_viewing_driveless_session_does_not_initialise_parent` asserts the parent
  byte-size is unchanged.) This corrects §4c #7, which read the sidecar
  read-only but still opened the parent writable.
- **EINVAL dir-fsync honest contract (defect 6)** — round-3b silently swallowed
  an `EINVAL` directory-fsync into an unqualified success. `_fsync_dir_fd` now
  logs at WARNING and returns `False` on `EINVAL`; `_atomic_write` returns
  whether the directory barrier was established and its docstring states file
  contents are unconditionally crash-durable (temp fsync + atomic replace still
  strictly enforced) while the directory-entry barrier is best-effort where the
  platform rejects it. (`studio/identity/drive_settings_io.py`;
  `test_dir_fsync_einval_is_tolerated_but_signalled` asserts the WARNING + the
  `False` signal rather than silent success.)

## 4e. Round-3d fixes (post round-3c verification, `round3c-status.md`)

The round-3c verification converged to stabilization mode: the six round-3b
reproductions were genuinely fixed, but the same invariants were violated one
boundary over. Rather than patch symptoms, this pass implements the reviewer's
proposed reusable primitives. All five defects are fixed, each with a fail-first
regression (response: `round3c-status-response.md`):

- **Routing uniqueness primitive (blocker 1)** — the round-3c fan-out fix only
  covered a cold cache; a PRE-cached duplicate fan-out raised but left the
  cached route trusted, and delivery replay accepted the first claimant. A
  shared `resolve_unique_home(cache, kind, object_id, nodes, probe, *,
  generation, fence)` now backs drive resolution, fan-out, AND delivery replay:
  it probes all nodes, returns only on exactly one claimant, and on a duplicate
  quarantines the id + invalidates any cached route; probe failure →
  `DriveRouteIndeterminateError`; cache entries are generation-bound. The
  production caller `multi_node_ops._resolve_delivery_home` was rewired to it.
  (`drive/multi_node.py`, `drive/multi_node_ops.py`;
  `test_prewarmed_route_duplicate_fanout_quarantines_and_reprobes`,
  `test_duplicate_delivery_is_integrity_not_first_wins`.)
- **Transaction-current recovery admission (blocker 2)** — admission ran in
  preflight, so between preflight and commit a Drive could go BLOCKED or a
  concurrent reconcile could duplicate a recovery. Admission moved INSIDE the
  `_run_mutation` transaction: it re-reads txn-current status / assignment / live
  rows, enforces a unique recovery key (≤1 non-superseded recovery per
  drive+epoch), re-checks backpressure, and validates an externally-computed
  readiness version token (the readiness callback never runs under the SQLite
  lock). (`drive/manager_reconcile.py`, `manager_readiness.py`, new
  `manager_admit.py` — the extraction that keeps `manager_readiness.py` ≤600;
  `test_block_between_preflight_and_commit_defers_recovery`,
  `test_concurrent_reconciles_admit_exactly_one_recovery`.)
- **Offline snapshot consistency (blocker 3)** — the sidecar read-only open used
  `immutable=1`, which ignores WAL state (stale/missed rows, WAL-only failures,
  raw 500s). It is now WAL-aware: `mode=ro` when a `-wal` companion exists
  (committed WAL rows read consistently), `immutable=1` only when fully
  checkpointed (nothing to miss, no `-wal`/`-shm` spawned — preserving the
  round-3c non-mutation guard); one read transaction; SQLite errors mapped to
  typed 409, never 500. (`drive/store.py`,
  `api/routes/persistence/saved_drives.py`;
  `test_committed_wal_rows_are_read_offline`,
  `test_route_busy_sidecar_returns_409`.)
- **Caller-visible durability (defect 4)** — `save_settings()` returns a typed
  `SaveSettingsResult(durability=FULL|FILE_ONLY)` (a `DriveSettings` subclass so
  `dataclasses.replace` callers keep working) and emits a structured WARNING when
  only file-content durability held. (`studio/identity/drive_settings.py`;
  `test_dir_barrier_einval_reports_file_only_and_warns`.)
- **Migration-lock hardening (defect 5)** — the deadline is now checked before
  the slow completeness probe (strict `_MIGRATE_LOCK_TIMEOUT_S` bound), a failed
  migration cleans its `.migrating.<uuid>` temp, and the migrate-lock file is
  pinned as excluded from every sidecar-family teardown path.
  (`drive/store_migration.py`;
  `test_deadline_enforced_before_slow_completeness_probe`,
  `test_failed_migration_leaves_no_migrating_temp`,
  `test_migrate_lock_survives_sidecar_family_teardown`.)

Two disclosed judgment calls: the snapshot open uses a WAL-presence hybrid
rather than unconditional `mode=ro` (a pure `mode=ro` open spawns `-wal`/`-shm`
companions on a checkpointed sidecar and would re-break the non-mutation guard);
and `SaveSettingsResult` is a `DriveSettings` subclass (composition would break
in-repo `dataclasses.replace` callers). Both are argued in
`round3c-status-response.md`.

## 5. Cross-cutting notes

- **R1-16 final semantics**: no unfenced home movement can execute a write —
  departed-home replacement AND connected-home replacement both raise
  `DriveHomeMovedError`, and (round-3) the refusal holds on every subsequent
  write because the replacement home is never written into the active/sticky
  caches; `FencingRegistry` remains deliberately unintegrated until the worker
  delivery-claim path grows token validation.
- **Environment**: the review environment's missing `attrs`/`annotated_types`
  turned out to also affect this venv mid-round (drift, likely from the review
  run); reinstalled, mcp suites green again.
- Two extra size-cap splits landed while repairing: `studio/sessions/drives.py`
  → `drives.py` (496) + `drives_serde.py` (280); `drive/service.py` (593) +
  `service_reads.py` (104). The temporary file-size allowlist entry was removed
  — no new-in-feature file is allowlisted.
- New modules this round: `laboratory/_internal/app_acl.py`,
  `drive/registration_options.py`, `drive/manager_reconcile.py`,
  `drive/store_migration.py`, `drive/repository_rows.py`,
  `terrarium/creature_ids.py`, `studio/sessions/drives_serde.py`,
  `drive/service_reads.py`.
