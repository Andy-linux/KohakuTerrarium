# Drive runtime resource — implementation plan

> **Canonical design:** [`design.md`](./design.md). This file sequences that
> design; it does not redefine it.
>
> **Status:** planning only; no source implementation has started.
>
> **Baseline inspected:** `f3ad97e4` on 2026-07-11.
>
> **Research background:** [`goal-mode-study.md`](./goal-mode-study.md); its
> `GoalRunner` recommendation is superseded by the canonical design.

## 1. Delivery objective

Ship Drive as an optional Terrarium runtime resource with:

1. typed generic records and deterministic lifecycle rules;
2. a transactional persistent repository and durable outbox;
3. Terrarium-owned assignment/readiness/recovery/delivery;
4. ordinary `TriggerEvent` ingress to creatures;
5. public engine and `TerrariumService` APIs;
6. explicit `Terrarium(..., drive_config=, drive_registrations=, drive_store=)`
   construction and forwarding through all convenience factories;
7. Studio-owned local/node settings and package registration discovery, with
   explicit enable/disable state and prompt composition from enabled
   registrations;
8. generic Drive tools plus bounded Drive prompt contribution injected only into
   creatures hosted by a Drive-enabled Terrarium, with owner-aware authorization;
9. session/resume/merge/split/no-session behavior with no recipe schema changes
   or Drive seeds;
10. local/remote/multi-node parity across the actual
    user -> Studio -> [Laboratory] -> Terrarium -> creature hierarchy;
11. an optional GoalPlugin that contributes `/goal` as a user command over Drive;
12. first-class Settings, Drive status/admin, web, TUI, rich/plain CLI,
    Studio/API, documentation, and migration support.

No phase may add Drive to `AgentConfig` or make Terrarium call an LLM.

---

# 2. Scope and release slicing

## 2.1 Recommended slices

| Slice | Phases | Result |
|---|---|---|
| **M0 — review gate** | 0 | Design approved; contracts and deferred questions locked. |
| **M1 — local generic Drive MVP** | A–E | Domain/storage/manager, explicit Terrarium args, local delivery, enabled-registration prompt/tool injection, tests. |
| **M2 — managed/runtime complete** | F–H | Session/resume/topology, Studio Settings + registration discovery, service APIs, all local construction paths, Laboratory/node propagation. |
| **M3 — product UX slice** | I–J | optional GoalPlugin + `/goal`, Settings UI, web Drive panel, TUI panel, rich/plain CLI, HTTP/Studio, migration and docs. |
| **M4 — ship audit** | K | Full tier verification, failure audit, hierarchy/compatibility audit, release notes. |

M1 is the smallest useful framework slice. It deliberately excludes `/goal` UI,
remote nodes, and rich Studio surfaces while proving the architectural contract.

## 2.2 Explicit non-goals for the first implementation

- multiple simultaneous assignees for one Drive;
- Terrarium-side LLM evaluation;
- exactly-once side effects;
- arbitrary model-generated Drive kind code;
- permanent-home failover consensus across nodes;
- recurring/cron Drive semantics beyond a custom registration policy;
- automatic cloning of Drives on conversation branch;
- changing standalone `Agent.build()` or Agent configuration.

---

# 3. Dependency graph

```text
0  Review + hierarchy/contract lock
│
├── A  Domain model, errors, wire-safe DTOs
│   ├── B  Repository + transaction + outbox
│   │   ├── C  Drive registration protocol + ACL/transition pipeline
│   │   │   └── D  DriveManager scheduler, retry, recovery, dead letter
│   │   │       ├── E  Explicit Terrarium args + local engine/creature ingress
│   │   │       │   ├── F  Session/resume/topology merge-split (recipes untouched)
│   │   │       │   ├── G  Studio Settings/catalog + service/tools/prompt
│   │   │       │   │   └── H  Laboratory/node propagation + canonical routing
│   │   │       │   └── I  Optional GoalPlugin + user-command contribution
│   │   │       │       └── J  Settings/Drive UX + API/CLI/docs/migration
│   │   │       └──────────── K  Full audit and release verification
│   └───────────────────────── K
└───────────────────────────── K
```

Parallelism after interfaces stabilize:

- B repository and C pure policy work can proceed in parallel after A.
- F topology/session and G Studio-settings/service work can proceed in parallel
  after E and the registration DTOs freeze.
- I GoalPlugin work can begin after G local service/tool APIs and the `goal`
  registration contract settle; it need not wait for H multi-node.
- J web/TUI/CLI/docs can begin against frozen Settings and Drive API schemas while
  H finishes.

---

# 4. Locked engineering rules

These are implementation constraints, not suggestions:

1. `design.md` is authoritative. A code change that needs a semantic change must
   update/re-review design first.
2. Drive lives under `terrarium/`, with small modules; keep each source file
   below 600 lines where practical and never above the 1000-line hard cap.
3. No imports inside functions except documented optional/lazy dependency cases.
4. Modern Python 3.10+ hints only (`list`, `dict`, `X | None`).
5. No `print()` in library code; use project structured logging.
6. Do not call private `Agent._process_event()` from Terrarium.
7. Do not use ordinary fail-open Agent plugin callbacks as required Drive
   validators/verifiers.
8. Every canonical write is CAS/idempotency checked and atomic with audit/outbox.
9. Session event caching is not the Drive transaction mechanism.
10. Physical delivery is at-least-once; tests must cover duplicate and stale
    delivery paths.
11. Existing recipes and zero-Drive engines must remain behaviorally unchanged;
    no Drive field or seed behavior is added to `TerrariumConfig`/recipes.
12. Every local service method added must have Remote and MultiNode disposition:
    implemented, routed, or explicit typed unsupported—not accidental omission.
13. Tests follow `tests/README.md`: per-source-file unit tests; fatten existing
    integration/e2e workflows rather than multiplying test functions.
14. For every bug found during audit, add a failing regression assertion before
    fixing it, then rerun the affected tiers.
15. Tool registration is not authorization. Creatures in a Drive-enabled
    Terrarium receive the self-service tools; DriveManager enforces
    owner/assignee/scope/registration rules.
16. Terrarium takes explicit Drive runtime arguments and never reads Studio or
    `~/.kohakuterrarium`; Studio-managed entry points resolve and pass them.
17. Installed Drive registrations are inert until enabled. Prompt prose is
    derived only from the enabled registry snapshot through
    `get_prompt_content(PluginContext)` and bounded full prompt refresh.
18. `/goal` is contributed by an optional GoalPlugin as a `BaseUserCommand`, not
    added to the built-in main package command registry.
19. Laboratory transports node-targeted Studio settings/runtime calls to the
    worker Terrarium; the host coordination engine is never treated as an agent
    runtime.
20. Settings UX and concrete Drive status/admin UX are distinct release
    requirements across web, TUI, rich CLI, and plain CLI.

---

# 5. Target package layout

> **Layout amendment (2026-07-11, user directive):** Drive modules live in a
> dedicated subpackage `src/kohakuterrarium/terrarium/drive/` with the
> `drive_` prefix dropped (`drive/models.py`, `drive/policy.py`,
> `drive/repository.py`, …); unit tests live under
> `tests/unit/terrarium/drive/` and keep `test_drive_*.py` filenames. Read
> the flat `terrarium/drive_*.py` paths below accordingly. Renames:
> `tools_drive.py` → `drive/tools.py`, `tools_group_drive.py` →
> `drive/tools_group.py`, `multi_node_drives.py` → `drive/multi_node.py`,
> `drive_migration.py` → `drive/migration.py`.

The exact split may refine during implementation, but responsibilities should
land approximately here:

```text
src/kohakuterrarium/terrarium/
├── drive_models.py          # immutable records/enums/requests/queries
├── drive_errors.py          # typed errors
├── drive_config.py          # explicit runtime/retry/retention constructor DTOs
├── drive_registration.py    # registration protocol + immutable registry snapshot
├── drive_repository.py      # protocols + in-memory repository
├── drive_store.py           # SQLite/session-backed repository + transactions
├── drive_policy.py          # generic transition/readiness/ACL pure functions
├── drive_delivery.py        # scheduler, retry, leases, stale checks
├── drive_manager.py         # orchestration façade; no model semantics
├── drive_lifecycle.py       # creature start/stop/remove reconciliation
├── drive_topology.py        # graph merge/split/move rules
├── drive_wire.py            # serializable pack/unpack DTO helpers
├── drive_prompt.py          # prompt from generic + enabled registration snapshot
├── drive_injection.py       # idempotent tools/prompt install and refresh
├── tools_drive.py           # self-service tools for Drive-enabled Terrariums
└── tools_group_drive.py     # privileged Drive administration tool

src/kohakuterrarium/studio/
├── catalog/drive_registrations.py  # installed/builtin registration inventory
└── identity/drive_settings.py      # canonical local/node settings + resolver

optional Goal package (preferably kt-biome)
├── drive/goal.py             # GoalDriveRegistration
├── plugins/goal.py           # GoalPlugin + current-context prompt contribution
└── user_commands/goal.py     # plugin-contributed BaseUserCommand
```

Do not create one huge `drive.py`. The file-size guard and clean import graph are
part of the design.

---

# 6. Phase plan

## Phase 0 — Design review and prerequisite spike

**Goal:** approve semantics and prove the storage/event seams before production
code.

### Work

- [ ] Review and approve `design.md` state machine, graph split policy,
  persistence modes, delivery guarantees, owner/assignee ACL defaults, explicit
  Terrarium constructor surface, Studio/Laboratory settings propagation,
  registration enable/disable semantics, prompt injection, UI requirements, and
  multi-node limits.
- [ ] Lock the hierarchy contract:
  `user -> Studio -> [Laboratory] -> Terrarium -> creature`; Terrarium never
  imports Studio or reads managed settings, and recipes remain graph-only.
- [ ] Decide whether `GoalDriveRegistration` ships in framework or `kt-biome`;
  lock that `/goal` itself is supplied by optional GoalPlugin either way, and
  keep generic Drive APIs independent.
- [ ] Spike the installed KohakuVault transaction surface. Current inspected
  `KVault` wrapper exposes per-table operations but no obvious public
  cross-table transaction API. Choose one:
  1. extend KohakuVault with a supported transaction primitive; or
  2. add a small `sqlite3` repository against dedicated Drive tables in the same
     `.kohakutr` file, coordinated with `SessionStore` ownership/locks.
- [ ] Prototype one atomic test: Drive revision update + audit row + outbox row,
  then inject a crash between logical stages and prove all-or-nothing recovery.
- [ ] Confirm public turn-settlement observation available to DriveManager. If
  `AgentEventStream` lacks a correlation hook, specify the smallest additive
  `Creature.inject_event()`/settlement callback contract.
- [ ] Confirm restoration barrier placement across fresh add, recipe apply,
  standalone-agent resume, and terrarium resume; verify recipe application only
  consumes the already-configured engine.
