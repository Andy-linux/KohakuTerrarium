# Drive runtime resource — implementation notes

> **Status:** implementation COMPLETE through all phases (0, A–K) of
> [`impl-plan.md`](./impl-plan.md), 2026-07-12. Nothing committed; the whole
> batch is one uncommitted working tree awaiting review.
>
> **Canonical design:** [`design.md`](./design.md). **Build sequence:**
> [`impl-plan.md`](./impl-plan.md). **Engineering decisions:**
> [`phase0-findings.md`](./phase0-findings.md) (including the dated storage
> addendum under Question 1).
>
> **Audience:** the plan-author review agent + maintainer. This file records
> what was actually built, every deviation from the plan with its reason,
> every bug found and fixed during the build, and the deferred follow-ups.

## 1. Verification snapshot (final tree, post round-3d repair)

Six review/repair passes are complete. Round 1 repaired all 41 findings
(4 Critical / 18 High / 19 Medium); round 2 closed the residuals the round-1
pass left open; round 3 closed the seven release blockers plus the four
incomplete items the round-2 verification (`review_r1/round2-status.md`)
reproduced; round 3b closed the eight sequence/interleaving defects the round-3
verification (`review_r1/round3-status.md`) reproduced; round 3c closed the six
atomicity/durability defects the round-3b verification
(`review_r1/round3b-status.md`) reproduced — including replacing the migration
lock with an OS-backed lock held for the full migration lifetime; round 3d
closed the five stabilization defects the round-3c verification
(`review_r1/round3c-status.md`) reproduced, implementing reusable primitives
(routing uniqueness, transaction-current recovery admission, offline WAL
snapshot) rather than one-off patches. Every fix carries a fail-first regression
test encoding the reviewer's exact reproduction — see
[`review_r1/fix-report.md`](./review_r1/fix-report.md) for the per-finding
record (§4b = round-3, §4c = round-3b, §4d = round-3c, §4e = round-3d) and the
responses [`round3-status-response.md`](./review_r1/round3-status-response.md)
(round-3b), [`round3b-status-response.md`](./review_r1/round3b-status-response.md)
(round-3c), and
[`round3c-status-response.md`](./review_r1/round3c-status-response.md) (round-3d).

| Gate | Result |
|---|---|
| `pytest tests/unit/` | 12,740 passed, 11 skipped |
| `pytest tests/integration/` | 167 passed, 1 skipped |
| `pytest tests/e2e/` (full dir, local) | 79 passed, 1 failed — the single failure is `test_multinode_deep_probes.py::test_bug_145_cross_node_output_wire_url_variants`, a PRE-EXISTING `main` failure (generic cross-node output-wire URL scoping introduced by commit `cde9a8b3`; the route `wiring.py` and `_helpers.resolve_creature_id` are unmodified by this feature, and the one Drive edit to `multi_node_routing.py` is off that request path) that sits outside the tracked "required-6" e2e set. All six required files pass: prog_terrarium, api_terrarium, api_studio, api_settings, multinode_journey, multinode_real. |
| Frontend: vitest / `npm run build` | 788 passed / build lands in `web_dist/` |
| Frontend: `npm run format:check` | 39 PRE-EXISTING prettier failures in tracked non-Drive files (auth / shell / tab-group components, last touched by the split-tab-groups + macro-shell commits); every Drive frontend file passes. Not introduced by this feature. |
| `black --check` / `ruff check` (src + tests) | clean (1,387 files) |
| File-size guard / dep-graph lint / real-config pollution guard | green; no new-in-feature file is allowlisted (size-cap splits used instead — round-3d added `drive/manager_admit.py` to keep `manager_readiness.py` ≤600) |