- [ ] Audit and enumerate every engine construction path that must forward
  explicit Drive args: direct constructor, `from_recipe`, `resume`,
  `with_creature`, Studio-owned engine, API singleton, per-user EnginePool,
  `kt run`/CLI/TUI, compose private engine, and Laboratory worker boot.
- [ ] Prove the v1 live-reconfiguration boundary against real Agent bookkeeping:
  target live registration enable + prompt refresh; allow disable/runtime-off to
  return `restart_required` until symmetric tool removal, in-flight fencing, and
  active-record handling are proven.

### Files

| File | Change | Est. LoC |
|---|---|---:|
| `plans/goal/design.md` | Review corrections only | docs |
| `plans/goal/impl-plan.md` | Lock spike result and chosen repository | docs |
| throwaway `temp/` spike | Not committed | n/a |

### Exit criteria

- Repository strategy is written and reviewed.
- Constructor/settings/registration DTOs, including in-process
  `DriveRuntimeSpec` versus serializable Laboratory settings DTOs, and scope are
  written and reviewed.
- No unresolved question changes public semantics for M1.
- A transaction/crash spike demonstrates feasible all-or-nothing behavior.
- Public event-ingress and turn-settlement seam is specified.
- Engine-construction propagation matrix is complete and recipes are explicitly
  excluded from runtime configuration.

**Estimate:** 2–4 engineering days plus review time.

---

## Phase A — Domain model, errors, and pure state machine

**Depends on:** Phase 0.

**Goal:** establish the closed, testable vocabulary before runtime integration.

### Primary files

| File | Change | Est. LoC |
|---|---|---:|
| `src/kohakuterrarium/terrarium/drive_models.py` | `DriveStatus`, `ActorRef`, owner/owner-scope fields, `DriveRecord`, `DriveAssignment`, `DriveDelivery`, progress/audit/proposal/query/request DTOs | 380–540 |
| `src/kohakuterrarium/terrarium/drive_errors.py` | typed `KTError` subclasses | 80–130 |
| `src/kohakuterrarium/terrarium/drive_policy.py` | pure generic transition, deliverability, split-selection, retry classification helpers | 300–450 |
| `src/kohakuterrarium/terrarium/drive_wire.py` | primitive dict pack/unpack with schema versions | 180–260 |
| `src/kohakuterrarium/terrarium/__init__.py` | public type exports only after stable | +20–40 |
| `tests/unit/terrarium/test_drive_models.py` | validation, immutability, serialization | 350–500 |
| `tests/unit/terrarium/test_drive_policy.py` | every legal/illegal transition and deterministic ordering | 450–650 |
| `tests/unit/terrarium/test_drive_wire.py` | exact round trips, unknown versions, malformed payloads | 250–350 |

### Required behavior

- [ ] Immutable records with JSON/msgpack-safe fields.
- [ ] Opaque IDs and kind names; no domain-semantic parsing in core beyond
  resolving an enabled registration.
- [ ] Revision and lifecycle epoch invariants.
- [ ] Generic state transition table exactly matching design.
- [ ] Deliverability and readiness are distinct.
- [ ] Terminal reopen rejected by default.
- [ ] Assignment state constraints and one-assignee invariant.
- [ ] Ownership is distinct from assignment; transfer is explicit and audited.
- [ ] Default creature-owned creation normalization and foreign-owned assignee
  restrictions.
- [ ] Stable deterministic scheduler sort key.
- [ ] Default graph split selection helpers.
- [ ] Typed errors with clear messages and preserved causes.
- [ ] Wire schema version included in every cross-process record.

### Negative tests that matter most

- stale/missing revision;
- terminal-to-active without an allowed policy;
- assignment to a creature outside scope;
- assignee attempting owner-only update/cancel/reassign/retire;
- non-privileged creature taking ownership of or creating a foreign/graph Drive;
- empty IDs/kinds, invalid times, negative attempts;
- a delivery whose assignment/revision/epoch disagree;
- two equal scheduler items producing nondeterministic order;
- deserialization accepting unknown fields that overwrite framework identity.

### Exit criteria

- Pure unit suite covers every transition edge and rejection.
- No module imports `Agent`, LLM providers, Controller, or plugin manager.
- Wire DTOs round-trip on supported Python versions.

**Estimate:** 4–6 days.

---

## Phase B — Transactional repository, audit, idempotency, and outbox

**Depends on:** A and the Phase 0 storage decision.

**Goal:** provide the authoritative source of truth before adding dispatch.

### Primary files

| File | Change | Est. LoC |
|---|---|---:|
| `src/kohakuterrarium/terrarium/drive_repository.py` | `DriveRepository`/transaction protocols and `MemoryDriveRepository` | 400–550 |
| `src/kohakuterrarium/terrarium/drive_store.py` | persistent tables, transactions, CAS, claims, migrations, retention | 500–750 split if needed |
| `src/kohakuterrarium/session/store.py` | expose/open Drive repository safely; lifecycle/close integration | +60–140 |
| `src/kohakuterrarium/session/store_lock.py` | only if writer-lock coordination needs additive support | +20–80 |
| `src/kohakuterrarium/session/version.py` | session format migration/version bump if tables require it | +5–20 |
| `tests/unit/terrarium/test_drive_repository.py` | memory protocol behavior | 450–600 |
| `tests/unit/terrarium/test_drive_store.py` | persistent transactions/crash/reopen/concurrency | 600–900 split by source file if needed |
| `tests/unit/session/test_store.py` or existing matching store test | attach/close/migration behavior | +80–180 |

### Required transaction operations

- [ ] create Drive + assignment + audit + first outbox row;
- [ ] CAS update with revision increment;
- [ ] atomic reassign + old-delivery supersession + new outbox;
- [ ] transition + terminal evidence + audit;
- [ ] idempotency key insert/read/conflict;
- [ ] progress append without accidental Drive revision change;
- [ ] claim delivery rows with lease owner/expiry;
- [ ] mark admitted/acknowledged/retry/dead-letter;
- [ ] query current Drives by graph, creature, status, kind, and assignee;
- [ ] retention/retirement without deleting live references;
- [ ] writer ownership and clean close/reopen.

### Persistence modes

- `MemoryDriveRepository` for no-session engines.
- Session-backed repository for autosession/attached `SessionStore`.
- Explicit graph-scoped repository provider/factory for `drive_store=`; a
  single-graph bound store is accepted only where the engine use is explicitly
  constrained to that graph.
- API result exposes `persistent` versus `ephemeral`.

### Crash and concurrency tests

- kill/raise after materialized-row mutation but before outbox: rollback all;
- kill/raise after outbox construction but before commit: rollback all;
- two tasks update same revision: exactly one succeeds;
- same idempotency key/same operation: same result, one audit row;
- same key/different operation: typed conflict;
- expired claim can be reclaimed; unexpired claim cannot;
- reopening restores revisions, delivery attempts, and audit order;
- old session files without Drive tables open and migrate cleanly.

### Exit criteria

- No code path can commit canonical state without its audit/outbox row.
- Persistent tests pass across close/reopen and simulated crash.
- Repository owns no asyncio scheduler and imports no creature/Agent code.

**Estimate:** 8–12 days. This is the highest-risk phase.

---

## Phase C — Drive registration protocol, discovery, ACL, and fail-closed pipeline

**Depends on:** A; may run alongside B after interfaces freeze.

**Goal:** create deterministic runtime extensibility, explicit discovery versus
enablement, and bounded prompt contribution without abusing ordinary Agent
plugins.

### Primary files

| File | Change | Est. LoC |
|---|---|---:|
| `src/kohakuterrarium/terrarium/drive_registration.py` | `DriveRegistration` role protocols, descriptor, immutable enabled-registry snapshot, generic registration, collision/version validation | 450–650 |
| `src/kohakuterrarium/terrarium/drive_config.py` | `DriveRuntimeConfig`, `DriveRuntimeSpec`, retry/retention/payload DTOs and validation; no recipe imports | 260–380 |
| `src/kohakuterrarium/terrarium/drive_policy.py` | actor capability and registration transition integration | +140–240 |
| `src/kohakuterrarium/packages/slots.py`, `walk.py`, `manifest.py`, `__init__.py` | new `drive_registrations:` slot, scanner/resolver/public exports, package validation; update valid-extension inventory/docs | +180–320 across files |
| `src/kohakuterrarium/studio/catalog/drive_registrations.py` | aggregate builtin + installed descriptors, target-node-ready DTO shape | 180–280 |
| `src/kohakuterrarium/studio/catalog/builtins.py` | include builtin generic registration in catalog | +30–80 |
| `src/kohakuterrarium/api/routes/catalog/extensions.py` | add `drive-registration` extension kind/read fields | +30–80 |
| `src/kohakuterrarium/cli/extension.py` | display registrations with package extension inventory | +20–60 |
| `tests/unit/terrarium/test_drive_registration.py` | collision, snapshot, enable set, roles, failure policy | 550–750 |
| matching package/catalog unit tests | manifest discovery, duplicate names/kinds, missing module/class | +300–500 across source-paired tests |
| `tests/integration/test_packages.py` | fatten install/list/resolve workflow with one Drive registration | +120–220 |

### Required behavior

- [ ] Built-in `generic` registration exists but low-level Terrarium receives it
  only through explicit registration args/default helper.
- [ ] Registry keyed by stable registration name; one enabled registration owns a
  Drive kind/schema version at a time.
- [ ] Installed package descriptor discovery does not imply enablement or import
  implementation code; modules/classes instantiate only for enabled resolution or
  explicit validate/apply.
- [ ] Duplicate names fail loudly; duplicate kind claims surface a catalog
  conflict and cannot coexist in the enabled registry. Errors include package
  provenance.
- [ ] Registration descriptor includes source package, resolvable import target,
  schema, option schema, role set, compatibility, and bounded prompt metadata.
- [ ] Programmatic callers can pass concrete registration instances with no
  package or settings file.
- [ ] ACL calculation takes actor, owner, assignee, scope, operation, and enabled
  registration policy; it does not infer authority from tool presence.
- [ ] Non-privileged creature has `create_self` and `update_owned` by default only
  in a Drive-enabled Terrarium.
- [ ] Foreign-owned assignee has report/propose-only defaults.
- [ ] Required loader/schema/ACL/transition/verifier stages fail closed.
- [ ] Optional prompt/presentation decorators and observers fail open with logs.
- [ ] Registration receives immutable snapshots and no repository/dispatcher/LLM
  or Agent handles.
- [ ] Timeouts and prompt/payload output-size limits are enforced.
- [ ] Missing, disabled, or incompatible registration produces a derived
  availability condition (not a new DriveStatus/revision mutation), blocks
  affected semantics explicitly, and preserves records.

### Exit criteria