All six repair passes are recorded in `review_r1/fix-report.md` (§4a =
round-2 residuals + the post-R2 restart-continuation catch; §4b = round-3;
§4c = round-3b; §4d = round-3c; §4e = round-3d); the audits that drove them are
`review_r1/current-status.md` (round-2), `review_r1/round2-status.md`
(round-3), `review_r1/round3-status.md` (round-3b, response
`review_r1/round3-status-response.md`), `review_r1/round3b-status.md`
(round-3c, response `review_r1/round3b-status-response.md`), and
`review_r1/round3c-status.md` (round-3d, response
`review_r1/round3c-status-response.md`).

Working-tree footprint: 239 paths (`git status --porcelain`) — the untracked
`terrarium/drive/` tree, the frontend Drive UI, tests, docs ×3 locales,
`builtins/plugins/goal/` + `terrarium/drive/goal.py` (built-in, see §4.11),
and additive integration wiring across `src/kohakuterrarium`.

## 2. Phase completion (impl-plan §13 template)

| Phase | Status | Notes |
|---|---|---|
| 0 Review + spike | ✅ | `phase0-findings.md`: 5 locked decisions; Q1 later amended (§4.1 below) |
| A Models/policy | ✅ | + `requests.py` split; +8 generic transition edges (§4.2) |
| B Repository/outbox | ✅ | 5-file split; session gains a generic companion-closer hook only |
| C Registrations/ACL | ✅ | + `snapshot.py` split; ACL in new `acl.py` (policy.py at cap) |
| D Manager/delivery | ✅ | sink/settlement contract in `sink.py`; verifier pipeline enforced |
| E Engine args/ingress (M1) | ✅ | `Agent.run_event` + `Creature.inject_event`; restoration barrier |
| F Session/resume/topology | ✅ | per-graph registry (`partition.py`); merge/split/fork semantics |
| G Studio settings/service/tools | ✅ | `drive-settings.yaml`; 19-method service parity; `group_drive` |
| H Laboratory/multi-node | ✅ | node-targeted settings; home routing; one-writer audits. R1-16: stale-home *fencing* (`FencingRegistry`, §10.3) is DEFINED but NOT integrated into worker delivery claim/admission; graph-home movement is unsupported in v1 and the router refuses an unfenced move (`DriveHomeMovedError`) rather than route to a replacement home. Full fencing (issue/persist/validate tokens on the worker delivery path) is deferred. |
| I GoalPlugin + `/goal` | ✅ | `contribute_user_commands()` seam; built-in `builtins/plugins/goal/` + `terrarium/drive/goal.py` (relocated, §4.11) |
| J Settings/Drive UX/API/CLI/docs | ✅ | HTTP records API, `kt drive`, `/drives`, web + TUI + rich CLI, docs ×3 locales |
| K Verification | ✅ | light per operator directive: all tiers + gates; deep audit delegated to the plan-author reviewer |

Two extra workstreams outside the lettered phases:

- **#67 runtime gaps** — dispatcher `readiness()` evaluation + readiness-
  generation continuation; audited operator-grant elevation (§4.5, §4.6).
- **#68 resume hang** — the sidecar storage revision + shutdown-ordering
  fixes (§4.1, §5.1).

## 3. Where things live