- A required verifier exception leaves Drive unchanged and creates an audit of
  rejection/failure, not a terminal status.
- An optional prompt/presentation exception still yields the prior safe output.
- Package availability and runtime enablement are separate in every DTO/test.
- Registry snapshots are immutable, collision-checked, and isolated in tests.
- `terrarium/config.py` and `terrarium/recipe.py` have no Drive changes.

**Estimate:** 7–10 days.

---

## Phase D — DriveManager scheduler, outbox dispatcher, retry, and recovery

**Depends on:** B and C.

**Goal:** implement mechanical runtime coordination independent of engine
lifecycle wiring.

### Primary files

| File | Change | Est. LoC |
|---|---|---:|
| `src/kohakuterrarium/terrarium/drive_manager.py` | public orchestration façade and mutation pipeline | 500–700 split if needed |
| `src/kohakuterrarium/terrarium/drive_delivery.py` | claim loop, fairness, stale checks, backoff, acknowledgement, dead-letter | 500–750 split if needed |
| `src/kohakuterrarium/terrarium/drive_lifecycle.py` | reconciliation inputs and recovery classification | 250–400 |
| `tests/unit/terrarium/test_drive_manager.py` | mutation and readiness behavior | 600–850 |
| `tests/unit/terrarium/test_drive_delivery.py` | delivery races, retry, fairness, backpressure | 700–1000 split if source split |
| `tests/unit/terrarium/test_drive_lifecycle.py` | stop/restart/removal/reassign classification | 350–500 |

### Manager API implemented here

- create/get/list/update;
- assign/unassign/reassign and explicit ownership transfer;
- calculate per-actor `allowed_actions` for API/UI DTOs;
- activate/pause/resume/wake/wait/block/cancel/retire;
- report progress;
- propose and approve terminal transition;
- list/replay delivery/dead-letter;
- reconcile one creature/graph/all.

### Dispatcher behavior

- [ ] one task per manager/repository owner, idempotent start/stop;
- [ ] no polling hot loop—outbox wake plus bounded periodic lease/retry scan;
- [ ] deterministic scheduler ordering from design;
- [ ] one Drive admission per assignee at a time;
- [ ] per-creature/per-graph pending and active limits;
- [ ] `max_consecutive_drive_turns` fairness accounting;
- [ ] exponential backoff + jitter with injectable clock/random in unit tests;
- [ ] stopped/unavailable is deferred, not counted as a failure;
- [ ] admitted-but-unacknowledged becomes recovery on lease/process loss;
- [ ] stale revision/epoch/assignment supersedes before ingress;
- [ ] dead-letter after configured attempts and default Drive blocking;
- [ ] clean shutdown stops claims and releases leases.

### Exit criteria

- Manager can run entirely against a fake public delivery sink and real
  repository; no Agent imports needed in repository/policy layers.
- Deterministic tests prove fairness, no silent drop, and recovery semantics.
- Metrics/logs expose claim, retry, stale, admitted, ack, and dead-letter counts.

**Estimate:** 8–11 days.

---

## Phase E — Explicit Terrarium construction and public creature event ingress

**Depends on:** D.

**Goal:** connect DriveManager to real creatures without private Agent calls,
without changing the Agent component model, and without implicit Studio/global
configuration.

### Primary files

| File | Change | Est. LoC |
|---|---|---:|
| `src/kohakuterrarium/terrarium/creature_host.py` | public `inject_event()` and correlated turn-settlement result/hook | +100–180 |
| `src/kohakuterrarium/core/agent.py` | only additive public event contract/correlation if required | +40–100 |
| `src/kohakuterrarium/core/agent_handlers.py` | preserve delivery correlation through turn finalization | +40–120 |
| `src/kohakuterrarium/core/turn.py` | optional correlation metadata on `TurnResult`/events | +20–60 |
| `src/kohakuterrarium/terrarium/engine.py` | accept explicit Drive args, construct/own manager, façade/reconfigure methods, shutdown | +280–440; move helpers out to stay under cap |
| `src/kohakuterrarium/terrarium/drive_prompt.py` | prompt contributor from generic guidance + immutable enabled-registration snapshot | 180–280 |
| `src/kohakuterrarium/terrarium/drive_injection.py` | idempotent enabled-runtime tool + prompt-plugin injection/refresh | 220–360 |
| `src/kohakuterrarium/core/agent_extensions.py` | ensure runtime plugin changes refresh prompt and user-command contributions; add safe tool removal only if live disable needs it | +80–200 |
| `src/kohakuterrarium/terrarium/events.py` | Drive structural and registry-reconfiguration `EventKind`s | +35–90 |
| `src/kohakuterrarium/terrarium/channels.py` | register Drive service/handle in environment if used by tools | +20–50 |
| `tests/unit/terrarium/test_creature_host.py` | public event ingress and stopped rejection | +100–180 |
| `tests/unit/terrarium/test_engine.py` and matching source tests | explicit args, manager lifecycle/events/zero-Drive behavior | +260–420 |
| `tests/unit/terrarium/test_drive_injection.py` | enabled-only tools, privileged tool, idempotency, registry refresh/restart-required | 450–650 |
| `tests/unit/terrarium/test_drive_prompt.py` | bounded deterministic enabled-registration prose, no record dump | 300–450 |
| matching core extension/tool-registry unit tests | runtime prompt/command/tool refresh semantics | +150–300 |
| `tests/integration/test_core.py` | fatten workflow with one correlated custom event | +60–100 |
| `tests/integration/test_terrarium.py` | explicit config/register -> deliver -> stop/start -> recover; recipe unchanged | +240–380 |
| `tests/e2e/test_prog_terrarium.py` | fatten programmatic journey with explicit local Drive args | +100–180 |

### Public ingress contract

Preferred shape:

```python
result = await creature.inject_event(
    event,
    correlation_id=delivery.delivery_id,
    timeout=None,
    raise_on_error=False,
)
```

The exact return may be `TurnResult` or a small admission object plus settlement
callback, but it must distinguish:

- rejected because stopped;
- buffered/admitted;
- settled ok/error/timeout/interrupted;
- correlation/delivery ID;
- no private method dependency.

### Restoration-ready hook

Add a runtime-only readiness state/callback on `Creature` or engine bookkeeping:

```text
added -> restoring -> started -> startup_settled -> restoration_ready
```

DriveManager only reconciles at `restoration_ready`. Do not expose this as an
Agent cognitive state.

### Engine integration

- [ ] `Terrarium.__init__(drive_config=None, drive_registrations=(),
  drive_store=None)` is the low-level contract; `drive_store` is a graph-scoped
  repository factory/provider or an explicitly bound single-graph store, never
  one mutable repository blindly shared by disconnected graphs. No manager/
  background task/tool/prompt exists when configuration is absent/disabled, and
  an enabled runtime
  with an empty registration set fails validation rather than silently loading
  packages/defaults.
- [ ] constructor validation normalizes registration instances and rejects
  collisions/options before a creature starts.
- [ ] Terrarium imports no Studio settings/catalog modules, does not call
  `config_dir()`, and does not scan installed packages.
- [ ] graph environment receives a public Drive service handle only when enabled.
- [ ] every creature created/adopted by a Drive-enabled Terrarium receives
  `drive_create`, `drive_status`, `drive_update`, `drive_report`, and
  `drive_transition`; privileged creatures additionally receive `group_drive`.
- [ ] injection uses full bookkeeping, is idempotent, and also runs on
  resume/adoption/elevation.
- [ ] bounded prompt contribution contains generic guidance plus pre-normalized
  enabled-registration contributions only, in stable order and under byte
  budgets; registration implementation code is not rerun on every prompt build.
- [ ] standalone Agents and Drive-disabled Terrariums receive no implicit Drive
  tools/prompt.
- [ ] public `reconfigure_drives(...)` atomically validates/swaps state and returns
  `applied_live`, `restart_required`, or `rejected`; no stale executable surface
  is mislabeled as live-applied.
- [ ] disabling/unavailable registration preserves existing records and blocks
  their semantic delivery/mutation fail-closed.
- [ ] creature add/start/stop/remove notify `drive_lifecycle`.
- [ ] shutdown drains/stops DriveManager before closing owned stores.
- [ ] structural Drive events pass through `Terrarium.subscribe()`.
- [ ] status snapshot can include aggregate Drive counts/registry state without
  leaking specs.
- [ ] zero-Drive benchmark/test shows no extra LLM calls and negligible work.

### Critical tests

1. Create active assigned Drive -> exactly one ordinary `drive_ready` event.
2. Stop creature before delivery -> no turn, Drive remains active.
3. Restart -> delivery after restoration barrier.
4. Crash/uncertain admission -> `drive_recovery` prompt warns to inspect state.
5. Revise/reassign while old delivery waits -> old delivery never enters model.
6. User turn already in progress -> Drive remains queued and non-stackable.
7. Startup trigger configured -> startup turn settles before Drive turn.
8. Turn error -> retry/dead-letter policy, never auto-complete.
9. Non-privileged creature creates/updates/pauses its own Drive successfully.
10. Same creature cannot cancel/reassign a user-owned Drive assigned to it, but
    can report progress and propose completion.
11. Enabled registration contributes prompt/tools exactly once; disabled or only
    installed registration contributes nothing.
12. Live registration disable either refreshes every existing creature fully or
    returns `restart_required`; no half-applied state.
13. `Terrarium()` with no Drive args and `apply_recipe(...)` are unchanged and do
    not read `KT_CONFIG_DIR`.

### Exit criteria — **M1 local generic Drive MVP**

- Local Python API supports persistent and ephemeral Drives through explicit
  constructor args.
- Stop/start and close/resume-like repository reopen recovery work.
- All delivery uses ordinary `TriggerEvent` processing.
- Existing Agent, Terrarium, and recipe workflows pass unchanged.
- Every creature in a Drive-enabled Terrarium can self-create/manage an owned
  Drive; owner/assignee separation is enforced for foreign Drives.
- The live prompt contains bounded generic + enabled-registration guidance with
  no duplicate block after restart.
- Programmatic usage requires no Studio or managed settings file.

**Estimate:** 10–14 days.

---

## Phase F — Session attachment, resume, topology, and constructor forwarding

**Depends on:** E.

**Goal:** make Drive follow Terrarium persistence/topology operations while
keeping recipes completely unaware of Drive runtime configuration or records.

### Primary files

| File | Change | Est. LoC |
|---|---|---:|
| `src/kohakuterrarium/terrarium/autosession.py` | bind session-backed Drive repository before readiness when runtime enabled | +80–160 |
| `src/kohakuterrarium/terrarium/resume.py` | accept/forward explicit Drive args; restore repository and barrier/reconcile ordering | +160–280 |
| `src/kohakuterrarium/terrarium/engine.py` | forward Drive args through `from_recipe`, `with_creature`, resume/adopt helpers | +80–160 |
| `src/kohakuterrarium/terrarium/drive_topology.py` | merge/split/orphan/clone/move transaction workflows | 450–650 |
| `src/kohakuterrarium/terrarium/channel_lifecycle.py` | call Drive topology bookkeeping beside session/environment bookkeeping | +50–100 |
| `src/kohakuterrarium/terrarium/session_coord.py` | coordinate Drive repository lineage/copy/move | +100–220 |
| `src/kohakuterrarium/compose/agent.py` | expose/forward Drive args when compose creates a private engine | +60–120 |
| `src/kohakuterrarium/__init__.py` / public façade | lazy/public exports for Drive config/registration types if approved | +20–60 |
| `tests/unit/terrarium/test_resume_engine.py` | explicit args, barrier, redelivery, unavailable registration | +220–340 |
| `tests/unit/terrarium/test_engine.py` | `from_recipe`/`with_creature` forwarding and no implicit config read | +120–220 |
| matching compose unit/integration tests | private-engine explicit Drive forwarding | +100–180 |
| `tests/unit/terrarium/test_drive_topology.py` | every merge/split matrix | 600–900 |
| `tests/integration/test_runtime_topology_resume.py` | fatten full mutate/save/resume workflow with explicit registrations | +220–360 |
| `tests/integration/test_terrarium.py` | merge/split lineage, orphan behavior, unchanged recipe contract | +240–380 |
| `tests/integration/test_compose.py` | explicit Drive config on private/shared engine paths | +80–140 |
| `tests/e2e/test_prog_terrarium.py` | close/resume active Drive journey | +120–200 |

### Required ordering changes

Fresh add with session:

```text
Terrarium already constructed with explicit Drive args
-> build -> topology/environment -> attach/mint Session + Drive repository
-> start -> startup settles -> restoration_ready -> reconcile
```

Terrarium resume:

```text
Terrarium.resume(path, drive_config=..., drive_registrations=..., drive_store=...)
-> construct configured engine
-> recipe rebuild start=False (creatures/channels/wiring only)
-> attach saved Session + Drive repository
-> inject per-creature state -> replay runtime topology
-> restore Drive materialized state/outbox -> start creatures
-> startup settles -> restoration_ready -> reconcile
```

This intentionally changes the current add ordering where session attachment may
happen after start. Audit all consumers of that ordering before changing it.
There is no Drive seed/reapply step.

### Required recipe guard

- [ ] `TerrariumConfig`, `load_terrarium_config()`, `apply_recipe()`, and recipe
  YAML schemas receive **no** Drive fields.
- [ ] Existing recipe unit/integration assertions are retained and only extended
  to prove a configured engine can apply the same graph recipe.
- [ ] Applying a recipe never creates a Drive record or changes registry/config;
  recipe-created creatures merely receive the already-configured engine's normal
  injection.
- [ ] Initial Drives, if an application needs them, are explicit post-graph
  `create_drive()` calls with normal actor/idempotency semantics.

### Graph matrices to test

- merge: persistent+persistent, persistent+ephemeral, ephemeral+ephemeral;
- split: creature-scoped, assigned graph-scoped, unassigned anchor, largest,
  orphan, explicit clone;
- removed bridge creature whose Drive is creature-scoped;
- dependency crosses child graphs;
- merge/split during pending, claimed, admitted, and retry-wait delivery;
- rollback on repository movement failure leaves topology/Drive ownership
  consistent or operation explicitly fails before visible mutation.

### Exit criteria

- Each post-topology Drive has exactly one owner or explicit orphan scope.
- Resume never delivers before restored state/startup and never reapplies recipe
  state.
- Old recipes parse/apply identically; source diff has no Drive change in
  `terrarium/config.py` or `terrarium/recipe.py`.
- No-session behavior is explicitly ephemeral or constructor validation rejects
  a required durable backend.
- Direct, recipe, resume, `with_creature`, and compose constructors all forward
  explicit Drive args consistently.

**Estimate:** 9–13 days.

---

## Phase G — Studio Settings, TerrariumService, tools, and observability

**Depends on:** E and registration descriptors from C; can proceed alongside F
after engine/API DTOs freeze.

**Goal:** make Studio the managed configuration owner, propagate explicit runtime
arguments into every local engine construction path, and let users/creatures
manage Drives through public permissioned services.

### Primary files

| File | Change | Est. LoC |
|---|---|---:|
| `src/kohakuterrarium/studio/identity/drive_settings.py` | typed `drive-settings.yaml` load/default/validate/atomic-save/resolve; honors `config_dir()`/`KT_CONFIG_DIR` | 350–550 |
| `src/kohakuterrarium/studio/identity/settings.py` and `api/routes/identity/config_files.py` | expose canonical Drive settings path/whitelist without treating raw editor save as runtime apply | +50–120 |
| `src/kohakuterrarium/studio/studio.py` | settings-aware factory/namespace; preserve explicit existing-engine ownership | +100–220 |
| `src/kohakuterrarium/studio/catalog/drive_registrations.py` | available/enabled/load-status DTO resolution for local target | +120–220 beyond C |
| `src/kohakuterrarium/api/app.py`, `api/deps.py` | resolve Drive settings before singleton/lazy local engine construction | +100–200 |
| `src/kohakuterrarium/api/auth/engine_pool.py` | inject resolver/factory so each per-user engine gets a fresh immutable resolution of shared operator policy; records/session stay per-user | +120–220 |
| `src/kohakuterrarium/cli/run.py` and rich/TUI boot files | use Studio resolver when constructing managed local Terrarium | +100–220 across files |
| `src/kohakuterrarium/terrarium/service.py` | Drive CRUD/status/reconfigure/registration-status DTO methods on Protocol + Local implementation | +420–650; split delegates if cap requires |
| `src/kohakuterrarium/terrarium/drive_wire.py` | service DTO request/result/settings status packers | +220–360 |
| `src/kohakuterrarium/terrarium/tools_drive.py` | self-service tools for creatures in enabled runtime | 450–650 |
| `src/kohakuterrarium/terrarium/tools_group_drive.py` | privileged graph CRUD/assignment/owner-transfer/admin | 350–500 |
| `src/kohakuterrarium/terrarium/tools_group.py`, `group_tool_context.py` | register tiers and trusted caller/service resolution | +50–120 |
| `src/kohakuterrarium/terrarium/events.py` | event payload/filter documentation | +20–50 |
| source-paired Studio/API/engine-pool/CLI unit tests | path, atomic save, per-user scope, construction forwarding | +600–900 |
| source-paired service/tool unit tests | local service/ACL/exact effects/status/reconfigure | +900–1300 |
| `tests/integration/test_studio.py` | fatten workflow: settings -> resolved engine -> Drive -> save/resume | +220–360 |
| `tests/integration/test_api.py` | managed local engine receives settings-derived runtime | +120–220 |
| `tests/integration/test_modules.py` | real tool calls against real Drive service | +100–180 |
| `tests/integration/test_terrarium.py` | use `LocalTerrariumService`, not engine escape hatch | +180–280 |
| `tests/e2e/test_api_settings.py` | settings save/validation/registration enable result | +160–260 |

### Studio settings contract

- [ ] canonical file is `config_dir() / "drive-settings.yaml"`; do not reuse
  launcher `app-settings.json`.
- [ ] schema covers version, runtime enabled/tuning, retry/retention/budgets, and
  registration name -> enabled/options; absent file defaults to runtime disabled
  and does not auto-enable installed code.
- [ ] file stores serializable selections/options only, never live Python objects
  or Drive records.
- [ ] writes are atomic, validated, and optimistic-concurrency protected by
  revision/content hash before replace; malformed or stale writes raise typed
  errors and preserve the last valid file.
- [ ] the generic config-file editor may expose `drive-settings`, but raw file
  save only persists validated configuration; live runtime apply is a separate
  typed Studio operation with explicit result/warnings.
- [ ] local resolver joins settings with installed/builtin catalog, loads only
  enabled registrations, and returns explicit `DriveRuntimeConfig` plus concrete
  instances.
- [ ] missing/unloadable enabled registration is visible as an error and never
  silently replaced by a different kind.
- [ ] `Studio(engine=existing)` does not overwrite programmatic explicit args or
  read settings for that engine.
- [ ] API singleton, lazy dependency, per-user EnginePool, CLI/TUI, and
  Studio-owned constructors all use the resolver exactly once before creating
  their Terrarium.
- [ ] L4 multi-user v1 uses shared admin/operator runtime policy at the top-level
  config home; each user engine gets fresh immutable config/registration
  instances while Drive records/session stores stay per-user. No ordinary
  per-user enablement override is implied.
- [ ] engine instances never share mutable registration/config state.

### Service API groups

- Reads: `get_drive`, `list_drives`, `list_drive_progress`,
  `list_drive_deliveries`, `drive_runtime_status`,
  `list_drive_registrations`; Drive DTOs include actor-specific
  `allowed_actions`.
- Writes: `create_drive`, `update_drive`, `assign_drive`, `unassign_drive`,
  `transfer_drive_owner`, `transition_drive`, `wake_drive`,
  `report_drive_progress`, `propose_drive_transition`,
  `approve_drive_proposal`, `retire_drive`, `replay_drive_delivery`, and trusted
  operator `reconfigure_drive_runtime`.
- Reconfigure returns `applied_live | restart_required | rejected` plus desired
  settings revision, running runtime revision, warnings, and affected-record
  counts; save success never implies live apply success.
- Subscription uses existing engine structural event stream with new kinds.

### Tool and prompt rules

- Self-service tools are registered on every creature in a **Drive-enabled**
  Terrarium, not on every Terrarium unconditionally.
- `drive_create` forces caller ownership/scope/assignment unless an explicit
  wider capability exists and rejects disabled/unavailable kinds.
- owner/assignee/privileged rules from the design are manager-enforced.
- Tool output is bounded JSON; mutations require `expected_revision`; conflicts
  remain distinct from permission/registration errors.
- Prompt composition and refresh use the Phase E contributor; service/settings
  code never assembles a parallel prompt.

### Exit criteria

- A managed local Studio/API/CLI path loads one settings file and constructs an
  engine with the exact explicit config/registration instances expected.
- A direct programmatic Terrarium remains independent of that file.
- Per-user EnginePool tests prove shared operator policy is copied immutably and
  no Drive record/runtime mutable state leaks between users.
- Studio-capable code can do all local Drive work through `TerrariumService`.
- Creature owner/assignee and privileged graph boundaries are enforced.
- Engine events show lifecycle without exposing full `spec`.
- Available versus enabled versus loaded-error registration states are distinct.
- Prompt/tool inventory matches runtime state immediately or a change reports
  `restart_required`.

**Estimate:** 11–16 days.

---

## Phase H — Laboratory settings propagation and multi-node Drive parity

**Depends on:** F and G.