```text
src/kohakuterrarium/terrarium/drive/     40 modules (all ≤600 lines)
  models / requests / errors / policy / wire            (A: vocabulary)
  repository / repository_base / repository_ops /
  repository_rows / memory / store / store_migration     (B: persistence)
  registration / registration_options / snapshot /
  config / acl                                           (C: registrations+ACL)
  manager / manager_ops / manager_readiness /
  manager_reconcile / delivery / lifecycle / sink        (D: runtime)
  runtime / prompt / injection / tools                   (E: engine glue + tools)
  partition / topology                                   (F: per-graph + merge/split)
  service / service_protocol / service_reads /
  wire_service / tools_group                             (G: service + privileged tool)
  multi_node / multi_node_ops / remote_ops               (H: distributed)
  migration                                              (J: legacy import)
  goal                                                   (I: GoalDriveRegistration)

studio/identity/drive_settings.py        settings owner (load/save/validate/apply)
studio/catalog/drive_registrations.py    discovery/catalog
studio/sessions/drives.py                record façade for routes
laboratory/adapters/studio_settings.py + terrarium_runtime_drive.py
api/routes/identity/settings.py (drives), api/routes/sessions_v2/drives.py,
api/routes/persistence/saved_drives.py (saved-viewer drives route)
cli/drive.py, kt config drive, builtins/user_commands/drives.py
builtins/cli_rich/dialogs/{drive_overlay,drive_overlay_render,drive_format,
settings_drives}.py + app_drive.py
builtins/tui/widgets/{drive_panel,drive_settings_pane}.py
terrarium/drive/goal.py                  GoalDriveRegistration + GoalSpec helpers
builtins/plugins/goal/plugin.py          GoalPlugin + the /goal BaseUserCommand
src/kohakuterrarium-frontend/            Settings→Drives tab + Drives panel +
                                         saved-viewer tab (stores/drives.js etc.)
docs/{en,zh-CN,zh-TW}/                   drive concept, programmatic guide, goal
                                         guide, configuration/http/cli reference
tests/unit/terrarium/drive/              30 test modules (not one-to-one with
                                         the 40 sources — some share a test file)
```

Core seams added (all additive): `TurnResult.correlation_id`,
`Agent.run_event()`, `Agent.has_pending_mid_turn_inputs`,
`SessionStore.register_companion_closer()`, `BasePlugin.
contribute_user_commands()`, user-command aggregation + live refresh
(`modules/user_command/aggregate.py`, `bootstrap/agent_init.py`),
`add_plugin` → prompt refresh, `TUISession.engine/drive_service` +
`/drives` slash intercept (`terrarium/engine_cli.py`).

## 4. Deviations from the plan (each deliberate, with reason)

### 4.1 Storage: sidecar file, not same-file (Phase-0 Q1 REVERSED)
Phase 0 chose "drive_* tables inside the `.kohakutr`". Under real load this
livelocked: KVault `save_state` retries and the Drive dispatcher's writes
starve each other on the single WAL writer — resume of a Drive-enabled
session hung past HTTP timeout (e2e 32d/32g), and persistent cold-resume ran
20–40 s. Session-backed repositories now live in a sidecar
`<name>.kohakutr.drives` (same 8-table schema, same transactional
guarantees; Drive-internal atomicity unaffected). Legacy same-file sessions
migrate one-way on open (atomic temp+rename, idempotent). Precedent:
`.kt-index.kvault`. Consequences: a session fork copies only the
`.kohakutr` → zero Drives by construction (design §6.8 default);
`store_fork`'s drive-table purge retained as a legacy belt; merge/split
capture uses the repo's own path. Evidence + dated addendum:
`phase0-findings.md` Question 1. Bounded repro went 53 s → 4 s; journey
passes in ~32 s.

### 4.2 Generic transition graph: +8 edges over the §3.3 diagram
`waiting/paused/blocked→cancelled`, `waiting/blocked→paused`,
`blocked→active`, `waiting/paused→blocked` (21 edges total). Reason: §8.6
requires records whose registration is unavailable to stay administratively
pausable/cancellable with NO registration policy loadable, §3.3's blocked row
allows actor unblock, and §6.2/§6.7 need runtime paths into blocked.
`completed/failed` still only from `active`; terminal reopen still requires
registration policy; `retired` only from terminals.

### 4.3 Module splits beyond the plan's file list
`requests.py` (from models), `snapshot.py` (from registration), `acl.py`
(instead of extending `policy.py`, which sits at 599/600), repository as
5 files, `manager_ops`/`manager_readiness` mixins, `service_protocol`/
`wire_service`, `partition.py` (per-graph registry), `multi_node_ops`/
`remote_ops`. All driven by the 600-line cap; every file has a paired test
module.