**Goal:** respect `Studio -> Laboratory -> worker Terrarium`, configure the
actual execution node, and provide one canonical Drive writer with correct
routing across workers.

### Primary files

| File | Change | Est. LoC |
|---|---|---:|
| new `src/kohakuterrarium/laboratory/adapters/studio_settings.py` | dedicated node-targeted `studio.settings` Drive read/write/validate/apply APP namespace using worker config home; do not overload credential-oriented `studio.identity` | 300–480 |
| `src/kohakuterrarium/studio/nodes.py` | replace/add `NodeHandle.settings.drives` remote client surface (parallel to runtime/identity/catalog) | +120–220 |
| `src/kohakuterrarium/laboratory/identity_cache.py` | cache only safe catalog/settings status where appropriate; no host authority fabrication | +80–160 |
| `src/kohakuterrarium/laboratory/adapters/__init__.py` and `cli/lab_client.py` | export/register `StudioSettingsAdapter`; resolve worker Drive settings before constructing its Terrarium | +120–230 |
| worker runtime adapter/bootstrap files | expose Drive CRUD/reconfigure through `terrarium.runtime`; ensure existing worker engine is configured | +280–480 |
| `src/kohakuterrarium/terrarium/remote_service.py` | Drive APP request methods and typed error mapping | +320–520 |
| `src/kohakuterrarium/terrarium/multi_node_service.py` | node-targeted status, fan-out reads, `drive_id -> home_node`, routed writes, stale-route retry | +380–600; extract helpers |
| `src/kohakuterrarium/terrarium/multi_node_drives.py` | canonical routing/home/lease helpers | 380–580 |
| `src/kohakuterrarium/terrarium/wire.py` | Drive/settings/catalog DTO/error/event pack/unpack | +220–360 |
| `src/kohakuterrarium/api/routes/identity/settings.py` | typed Drive settings endpoints delegating to Studio/local-or-node adapter | +180–300 |
| `src/kohakuterrarium/api/routes/nodes.py` | optional Drive registration/runtime status in node admin surface | +60–120 |
| session-sync/coordination files | replicate observation, never create second writer | +100–250 |
| source-paired lab adapter/CLI worker tests | node settings path, availability, apply/restart result | +450–700 |
| source-paired remote/multi-node tests | every Drive method/error/routing/home/stale node | +800–1200 |
| `tests/integration/test_laboratory.py` | fatten real InProc host/client: set worker config -> spawn -> Drive -> reconnect | +350–550 |
| `tests/integration/test_laboratory_audit.py` | one-writer, host-coordination-engine, and settings-scope audit | +180–280 |
| `tests/integration/test_api.py` | node-targeted Settings API through MultiNode service/Studio adapter | +120–220 |
| `tests/e2e/test_multinode_journey.py` | configure selected worker, create/resume Drive, unavailable registration path | +240–380 |
| `tests/e2e/test_multinode_real.py` | real WS route/settings parity | +160–260 |

### Locked settings/launch behavior

- [ ] A worker constructs its Terrarium from a worker-local Studio Drive settings
  resolver before attaching the `terrarium.runtime` adapter.
- [ ] Host Studio settings endpoints accept a target node and resolve through
  `Studio.nodes[node_id].settings.drives` (or the locked equivalent) to that
  worker's adapter; they do not edit the host file as a proxy.
- [ ] Host coordination engine receives no DriveManager simply because workers do.
- [ ] Wire sends stable registration names/options/status, never Python
  instances; worker resolves them into a local `DriveRuntimeSpec`.
- [ ] Worker resolves/imports enabled registrations against packages installed on
  that worker and returns typed missing/version/load errors.
- [ ] Settings update returns `applied_live`, `restart_required`, or `rejected`;
  host UI displays the worker result.
- [ ] A node going offline leaves its last displayed availability stale/offline;
  host does not claim settings were applied.
- [ ] Local and node-targeted settings mutation requires the existing
  operator/admin authorization policy; ordinary Drive owner/assignee rights do
  not enable registrations or retune node runtime.
- [ ] Node-targeted settings authorization remains Studio/API-owned and trusted;
  worker does not accept forged user/admin ActorRef fields.

### Locked distributed Drive behavior

- [ ] Drive home is the graph repository owner on the worker Terrarium.
- [ ] Host maintains route cache and refreshes on `not_hosted`/stale response.
- [ ] Global list fan-outs and dedupes by Drive ID; duplicate conflicting homes
  are a hard integrity error.
- [ ] Per-Drive writes route only to home.
- [ ] Assignee worker receives delivery from home via a single routed ingress.
- [ ] Home uses lease/fencing token across graph movement.
- [ ] Host observation replica cannot mutate canonical state.
- [ ] Non-home node loss preserves Drive; home loss returns explicit
  unavailable/recovery state.
- [ ] If safe cross-node assignment cannot be completed in this phase, reject it
  with `CrossNodeDriveNotSupportedError`; local worker Drives still work.

### Critical failure tests

- host has `goal` package, selected worker does not -> enable/apply rejected on
  worker, no prompt/kind appears;
- worker settings change applies to that worker only;
- host coordination engine remains Drive-disabled/no agent runtime;
- duplicate home declarations detected;
- route cache points to old worker after move and repairs once;
- old home attempts late dispatch after fencing and is rejected;
- assignee worker disconnects during admitted turn -> recovery on reconnect;
- home worker disconnects -> no other worker mutates state;
- host restart rebuilds `drive_id -> home_node` through worker fan-out;
- same idempotency key retried through host does not create a second Drive.

### Exit criteria — **M2 managed/topology/service complete**

- Local and Laboratory settings resolve to the same explicit Terrarium contract.
- Node availability/enablement/status is truthful and node-specific.
- Local/remote Drive service behavior matches for supported operations.
- One canonical writer invariant is demonstrated under node loss/reconnect.
- Unsupported distributed cases are explicit and typed.

**Estimate:** 12–18 days.

---

## Phase I — Optional GoalPlugin and plugin-contributed `/goal`

**Depends on:** G. H is optional for local Goal release.

**Goal:** implement `/goal` strictly as an optional creature plugin and client of
generic Drive. Drive must remain fully usable without this plugin.

### Packaging decision

`/goal` does **not** become a built-in main-package user command. Ship
`GoalPlugin` in `kt-biome` or a small optional package first. The only core
changes are generic plugin/user-command contribution and refresh seams useful to
all plugins. `GoalDriveRegistration` may live with that package or later move
into the framework without changing `/goal` ownership. Enabling GoalPlugin does
not automatically enable the separate `goal` registration.

### Generic framework seams

| File | Change | Est. LoC |
|---|---|---:|
| `src/kohakuterrarium/modules/plugin/base.py` | add `contribute_user_commands()` distinct from controller `contribute_commands()` | +15–35 |
| `src/kohakuterrarium/modules/plugin/manager.py` | collect active plugin user commands with collision metadata | +50–100 |
| `src/kohakuterrarium/bootstrap/agent_init.py` | aggregate built-in/package/constructor/plugin user commands and expose refresh | +100–180 |
| `src/kohakuterrarium/core/agent_extensions.py` | add/enable/disable plugin refreshes prompt + user-command registry | +80–150 |
| `src/kohakuterrarium/modules/input/base.py` | replace/refresh live command registry safely | +30–70 |
| `src/kohakuterrarium/builtins/cli_rich/app.py` | consume refreshed Agent command registry, not built-ins-only snapshot | +60–130 |
| `src/kohakuterrarium/builtins/cli_rich/app_multi.py` | pass engine/service, focus creature, trusted user-principal resolver into Drive command context | +40–90 |
| Studio/API command execution context files | populate trusted authenticated principal/service in `UserCommandContext.extra`; never accept actor from command args | +80–160 |
| TUI/web command inventory adapters | refresh help/completion/palette after plugin toggle | +80–180 across files |
| `src/kohakuterrarium/packages/slots.py` + Agent loader integration | wire the existing manifest `user_commands:` slot into the live command registry with hard collision rules | +100–200 |

### Goal package/plugin files (preferred external package paths illustrative)

| File | Change | Est. LoC |
|---|---|---:|
| `@kt-biome/drive/goal.py` | `GoalDriveRegistration`: schema, readiness, projection, bounded stable prompt, budget/terminal policy | 340–500 |
| `@kt-biome/plugins/goal/plugin.py` | `GoalPlugin`, user-command contribution, bounded current-context Goal prompt | 300–500 |
| `@kt-biome/user_commands/goal.py` | `/goal` `BaseUserCommand`; parse and call `TerrariumService` only | 300–450 |
| package manifest + example creature config | declare Goal registration and GoalPlugin separately; show registration Settings enable + ordinary `plugins:` opt-in | +50–100 |
| source-paired tests for `modules/plugin/base.py`, `manager.py`, `bootstrap/agent_init.py`, and `core/agent_extensions.py` | registry/toggle/collision/refresh semantics | +400–650 across existing/new paired tests |
| Goal package tests | schema, command actor propagation, no shadow state | 500–750 |
| `tests/integration/test_modules.py` | enable plugin -> `/goal` appears -> disable -> disappears; Drives persist | +220–350 |
| `tests/e2e/test_prog_terrarium.py` | persistent multi-turn Goal continuation | +150–250 |

### Required `/goal` behavior

- `GoalPlugin.contribute_user_commands()` returns the real `/goal`
  `BaseUserCommand`; it must not use model-facing `##goal##` controller commands.
- `set` creates one **user-owned** Goal Drive assigned to the focused creature by
  default. The plugin forwards the authenticated user actor; it does not act as
  admin/plugin/creature.
- `show/list` reads generic Drive state.
- `pause/resume/cancel/complete/assign` call generic service transitions and obey
  ownership/capability rules.
- no command-local or plugin-local authoritative Goal state.
- stable Goal-kind semantics come from the enabled Goal registration prompt;
  authorized current Goal context may appear through
  `GoalPlugin.get_prompt_content()` in bounded form. Plugin and registration
  toggles refresh their own contributions independently.
- continuation uses Drive readiness generations, not `while goal`.
- recovery projection tells the model to inspect before repeating effects.
- completion is a proposal unless the authenticated user explicitly completes
  it or configured verifier accepts it.
- budgets pause/block with an observable reason; they never imply success.
- manual autonomy mode requires an explicit wake/input; continuation mode may
  schedule the next Drive event after prior settlement and cooldown.
- if GoalPlugin is absent/disabled, `/goal` is unavailable but generic Goal Drive
  surfaces still work **when the `goal` registration is enabled**;
- if the registration is disabled/unavailable, `/goal` returns a clear typed
  result, `drive_create(kind="goal")` fails closed, and existing Goal records
  remain inspectable/administratively manageable without semantic delivery.

### Product-parity tests

- enable Goal registration -> kind becomes creatable and stable prompt appears;
  disable -> affected records suspend and prompt disappears without deletion;
- enable GoalPlugin -> `/goal` appears in Agent, rich CLI, TUI, and web command
  inventories; disable -> command/plugin prompt disappear without deleting or
  disabling Goal Drives;
- collision with another `/goal` provider is a hard error unless explicit
  override wins;
- human `set` -> user-owned active Drive -> model sees stable objective;
- a creature-created Goal through `drive_create` is creature-owned and can be
  managed by that creature without GoalPlugin;
- assigned creature cannot cancel the human-owned Goal but can report/propose;
- replace/update uses revision conflict protection;
- plan changes do not replace objective identity;
- creature proposes completion; user-confirm policy remains pending until user;
- interrupt/stop/restart preserves Goal and issues recovery event;
- cancellation stops further autonomous turns;
- two Goal Drives can exist generically even if simple `/goal` UX selects one;
- programmatic slash, rich CLI, TUI, and web execute the same command object and
  actor/authorization path.

### Exit criteria — **M3 Goal runtime complete (backend/creature side)**

- Removing/disabling GoalPlugin leaves generic Drive, enabled Goal-kind runtime,
  Goal records, and all generic Drive UIs fully useful.
- `/goal` is not present in the built-in user-command registry and has no
  separate persistence format or runner.
- A ScriptedLLM journey completes a Goal across multiple Drive events and
  survives restart.

**Estimate:** 6–9 days.

---

## Phase J — Settings UX, Drive administration UX, migration, and documentation

**Depends on:** F and G; Goal-specific presets depend on I, and node-targeted UI
support depends on H.

**Goal:** expose two coherent but distinct products on every managed surface:
(1) Drive runtime/registration **Settings**, and (2) concrete Drive record
status/administration. Neither requires GoalPlugin.

### Backend/API and CLI files

| File | Change | Est. LoC |
|---|---|---:|
| `src/kohakuterrarium/studio/sessions/drives.py` | Studio façade for Drive service, session/graph lookup | 300–450 |
| Studio Drive settings/catalog façade modules | public local/node load/save/validate/apply/status methods over Phase G/H adapters | +180–300 |
| `src/kohakuterrarium/api/routes/identity/settings.py` | Drive settings GET/PUT/validate/apply endpoints; optional target node; delegate to Studio | +180–300 beyond H |
| `src/kohakuterrarium/api/routes/catalog/extensions.py` | registration availability/schema/status for Settings editor | +40–100 |
| `src/kohakuterrarium/api/routes/sessions_v2/drives.py` | record CRUD/assignment/transition/progress/delivery endpoints | 400–600 |
| `src/kohakuterrarium/api/routes/sessions_v2/__init__.py` | router mount | +5–20 |
| runtime graph/event adapter | Drive event serialization | +40–100 |
| API models/schema files | settings + record request/response validation/redaction | +240–380 |
| `src/kohakuterrarium/cli/drive.py` | non-interactive `kt drive` record operations with `--json` | 350–550 |
| config/CLI dispatcher files | `kt config drive show/set/registrations/apply` over Studio settings | +180–300 |
| `src/kohakuterrarium/builtins/user_commands/drives.py` | generic `/drives` record status/actions independent of GoalPlugin | 300–450 |
| `src/kohakuterrarium/builtins/cli_rich/dialogs/settings.py` | Drives Settings tab: enabled registrations/options/runtime tuning/apply result | +300–500 |
| `src/kohakuterrarium/builtins/cli_rich/dialogs/drive_overlay.py` | separate live record list/detail/action overlay | 400–600 |
| rich CLI app files | settings/record routing, focus/node context, live refresh | +160–280 |
| Textual settings widgets/files | Drives Settings tab/section with target-node selector and schema options | +300–500 |
| `src/kohakuterrarium/builtins/tui/widgets/drive_panel.py` | separate live Drive record panel | 450–650 |
| TUI input/app/session files | key binding, palettes, service/settings context, live update | +180–320 |
| `src/kohakuterrarium/terrarium/drive_migration.py` | legacy state dry-run/import helper | 250–400 |

Suggested Settings HTTP surface:

```text
GET  /api/settings/drives?node_id=<optional>
PUT  /api/settings/drives?node_id=<optional>
POST /api/settings/drives/validate?node_id=<optional>
POST /api/settings/drives/apply?node_id=<optional>
GET  /api/catalog/drive-registrations?node_id=<optional>
```

The actual prefix may follow the existing identity/settings router, but calls
must delegate to Studio/local-or-Laboratory adapters. Save and live apply are
distinct operations so `restart_required` is truthful.

Suggested Drive-record HTTP surface:

```text
GET    /api/sessions/{session_id}/drives
POST   /api/sessions/{session_id}/drives
GET    /api/sessions/{session_id}/drives/{drive_id}
PATCH  /api/sessions/{session_id}/drives/{drive_id}
POST   /api/sessions/{session_id}/drives/{drive_id}/assign
POST   /api/sessions/{session_id}/drives/{drive_id}/owner
POST   /api/sessions/{session_id}/drives/{drive_id}/transition
POST   /api/sessions/{session_id}/drives/{drive_id}/progress
GET    /api/sessions/{session_id}/drives/{drive_id}/deliveries
POST   /api/sessions/{session_id}/drives/deliveries/{delivery_id}/replay
```

Every record mutation accepts expected revision and idempotency key. Conflict is
HTTP 409; permission 403; disabled/missing registration or invalid transition
422; not found 404.

### Web frontend Settings panel

| File | Change | Est. LoC |
|---|---|---:|
| `src/kohakuterrarium-frontend/src/components/settings/SettingsPage.vue` | register a dedicated Drives settings tab/section | +40–100 |
| `.../components/settings/DriveSettingsPanel.vue` | runtime toggle/tuning, node selector, registration list/options, save/apply results | 450–700 |
| `.../components/settings/DriveRegistrationCard.vue` | available/enabled/source/schema/load/prompt/restart status | 180–300 |
| frontend settings API/store files | local/node load/save/validate/apply/catalog state | +250–400 |
| Settings Vitest files | validation, node switching, available-vs-enabled, restart/reject, unsaved state | 450–700 |

Settings requirements:

- use the canonical Studio Settings API; never edit recipe YAML or launcher
  `app-settings.json`;
- show target node in Laboratory mode and fetch that node's actual catalog;
- distinguish installed/available, enabled, loaded, load-error, incompatible,
  disabled-with-active-records, and restart-required states;
- schema-driven options and runtime limits validate before atomic save; stale
  settings revision/hash gets a 409/refetch-and-compare UX;
- save/apply result and warnings remain visible; a failed apply does not pretend
  the running worker changed;
- provide a prompt contribution summary/preview under bounded redaction, not the
  current record list;
- link active-record warnings to the separate Drive panel.

### Web frontend Drive status panel

| File | Change | Est. LoC |
|---|---|---:|
| `src/kohakuterrarium-frontend/src/stores/drives.js` | per-host/session state, API actions, EngineEvent reconciliation, server-provided `allowed_actions` filtering | 300–500 |
| `.../components/panels/DrivesPanel.vue` | first-class workspace list/filter/select panel | 300–480 |
| `.../components/drives/DriveSummaryRow.vue` | status/owner/assignee/priority/warning row | 120–200 |
| `.../components/drives/DriveDetail.vue` | identity, readiness, spec, progress, assignment, audit summary | 350–520 |
| `.../components/drives/DriveEditor.vue` | generic enabled-registration create/edit with revision handling | 300–480 |
| `.../components/drives/DriveDeliveryList.vue` | retries/recovery/dead-letter/admin replay | 200–320 |
| `.../components/sessions/tabs/DrivesTab.vue` | read-only persisted Drives for saved-session viewer | 250–400 |
| `.../components/shell/tabs/inspector/*` / panel registry | Drives panel registration, header/node badges, deep links | +180–320 across files |
| frontend API client files | Drive CRUD/progress/delivery endpoints | +140–240 |
| Vitest files | store conflict, authorization visibility, live events, panel actions | 500–800 |

Web requirements:

- Drives panel exists for every active Terrarium/session even without GoalPlugin;
- visible persistence, status, owner, assignee, scope, revision, kind, priority,
  next readiness/backoff, and last outcome;
- filters by status/kind/owner/assignee/scope/text;
- active/blocked/recovery/dead-letter badges in workspace header and optionally
  creature graph cards, deep-linking to Drive detail;
- actions are capability-filtered and still server-authorized;
- clear distinction among progress, proposed completion, verified completion,
  failure, cancellation, and recovery;
- stale-edit HTTP 409 refresh/compare UX;
- GoalPlugin may register a Goal preset/form label, while generic editor and
  state remain available without it;
- saved-session viewer exposes a read-only Drives tab;
- never render secrets or hidden evidence by default.

### TUI and CLI UX requirements

- Textual and rich CLI **Settings** surfaces have a separate Drives section for
  runtime tuning and registration enable/options, including Laboratory node
  selection and `applied_live`/`restart_required`/`rejected` feedback.
- Textual TUI also has a Drive **record** panel/screen with list/detail, filters,
  focused-creature versus graph view, live events, and authorized actions.
- Rich CLI has a separate record overlay. Bare `/drives` opens it; subcommands
  produce scriptable text.
- Plain interactive CLI renders `/drives list/show` as stable readable tables and
  uses existing `UserCommandResult` payloads; introduce `form` only if needed.
- Top-level `kt drive ... --json` supports record automation; `kt config drive`
  manages settings/registrations with meaningful exit codes.
- `/goal` is visible only when GoalPlugin is enabled; generic `/drives`, Drive
  status panels, and Drive Settings are not plugin-dependent.
- Local and remote record surfaces call `TerrariumService`; managed settings
  surfaces call Studio's settings façade/adapters—never private engine dicts or
  recipe files.

### Migration and documentation files

| File | Change | Est. LoC |
|---|---|---:|
| `docs/en/concepts/modules/session-environment.md` or new runtime resource page | Drive's place beside Session/Channel | 200–350 |
| `docs/en/concepts/multi-agent/drive.md` | concepts, lifecycle, no-LLM boundary, registration enablement | 400–550 |
| `docs/en/guides/terrariums.md` | explicitly state recipes stay graph-only; show explicit constructor args around recipe application | +100–180 |
| `docs/en/reference/configuration.md` | `drive-settings.yaml`, registration manifest slot, Studio/API/CLI settings contract—not recipe fields | +250–400 |
| `docs/en/guides/programmatic-drive.md` | direct Terrarium config/registration/store examples with no Studio dependency | 250–400 |
| `docs/en/concepts/studio.md` and `laboratory.md` | managed settings ownership and node propagation hierarchy | +120–220 |
| `docs/en/guides/goal.md` | separate Goal registration enablement from GoalPlugin `/goal` UX/recovery | 300–450 |
| `docs/zh-CN/...`, `docs/zh-TW/...` | translations matching English | parity |
| `AGENTS.md` | compressed explicit Python and managed Studio examples | +100–170 |
| changelog/release notes | compatibility, settings path, delivery guarantee | 100–180 |