### 4.4 Model-level adjustments
- `DriveDelivery.readiness_generation` added (the §5.3 dedupe tuple requires
  it; the §3.5 illustrative dataclass omitted it).
- Delivery lease lives on `DriveAssignment` (§3.4 is where the design put
  lease fields; `claim_deliveries` takes the assignment's lease).
- `Readiness.re_arm: bool = False` added to the registration contract —
  `ready` alone cannot distinguish "deliver once" from "continue"; §4.4's
  "next readiness generation … according to enabled registration policy"
  needs the registration to signal it. Generic never re-arms.
- `list` → `list_drives` (builtin shadowing + repo naming convention).
- Timestamps: tz-aware datetimes in memory, ISO-8601 on the wire
  (session-layer convention).

### 4.5 Readiness continuation (design §4.4) was NOT in the lettered phases
Phase D shipped the seam but nothing evaluated `readiness()`; `/goal`
continuation initially required manual `update+wake`. Fixed in workstream
#67: the dispatcher evaluates `readiness()` on acknowledgement and in the
periodic scan; `re_arm` advances the generation after
`DriveRuntimeConfig.readiness_cooldown_s`; the generation map rebuilds from
persisted delivery rows on start/reconcile; a manual `wake_drive` after an
acknowledged generation mints a fresh generation (previously superseded by
its own dedupe key). Budget exhaustion stops continuation and never
completes.

### 4.6 Operator elevation is an explicit audited grant
`create_drive`/`assign_drive`/`approve_proposal` accept a trusted-caller
`operator: bool` that unions `OPERATOR_GRANTS` (CREATE_GRAPH, ASSIGN,
TRANSFER_OWNER, VERIFY_TERMINAL, ADMIN) into capabilities and writes an
`operator_grant` audit row. `/goal set`/`assign` use it; every other verb
runs as the plain user owner. `is_privileged` means creature privilege only.
(The first cut borrowed `is_privileged` as an operator lever — rejected.)

### 4.7 Verifier mode is per-registration; per-record policy lives inside it
The descriptor carries one `verifier_mode` for all of a registration's
records. `GoalDriveRegistration` uses `extension` and resolves the
per-Drive `completion_policy` inside `verify_terminal`; consequence: a
creature proposing completion of a `user_confirm` goal is rejected (not
queued) — only the user's `/goal complete` finalizes.

### 4.8 Topology simplifications (v1)
- Orphan split placement: no dedicated orphan scope object; the record lands
  in the surviving largest child as sole canonical owner but
  `status=BLOCKED`, `status_reason="split_orphaned: administrator action
  required"`, assignment orphaned — not deliverable until an actor
  intervenes (preserves §16 invariant 8's "explicit orphaned state").
- `promote_ephemeral` is implicit: the survivor's repository resolution
  (persistent store else memory) decides; no flag.
- `fork_drives=True` cloning raises a typed unsupported error (v1); the
  default fork carries zero Drives.
- Duplicate `drive_id` across merged sources is a hard integrity error.

### 4.9 Dependency-graph resolutions (no evasion)
- session/ never imports terrarium: `SessionStore` has only a generic
  `register_companion_closer` hook; `drive/store.py` owns attach.
- Built-in `/drives` command and the TUI panel never import
  `terrarium.service`: the dispatch/runner injects a ready
  `LocalTerrariumService` (`UserCommandContext.extra["service"]`,
  `TUISession.drive_service`).
- Two allowlist entries only: (a) the PRE-EXISTING `lab_client` test-seam
  entry re-keyed from brittle line-number to file+function+target matching;
  (b) `builtins/tui/app.py action_open_drives` lazy `DriveScreen` import —
  tracer-visible, documented, required because importing `terrarium.drive.
  models` at tui-module scope re-triggers the pre-existing
  `terrarium/__init__ → builtins.outputs → tui.output` partial-init cycle.
  The real fix (lazy-import `tui.output` in `builtins/outputs/__init__`) is
  a follow-up (§6).

### 4.10 Service/UX scope decisions
- Remote/MultiNode `reconfigure_drive_runtime` = typed
  `CrossNodeDriveNotSupportedError`; worker reconfiguration is the
  node-targeted `studio.settings` apply path (design §8.6), because concrete
  registration instances are not wire-serializable.
- Cross-node ASSIGNMENT (home on node A, assignee on B) = typed unsupported
  (v1 single-writer prerequisite, §10.1); same-node full parity.
- `kt drive` is deliberately the smaller 7-verb set; propose/approve/
  unassign/owner are HTTP + interactive `/drives` surfaces.
- `test_api_studio` Drive fattening reverted (enabling Drives there leaks
  `DriveRuntimePromptPlugin` into a pre-existing plugins assertion);
  administration coverage lives in the `test_api_terrarium` journey + the
  integration lifecycle instead.
- Frontend "reject proposal" maps to `transition(blocked)`: a dedicated
  reject route would be dead code until any two-party/verifier kind ships.

### 4.11 Goal ships as a built-in, not an out-of-tree package (2026-07-12)

The original build shipped Goal as an out-of-tree reference example
package under `examples/plugins/`. Per user decision it was relocated
in-tree: "optional" means optional **per agent** (disabled by default,
enableable in the plugin management panels), exactly like the existing
built-in plugins (sandbox / budget / permgate / compact) — NOT
out-of-tree.

- `GoalDriveRegistration` + the GoalSpec helpers now live in
  `terrarium/drive/goal.py`, a builtin registration beside `generic`
  (the design's "no /goal-specific field in the core generic model"
  still holds — this is a registration beside generic, not a model
  change). It is surfaced in both catalog seams
  (`studio/catalog/builtins.py` terrarium-free listing +
  `studio/catalog/drive_registrations.py::builtin_descriptors` /
  `instantiate_registration`) so Drive settings lists it
  available-but-disabled and can enable it.
- `GoalPlugin` + its `/goal` command moved to their own subpackage
  `builtins/plugins/goal/` (`plugin.py` + `__init__.py`, mirroring the
  single-file-per-plugin sandbox/budget/permgate layout so `plugins/`
  stays uncluttered) and registered in `builtins/plugin_catalog.py`
  (module `...builtins.plugins.goal.plugin`), so every agent's plugin
  panel lists it disabled-by-default. `/goal` **remains plugin-contributed**
  via `contribute_user_commands()` — it is NOT in the built-in command
  registry (the M3 exit criterion stands).
- The two toggles stay independent: plugin enablement is a plugin-panel
  concern, registration enablement a Drive-settings concern.
- The old example package under `examples/plugins/` is deleted; no
  duplicate `/goal` provider remains (the collision rules make a leftover
  copy a hard error).

## 5. Bugs found and fixed during the build (all with fail-first tests)

### 5.1 In new Drive code
1. `transition()` accepted COMPLETED/FAILED/RETIRED directly, bypassing the
   §4.2 verifier pipeline → guarded (`drive/manager.py`).
2. Reconcile tasks cancelled-but-not-awaited raced the store's companion
   closer → hundreds of `RuntimeError: cannot schedule new futures after
   shutdown` at teardown → cancel+await drain (`drive/runtime.py`).
3. Dispatcher round treated a closed repository as a round failure and
   `stop()` crashed releasing claims → closed repo is a clean quiesce
   signal; `_release_claims` guarded (`drive/delivery.py`);
   `DriveRepositoryClosedError` added as the typed defensive layer
   (`drive/store.py`).
4. `partition._schedule_stop` fire-and-forget + `stop_all` cancelling
   scheduled stops let a dispatcher outlive its repo on graph drop →
   awaited `detach_and_stop` on the collapse path (`drive/partition.py`,
   `topology.py`).
5. Manual `wake_drive` after an acknowledged delivery was superseded by its
   own logical-dedupe key → fresh generation minted (§4.5).
6. The sidecar/livelock resume hang itself (§4.1) — the headline bug.
7. Frontend: pushing UI filters to the server would have corrupted overview
   counts and pruned records on reconcile → full fetch + client-side filter;
   `/progress` response (a progress row) was merged into record state →
   refetch instead; raw-JSON options editor clobbered the cursor every
   keystroke; a stale apply-result banner survived a new save
   (`stores/drives.js`, settings components).
8. TUI: `DuplicateIds` crash on rapid detail reload (async unmount race) →
   awaited removal + exclusive worker; Textual markup injection from
   user-controlled titles → escaped (`tui/widgets/drive_panel.py`).
9. Rich overlay `g` double-toggled scope in list mode → removed.
10. Test-infra: two "flaky" continuation tests were collateral of bug 3 (a
    leaked spinning dispatcher perturbing the suite) — proven by two
    consecutive 12k-run greens after the fix; a sync-mirror regression test
    asserted on a shared logger and caught other tests' records → scoped to
    its unique session id.

### 5.2 Pre-existing bugs fixed on the way (repo-wide wins)
11. `session/sync.py` `store.meta.setdefault("on_node", …)` hit the
    installed kohakuvault `MetaProxy.setdefault` `bytes(str)` TypeError —
    the long-standing "session-sync mirror: append failed" (#127/#137);
    membership-check + plain assignment; swept src/ for other proxy
    `setdefault(str)` callers (none).
12. `studio/persistence/session_index/store.py` called `.close()` on a
    kohakuvault `TextVault` that has no `close()` — warning noise on every
    teardown → per-table release via the actual API.
13. `remote_service.py` `_req_turn_mutation` logged via a `logger` name that
    was never imported (latent NameError).

## 6. Deferred / follow-ups for the reviewer

- **Dedicated reject-proposal route** once any two_party/extension kind
  needs a pending-reject flow (frontend stopgap: `transition(blocked)`).
- **Unread/error Drive badge while the panel is closed** (rich CLI + TUI):
  live-refresh-while-open shipped; the app-level watcher did not.
- **`builtins/outputs/__init__` lazy `tui.output` import** to dissolve the
  pre-existing partial-init cycle behind allowlist entry §4.9(b).
- ~~Stable creature identity across resume~~ **RESOLVED in round 1 (R1-43)**:
  deterministic audited assignee remap on resume; ambiguity → explicit
  orphaned/blocked. (Entry retained struck-through so old readers see the
  supersession.)
- **Cross-node assignment + home failover** (design §17 deferred; typed
  unsupported today — R1-16 hardened this to a full disallow of any
  unfenced home movement, including while the old worker is connected;
  `FencingRegistry` remains unintegrated until the worker delivery-claim
  path grows token validation).
- ~~Registration `options` not injected~~ **RESOLVED in round 1/2 (R1-17)**:
  options are schema-validated, injected via `configure(effective)`,
  rejected when declared-but-unconsumable, and folded into the running
  runtime revision (R1-29 adds implementation identity to that hash).
- **Line-cap hotspots** at 999/1000: `terrarium/engine.py`,
  `session/store.py`, `terrarium/multi_node_service.py` — any future edit
  needs an extraction first.
- The e2e tier is not in CI (repo policy); the 6 required files were run
  locally and are green — rerun them before shipping.

## 7. How to re-verify

```bash
pytest tests/unit/ -q
pytest tests/integration/ -q
pytest tests/e2e/test_prog_terrarium.py tests/e2e/test_api_terrarium.py \
       tests/e2e/test_api_studio.py tests/e2e/test_api_settings.py \
       tests/e2e/test_multinode_journey.py tests/e2e/test_multinode_real.py -q
black --check src/ tests/ && ruff check src/ tests/
cd src/kohakuterrarium-frontend && npm run test -- --run && npm run build
```

Expected results are recorded in §1 (kept current per repair round); the
inline counts previously embedded here drifted across rounds and were
removed.