### Tests

| File | Change |
|---|---|
| source-paired API Drive settings tests | Studio delegation, node target, validation, apply result, auth |
| source-paired API Drive record tests | status codes, redaction, CAS/idempotency |
| source-paired Studio tests | settings resolver + service behavior, local/remote parity |
| `tests/integration/test_studio.py` | settings -> engine -> create/administer -> save/resume -> inspect Drive |
| `tests/integration/test_api.py` | settings + HTTP/WS Drive event/conflict workflow |
| `tests/e2e/test_api_settings.py` | local/node registration enable, invalid option, restart-required journey |
| `tests/e2e/test_api_terrarium.py` | full web-style Drive record lifecycle |
| `tests/e2e/test_api_studio.py` | saved/resumed Drive administration |
| source-paired generic `/drives` command test | command output, self/foreign auth, GoalPlugin independence |
| existing `tests/unit/builtins/cli_rich/` source-paired tests where deterministic | settings apply plus record focus/filter/action/live refresh |
| existing/new deterministic TUI tests under the repository's actual builtins test layout | Settings navigation/node apply and record badges/actions/remote service path |
| frontend Vitest | settings availability/enable state plus exact record/event reconciliation and stale update behavior |

### Exit criteria

- Drive runtime settings can be viewed/validated/saved/applied through Studio,
  HTTP, web Settings, TUI/rich Settings, and plain `kt config drive` with one
  schema and node-truthful results.
- Same Drive record can be administered through Python, Studio, HTTP, web panel,
  TUI, rich/plain CLI, and permission-checked creature tool without divergent
  state.
- Settings and record panels are visibly distinct and both work without
  GoalPlugin.
- TUI Drive panel, rich CLI overlay, generic `/drives`, and `kt drive` cover
  status and appropriate management operations.
- API and all UI surfaces work in local and supported multi-node modes.
- Migration dry-run is idempotent and never guesses semantic completion.
- English + zh-CN + zh-TW docs describe explicit constructor settings,
  registration enablement, recipe non-responsibility, at-least-once delivery, and
  recovery honestly.

**Estimate:** 13–19 days backend/docs, 9–14 days web frontend, and 7–10 days
TUI/rich/plain CLI; parallelizable after Settings and service schemas freeze.

---

## Phase K — Audit loop, performance, and release verification

**Depends on:** all shipping phases.

**Goal:** satisfy the repository's definition of done, not merely make tests
green once.

### Audit passes

#### Clear bugs

- wrong revision/epoch field in wire DTO;
- missing `await` or non-awaited repository commit;
- event emitted before commit;
- duplicate task start/unclean task stop;
- incorrect HTTP error mapping;
- stale route retry re-executing a non-idempotent operation without key.

#### Integrity bugs

- Drive row and assignment drift;
- two canonical homes/writers;
- outbox row missing after mutation;
- split duplicates one `drive_id`;
- session close leaves Drive writer lock open;
- old delivery can mutate new assignment;
- optional decorator changes canonical fields;
- Drive delivered before restoration barrier;
- owner and assignee drift or an ownership transfer leaves old-owner authority;
- plugin disable removes a Drive record instead of only removing `/goal`/plugin
  prompt;
- registration disable deletes records, continues delivery, or leaves its prompt
  visible;
- managed local path and worker path resolve different defaults/options;
- host coordination engine accidentally owns worker Drives or injects Drive tools;
- runtime injection duplicates tools or prompt blocks after resume/elevation.

#### Behavior bugs

- budget exhaustion marks complete;
- stopped creature increments failure count;
- user input is starved by autonomous continuation;
- recovery prompt encourages blind replay;
- removal silently reassigns creature-scoped work;
- no-session Drive claims persistence;
- non-privileged creator is incorrectly forbidden from managing its own Drive;
- foreign-owned assignee is incorrectly allowed to cancel/reassign/retire it;
- `/goal` is registered as a built-in or controller command instead of an
  optional plugin user command;
- `/goal` uses plugin/creature identity instead of authenticated user identity;
- `/goal` creates shadow state or replaces objective when plan changes;
- web Settings, TUI/rich Settings, and `kt config drive` disagree about enabled
  registrations or apply status;
- web panel, TUI record panel, rich CLI, plain CLI, and saved viewer disagree
  about Drive status or available actions;
- applying a recipe changes Drive runtime settings or creates a Drive;
- programmatic Terrarium unexpectedly reads a user's config directory.

### Performance checks

- zero-Drive engine: no manager/dispatcher hot loop, package scan, config read,
  tools, or prompt content;
- 1,000 terminal Drives list/filter latency remains bounded;
- 100 ready Drives obey backpressure without one task per Drive;
- outbox claim batch and indexes avoid full-table scans;
- event projections stay under configured size;
- multi-node fan-out list is bounded/timeout-aware.

### Release exit criteria

- all design invariants in `design.md` §16 have explicit tests or documented
  verification;
- all affected source files meet unit coverage expectations or have tracked
  written justification;
- integration and e2e workflows are fattened rather than fragmented;
- no file exceeds the hard line cap;
- docs/settings/reference agree with actual API and contain no recipe Drive
  schema;
- clean install and old-session migration tested on all supported Python versions
  and OSes in the normal CI matrix;
- final diff audit finds no clear, integrity, or behavior bugs.

**Estimate:** 5–8 days, potentially more if audit finds architectural bugs.

---

# 7. Test matrix

## 7.1 Core state and storage

| Area | Must prove |
|---|---|
| State machine | every valid transition; every invalid transition rejected |
| CAS | one winner under concurrent same-revision updates |
| Idempotency | retry returns original result; mismatched reuse conflicts |
| Transaction | record+assignment+audit+outbox all-or-nothing |
| Reopen | revisions, audit, claims, and pending deliveries survive |
| Retention | live references preserved; terminal data compacted safely |
| Schema migration | old session opens; unknown future schema fails safely |

## 7.2 Delivery and lifecycle

| Scenario | Expected behavior |
|---|---|
| Active + ready + idle assignee | ordinary Drive event admitted and acknowledged |
| Assignee stopped | no event; Drive remains durable |
| Start after stop | resume delivery after restoration barrier |
| Crash after admission | recovery event, not blind retry |
| Revision changes before admission | old delivery superseded |
| Reassignment | old assignment fenced; new delivery only |
| Turn error | retry/backoff/dead-letter; no semantic completion |
| Duplicate physical send | one logical admission/outcome |
| User turn busy | Drive waits; no stacking into unrelated turn |
| Many ready Drives | deterministic fairness and backpressure |

## 7.3 Topology

| Operation | Expected behavior |
|---|---|
| Remove scoped creature | orphan/block according to policy |
| Merge graphs | IDs preserved; repositories lineage-merged; one owner |
| Split assigned Drive | follows assignee child |
| Split unassigned Drive | configured anchor/largest/orphan/clone behavior |
| Split with pending delivery | old claim fenced; child reconciles current state |
| Conversation fork | no implicit Drive clone |
| Explicit Drive fork | new IDs + parent lineage |

## 7.4 Authorization and registration failure

| Scenario | Expected behavior |
|---|---|
| Non-privileged creature creates/updates/pauses its own creature-owned Drive | allowed |
| Non-privileged cross-graph or foreign-owned create | denied |
| Foreign-owned assigned creature reports progress/proposes completion | allowed |
| Foreign-owned assigned creature cancels/reassigns/retires/transfers owner | denied |
| Assigned creature directly finalizes verifier-required Drive | proposal pending/rejected |
| Missing/disabled registration or required verifier | fail closed, record preserved, no semantic delivery/transition |
| Incompatible schema version | explicit migration-required state |
| Optional prompt/presentation decorator throws | safe prior contribution/projection used |
| Observer throws | state remains committed; error logged |
| Registration attempts identity patch | rejected |

## 7.5 Construction, settings, plugin, prompt, and UI parity

| Scenario | Expected behavior |
|---|---|
| `Terrarium()` without Drive args | no manager/tools/prompt/config read; existing behavior |
| Explicitly configured Terrarium creates/adopts non-privileged creature | self-service tools + generic/enabled-registration prompt injected |
| Recipe applied to configured engine | graph created; no Drive config/registration/record read from recipe |
| Terrarium elevates creature | `group_drive` added without duplicating basic tools/prompt |
| Standalone Agent | no implicit Terrarium Drive tools/prompt |
| Registration available but disabled | listed in Settings; no kind execution or prompt contribution |
| Registration enabled live | validated registry swap and prompt/tool refresh, or truthful `restart_required` |
| Registration disabled with active records | records visible/suspended; prompt gone; no deletion |
| Managed local Studio/CLI/TUI/web | same settings resolve to same explicit engine config |
| Laboratory worker target | worker-local catalog/settings used; host coordination engine unchanged |
| GoalPlugin enabled | `/goal` + plugin context prompt appears; registration state unchanged |
| GoalPlugin disabled | `/goal` + plugin prompt disappears; Goal registration/records remain |
| Web/TUI/rich/plain Drive Settings | same enabled/options/availability/apply status |
| Web/TUI/rich/plain CLI record status | same owner/assignee/status/revision/capabilities |
| Saved-session viewer | read-only persisted Drive records/audit visible |

## 7.6 Local/remote parity

Every `TerrariumService` Drive method gets a contract test shared or parameterized
across Local and Remote implementations where practical. Studio Drive settings
gets an equivalent local versus worker-target adapter contract test. MultiNode
tests cover fan-out/routing semantics rather than only method existence. Web,
TUI, and CLI exercise the correct service/settings path in both local and
supported remote modes.

---

# 8. Verification commands

Run the smallest relevant commands per phase, then the full affected tiers.
Before declaring the feature shipped:

```bash
# Formatting and lint
black src/ tests/
ruff check src/ tests/

# Unit tier, excluding guards during iteration
pytest tests/unit/ -q \
  --ignore=tests/unit/test_file_sizes.py \
  --ignore=tests/unit/test_dep_graph_lint.py

# Structural guards
pytest tests/unit/test_file_sizes.py tests/unit/test_dep_graph_lint.py -q

# Full integration tier (Drive touches core/session/terrarium/lab/studio/api)
pytest tests/integration/ -q

# Required local e2e because multi-node / Studio / serving are touched
pytest tests/e2e/test_prog_terrarium.py \
       tests/e2e/test_api_terrarium.py \
       tests/e2e/test_api_studio.py \
       tests/e2e/test_api_settings.py \
       tests/e2e/test_multinode_journey.py \
       tests/e2e/test_multinode_real.py -q

# Deterministic builtins coverage that already exists
pytest tests/unit/builtins/cli_rich/ \
       tests/unit/builtins/user_commands/ -q
# TUI remains primarily a manual visual smoke surface per tests/README.md;
# run any deterministic tests added under the actual repository test layout.

# Frontend
cd src/kohakuterrarium-frontend
npm run format:check
npm run test -- --run
npm run build
```

Also run targeted coverage for every new Drive source module and inspect missing
branches rather than relying on aggregate coverage:

```bash
pytest tests/unit/terrarium/test_drive_*.py -q \
  --cov=src/kohakuterrarium/terrarium \
  --cov-report=term-missing
```

Use the project's actual frontend/TUI test paths and scripts if they differ when
implementation begins; do not silently skip Vitest or terminal-surface tests
because planned names changed. Manually smoke both rich and plain CLI to verify
layout, keyboard navigation, narrow terminals, colors-off output, and exit codes.

---

# 9. API compatibility checklist

- [ ] No new required argument on `Agent.build`, `Creature`, or existing
  Terrarium calls.
- [ ] `Terrarium()` with no Drive options behaves as before.
- [ ] Existing serialized `EngineEvent` consumers ignore unknown Drive event
  kinds.
- [ ] Existing recipes parse/apply byte-for-byte unchanged; `TerrariumConfig` and
  `terrarium/recipe.py` contain no Drive runtime or seed schema.
- [ ] Existing SessionStore files migrate/open without Drive data.
- [ ] Existing group tools retain names and behavior.
- [ ] Drive tools appear only on creatures hosted by a Drive-enabled Terrarium;
  the self-service set is on all such creatures, while `group_drive` follows
  privilege.
- [ ] Prompt contribution is injected/refreshed once from enabled registrations
  and does not leak into disabled Terrariums or standalone Agents.
- [ ] Terrarium constructors/factories accept/forward explicit Drive args and do
  not read `config_dir()`/Studio state.
- [ ] Managed Studio/CLI/TUI/web construction resolves the canonical Drive
  settings file and passes explicit args.
- [ ] Laboratory applies node-local settings/catalog resolution to the worker
  Terrarium; host coordination engine remains agent-free/Drive-disabled.
- [ ] `/goal` is absent unless GoalPlugin is enabled; generic `/drives` and Drive
  panels do not depend on GoalPlugin.
- [ ] Service/settings DTO additions are schema-versioned for Lab wire
  compatibility; no concrete registration instance crosses the wire.
- [ ] API additions do not change existing response bodies unless additive and
  documented; settings save/apply exposes desired and running revisions.
- [ ] GoalPlugin `/goal` registration does not shadow a built-in/package/plugin
  user command without explicit conflict policy.

---

# 10. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| KohakuVault lacks cross-table transaction API | Cannot guarantee state+outbox atomicity | Resolve in Phase 0; dedicated SQLite repository or upstream transaction support before runtime work |
| Start/session ordering change breaks viewers or inputs | Resume/start regression | Explicit restoration barrier; fat integration/e2e workflows; audit every construction path |
| Agent event ingress lacks correlated settlement | Cannot acknowledge delivery safely | Add smallest public `Creature.inject_event`/turn correlation contract; no private calls |
| Graph split duplicates/losses Drives | Canonical ownership corruption | Pure placement functions + transaction + matrix tests + fencing epochs |
| Autonomous Drive events starve human input | Bad UX/cost runaway | non-stackable admission, max consecutive Drive turns, cooldown, budgets, scheduler fairness |
| Required policy implemented as ordinary plugin | Fail-open authority bug | Separate enabled `DriveRegistration` pipeline with fail-closed roles |
| Recipe used as Drive settings/seed source | Violates graph-only recipe contract; misses other constructors | Explicit Terrarium args; Studio resolver; regression tests asserting no recipe schema change |
| Terrarium reads global config implicitly | Programmatic nondeterminism and wrong layer direction | Only Studio resolves `drive-settings.yaml`; low-level engine dependency-injected |
| Installed registration auto-enabled | Unreviewed code executes and pollutes prompt | Discovery/enablement separation, collision validation, Settings toggle |
| Host package assumed available on worker | Remote create/prompt failure or semantic drift | Worker-local resolution and typed availability/version errors |
| Live disable leaves stale prompt/tool | Model retains disabled capability | Atomic registry snapshot, full refresh, or honest `restart_required` |
| Multi-node creates two writers | Divergent canonical state | home-node routing, leases/fencing, hard duplicate-home integrity error |
| Recovery repeats side effects | External corruption | recovery reason/prompt, delivery idempotency key, explicit at-least-once docs/tests |
| Goal-specific assumptions leak into core | Damages generality | generic opaque `spec`; `/goal` stays in optional GoalPlugin; Goal phase occurs after generic M1/M2 |
| Plugin user-command seam is confused with controller commands | `/goal` is sent to/model-controlled by the LLM or unavailable in UIs | separate `contribute_user_commands()` protocol, shared live command registry, collision tests |
| Tool injection is treated as authorization | self-service denied or foreign Drive takeover | inject safe tools broadly; derive actor from context; enforce owner/assignee/scope in DriveManager |
| Runtime plugin injection does not refresh prompt/commands | model/help/CLI/TUI/web see stale capabilities | full `add_plugin` bookkeeping plus prompt/user-command registry refresh tests |
| UI surfaces diverge | users cannot inspect/recover Drives consistently | common service DTOs/events, capability fields, cross-surface parity tests |
| Engine/service files exceed size cap | Architectural decay | extract Drive-specific helpers early; never append all logic to `engine.py`/`service.py` |
| Sensitive objective/evidence leaks in events | Security/privacy issue | redacted structural events, authorized detail fetch, payload limits, secret handles |

---

# 11. Effort and staffing estimate

These are engineering estimates, not delivery promises.

| Workstream | Sequential effort | Parallel notes |
|---|---:|---|
| Phase 0–A contracts/model | 6–10 days | mostly sequential |
| B repository | 8–12 days | can overlap C after A |
| C registrations/discovery | 7–10 days | parallel with B |
| D–E runtime/local integration | 18–27 days | mostly sequential/high coupling |
| F topology/session/constructor forwarding | 9–13 days | parallel with G after E |
| G Studio settings/service/tools | 11–16 days | parallel with F |
| H Laboratory + multi-node | 12–18 days | after F+G |
| I GoalPlugin + user-command seam | 7–11 days | after G; parallel with H |
| J backend/docs | 13–19 days | parallel with UI surfaces |
| J web frontend | 9–14 days | after API/settings schema freezes |
| J TUI/rich/plain CLI | 7–10 days | parallel with web after schemas freeze |
| K audit | 5–8 days | final convergence |

Approximate critical path for one experienced engineer: **13–18 weeks**,
assuming repository, prompt/tool reconfiguration, and multi-node prerequisites do
not expose major redesigns. With two engineers split across storage/runtime and
Studio/Laboratory/product surfaces: **9–13 weeks** is plausible, but D–H and the
final audit remain bottlenecks.

---

# 12. Minimum viable slice (M1) definition

Do not call the first slice complete unless all are true:

- [ ] generic `DriveRecord`, assignment, progress, and delivery records exist;
- [ ] memory and persistent repositories pass crash/CAS/idempotency tests;
- [ ] one built-in `generic` registration exists with fail-closed validation;
- [ ] local `Terrarium` accepts explicit `drive_config`, registration instances,
  and optional store and can create/list/update/assign/pause/resume/cancel Drives;
- [ ] every non-privileged creature in that Drive-enabled Terrarium receives
  generic Drive tools and can create/manage its own caller-owned Drive;
- [ ] a foreign-owned assignee can report/propose but cannot perform owner-only
  management;
- [ ] bounded generic + enabled-registration prompt prose is visible after
  runtime injection and not duplicated after resume;
- [ ] installed-but-disabled registration contributes no kind/prompt/tool effect;
- [ ] `Terrarium()` with no Drive args remains unchanged and never reads managed
  settings;
- [ ] existing recipe schema/apply path remains unchanged and creates no Drives;
- [ ] active ready Drive produces an ordinary non-stackable `TriggerEvent`;
- [ ] public creature event ingress returns correlated settlement information;
- [ ] stopped creatures receive nothing;
- [ ] restart/reconciliation redelivers current Drive and suppresses stale rows;
- [ ] uncertain attempt produces recovery semantics;
- [ ] retries/backpressure/dead-letter are observable;
- [ ] structural Drive `EngineEvent`s exist;
- [ ] no-session Drive reports ephemeral durability;
- [ ] zero-Drive existing unit/integration/e2e behavior remains green;
- [ ] no `/goal`-specific field exists in the core generic model;
- [ ] `/goal` is not registered in the built-in command registry (it remains a
  later optional GoalPlugin contribution).

M1 may ship behind an experimental explicit Python API flag/default helper. It
does not yet require managed Settings or `/goal`; F/G/I make persistence,
Studio-managed configuration, administration, and product semantics coherent.

---

# 13. Final implementation status template

Fill this table during implementation; all rows are currently pending.

| Phase | Status | Commit/PR | Notes |
|---|---|---|---|
| 0 Review + spike | ⏳ pending | | |
| A Models/policy | ⏳ pending | | |
| B Repository/outbox | ⏳ pending | | |
| C Registrations/discovery/ACL | ⏳ pending | | |
| D Manager/delivery | ⏳ pending | | |
| E Explicit engine args/ingress/local MVP | ⏳ pending | | |
| F Session/resume/topology/forwarding | ⏳ pending | | |
| G Studio settings/service/tools | ⏳ pending | | |
| H Laboratory/multi-node | ⏳ pending | | |
| I GoalPlugin/user-command seam | ⏳ pending | | |
| J Settings + Drive UX/API/CLI/docs | ⏳ pending | | |
| K Audit/release | ⏳ pending | | |

Final sign-off checklist:

- [ ] Canonical design invariants mapped to tests.
- [ ] No source file over hard limit; no avoidable file over soft limit.
- [ ] Black, Ruff, dependency graph, and file-size guards green.
- [ ] Unit and integration tiers green on supported matrix.
- [ ] Required local e2e journeys green.
- [ ] Frontend format, tests, and build green.
- [ ] Web/TUI/rich/plain Drive Settings and record-management journeys green.
- [ ] Goal registration and GoalPlugin enable/disable refresh independently
  without deleting Drives.
- [ ] Direct programmatic, Studio-managed local, per-user API, and Laboratory
  worker construction paths all pass the same explicit Terrarium contract.
- [ ] Local/remote/multi-node parity audited; host coordination engine not treated
  as a Drive runtime.
- [ ] Old recipes and sessions verified; no Drive recipe fields/seeds exist.
- [ ] English/zh-CN/zh-TW docs synchronized.
- [ ] Diff audit finds no clear, integrity, or behavior bugs.
- [ ] User has reviewed and approved the delivered semantics.
