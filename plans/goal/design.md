# Drive runtime resource — canonical design

> **Status:** proposed architecture for review (2026-07-11)
>
> **Canonical for implementation:** this document.
>
> **Build sequence:** [`impl-plan.md`](./impl-plan.md).
>
> **Research background:** [`goal-mode-study.md`](./goal-mode-study.md).
> The study's product research remains useful, but this design supersedes its
> recommendation to add an Agent-owned `GoalRunner`.

## Executive decision

A **Drive** is a durable, addressable, assignable runtime commitment that can
produce ordinary events for creatures.

Drive is an **optional Terrarium-managed runtime resource**, analogous to a
Session or Channel. The engine owns the facility/registry/dispatcher, while
canonical repositories remain graph-scoped like sessions. It is not:

- a seventh Agent component;
- an Agent-owned goal loop;
- an LLM, planner, evaluator, or motivational faculty;
- a replacement for triggers, tools, plugins, sessions, or channels;
- a guarantee that an external side effect runs exactly once.

Terrarium owns the mechanics: identity, assignment, persistence, readiness,
delivery, retry, deduplication, lifecycle validation, permissions, recovery,
and observability. A creature owns the intellectual work: interpreting a Drive,
choosing actions, assessing progress, and proposing semantic outcomes.

The `/goal` feature is one **optional GoalPlugin composition** on top of the
generic Drive facility. A separately enabled Goal Drive registration supplies
Goal-kind schema/policy and bounded stable prompt guidance; GoalPlugin supplies
the human slash-command adapter and optional current-context UX. Ordinary
creature context, tools, and events let the model pursue it. Terrarium stores and
delivers the commitment without deciding whether the objective is true, wise, or
complete.

---

# 1. Problem and architectural fit

## 1.1 The capability we need

Some applications need a commitment that is more durable than one chat turn:

- "Keep investigating this incident until it is resolved or blocked."
- "Maintain inventory above the threshold."
- "Watch this migration and resume after process restart."
- "Complete this research objective across several plans and turns."
- "Follow up when a dependency becomes available."

Today, applications can approximate this with plugin state, scratchpads, timers,
commands, and custom orchestration. Those pieces prove that goal pursuit is
composable, but there is no canonical runtime owner for the cross-cutting
mechanics: durable identity, assignment, resume reconciliation, versioned
mutation, retry, and administrative inspection.

## 1.2 Why Drive is not an Agent component

KohakuTerrarium's creature components are irreducible operational roles:
Controller, Input, Trigger, Tool, Output, sub-agents, and plugins. A goal or
drive is intentional meaning. Many valid agents are reactive, conversational,
scheduled, rule-based, monitoring, homeostatic, or utility-oriented and have no
explicit persistent objective.

Persistent pursuit decomposes into existing mechanisms:

- state stores the commitment;
- an event wakes a creature;
- the controller interprets it;
- tools and sub-agents act;
- outputs report;
- policy constrains transitions;
- triggers or external signals make it ready again.

Adding `DriveModule` or `GoalRunner` to every Agent would mix a cognitive model
with the universal operational substrate. A creature must remain fully valid
with zero Drives.

## 1.3 Why Drive belongs in Terrarium

The missing work is runtime coordination, not reasoning. It has the same shape
as other Terrarium resources:

| Resource | Terrarium mechanically owns | Creature/application supplies meaning |
|---|---|---|
| Session | durable history, attachment, merge/split lineage | what remembered content means |
| Channel | identity, wiring, broadcast delivery | what messages mean and whether to act |
| **Drive** | identity, assignment, readiness, durable delivery, recovery | what the commitment means and how to pursue it |

Drive also needs lifecycle knowledge that Agent-local modules do not have:
creature start/stop/removal, graph membership, graph merge/split, session
attachment, remote ownership, and engine shutdown. Terrarium already owns those
facts and must coordinate them without using an LLM.

## 1.4 The non-intellectual runtime rule

Terrarium may answer deterministic questions:

- Does the Drive exist and is this revision current?
- Is its runtime status deliverable?
- Is its assignee present and running?
- Have its dependencies reached configured states?
- Is `not_before` in the past?
- Is the actor authorized for this mutation?
- Did a registered validator or verifier accept the proposal?
- Is this delivery stale, duplicated, over budget, or awaiting backoff?

Terrarium must never answer semantic questions such as:

- Is the user's objective actually achieved?
- Is this plan good?
- What should the creature do next?
- Is progress meaningful?
- Which evidence is persuasive?
- Should the user want this objective?

A creature, human, external service, or deterministic registered verifier may
propose or validate those conclusions. Terrarium only applies valid state
transitions.

---

# 2. Current and target architecture

## 2.1 Current composition-only shape

```text
 user / app
     |
     v
 command or custom code ---> plugin state / scratchpad / SessionStore
                                  |
 timer / input / channel --------+----> TriggerEvent ---> creature

 Missing canonical owner for:
 identity, assignment, CAS, resume reconciliation, durable delivery,
 retry/dead-letter, graph lifecycle, ACL, remote service parity.
```

This can implement a prototype, but each application invents a subtly different
and usually incomplete outer lifecycle.

## 2.2 Target shape

```text
 user / web / CLI / TUI / application
                    |
                    v
                  Studio
     settings + catalog + sessions + authorization
                    |
                    v
             TerrariumService
                    |
          +---------+----------+
          |                    |
          | local              | Laboratory APP transport
          v                    v
  Terrarium engine       Terrarium engine on worker
  (explicit Drive args)  (explicit Drive args resolved on that node)
          |                    |
          +---------+----------+
                    v
                DriveManager
     records + registry + repository + dispatcher
                    |
                    v
          public creature event ingress
                    |
                    v
             ordinary TriggerEvent
                    |
                    v
       creature Controller + tools + plugins
       (interpret, act, assess, propose)
```

The optional Laboratory hop does not change ownership. Studio remains the
management layer, Laboratory transports Studio/TerrariumService operations, each
execution node owns its local Terrarium, and the creature remains unaware of
Studio and Laboratory.

Drive does not bypass the creature's normal admission, serialization, plugin,
context, controller, tool, output, or session paths.

## 2.3 Ownership boundary

### Terrarium owns

- globally stable `drive_id` and monotonic `revision`;
- graph/creature scope and assignment records;
- deterministic lifecycle transition validation;
- dependency/readiness calculation;
- durable persistence and transactional outbox;
- physical delivery, retry, acknowledgement, and dead-letter state;
- stale revision and stale lifecycle-epoch suppression;
- reconciliation on start, stop, removal, reassignment, resume, and topology
  change;
- actor identity, capabilities, and audit records;
- service/local/remote/multi-node parity;
- engine-level structural events and metrics.

Studio/operator management owns settings persistence, registration selection,
and node-targeted runtime configuration. Those are not implied by Drive record
ownership or Terrarium graph privilege.

### Creature owns

- semantic interpretation of `kind`, `title`, `spec`, and presentation;
- planning and tool selection;
- side-effect execution;
- progress assessment and evidence gathering;
- deciding when to propose waiting, blocking, completion, or failure;
- recovery reasoning after an interrupted attempt;
- application-specific context and UX via ordinary creature plugins/tools.

### Application or Drive registration owns

- kind-specific schema validation;
- kind-specific deterministic readiness rules;
- transition constraints beyond the generic state machine;
- optional deterministic completion verification;
- event projection/presentation;
- bounded kind-specific prompt guidance;
- ACL policy beyond the framework defaults;
- scheduling policy, limits, and retention defaults.

## 2.4 Configuration and management ownership

The runtime mechanics belong to Terrarium, but the source of managed user
configuration belongs above it:

- **Terrarium is dependency-injected.** It accepts `drive_config`, concrete
  `drive_registrations`, and an optional `drive_store` through its Python
  constructors/factories. It never reads `~/.kohakuterrarium`, calls Studio, or
  discovers enabled registrations on its own.
- **Studio is the management owner.** CLI, TUI, web, desktop, and managed Python
  adapters ask Studio to load/validate the local/API settings state, discover
  installed Drive registrations, and construct or reconfigure Terrarium with
  explicit values. HTTP routes are adapters over the same Studio façade, not a
  separate settings owner.
- **Laboratory is an optional transport.** In lab-host mode Studio routes a
  node-targeted settings/runtime operation over Laboratory; the worker resolves
  registrations against that worker's installed packages and applies the
  resulting explicit values to its Terrarium.
- **Creature receives effects, not configuration ownership.** A creature sees
  the tools, prompt contribution, events, and authorized service operations
  resulting from its Terrarium's current Drive registry. It does not read the
  settings file or choose which registrations are globally enabled.
- **Terrarium recipes remain graph construction descriptions only.** They add
  creatures, declare channels, and wire edges. They do not configure the Drive
  runtime, select registrations, or create initial Drive records.

This follows the repository's dependency direction: lower layers do not import
higher layers. Programmatic users can bypass Studio and pass explicit objects;
managed user-facing surfaces go through Studio so local and remote behavior share
one source of management semantics.

---

# 3. Domain model

## 3.1 Identity and scope

Each Drive has an immutable `drive_id`. IDs are opaque, process-independent,
and never reused. Human-friendly names are metadata, not identifiers.

A Drive has exactly one canonical scope:

- **creature scope** — committed to one specific creature identity;
- **graph scope** — belongs to one graph and may be assigned to an eligible
  creature in that graph.

A Drive is never implicitly global to the whole process. Administrative list
operations may span graphs, but mutation always resolves one canonical record.

## 3.2 DriveRecord

```python
@dataclass(frozen=True)
class DriveRecord:
    drive_id: str
    kind: str
    schema_version: int
    revision: int

    title: str
    spec: dict[str, Any]
    presentation: dict[str, Any]
    metadata: dict[str, Any]

    scope_type: Literal["creature", "graph"]
    scope_id: str
    origin_scope_id: str

    status: DriveStatus
    status_reason: str | None
    terminal_evidence: dict[str, Any] | None

    priority: int
    not_before: datetime | None
    expires_at: datetime | None
    dependency_ids: tuple[str, ...]

    policy_name: str
    policy_options: dict[str, Any]

    created_by: ActorRef
    owner: ActorRef
    owner_scope: Literal["actor", "creature", "graph", "service"]
    created_at: datetime
    updated_by: ActorRef
    updated_at: datetime
    lifecycle_epoch: int
```

Rules:

- `kind` selects an enabled deterministic Drive registration. The core stores an
  opaque non-empty name; semantic operations fail closed if no compatible
  registration is enabled.
- `spec` is kind-owned semantic data. Core never interprets it.
- `presentation` is bounded model/user-facing material. It is patchable only by
  authorized presentation extensions and never carries canonical identity.
- `metadata` is non-authoritative application data and is size-limited.
- `created_by` is immutable provenance; `owner` is the current authority boundary
  for ordinary management. Creation through a creature tool defaults to
  `creature:<caller>` ownership; creation through the Goal plugin for a user
  defaults to `user:<identity>` ownership with the current creature as assignee.
  Ownership transfer changes `owner`, never `created_by`, and is explicit,
  authorized, and audited.
- `owner_scope` lets a service create a shared graph Drive without pretending
  that its assignee owns it.
- `revision` increments on every canonical mutation and is the CAS token.
- `lifecycle_epoch` increments whenever prior deliveries must become invalid,
  including reassignment, reactivation after terminal reopening (if allowed),
  or explicit reset.
- payloads must be serializable and obey configured size limits. Large evidence
  belongs in an artifact/session reference, not inline.

## 3.3 DriveStatus

```python
class DriveStatus(str, Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    WAITING = "waiting"
    BLOCKED = "blocked"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    RETIRED = "retired"
```

These are **runtime control states**, not Terrarium's semantic opinions.
`COMPLETED` means an authorized transition proposal passed configured policy;
it does not mean the engine reasoned about the world.

| Status | Deliverable? | Meaning at runtime |
|---|---:|---|
| `draft` | No | Exists but is not admitted for pursuit. |
| `active` | Yes, when ready | Eligible for delivery. |
| `waiting` | Not until deterministic wake condition | Temporarily awaiting time/dependency/external signal. |
| `blocked` | No by default | Requires actor intervention or policy-defined unblock. |
| `paused` | No | Explicitly suspended without declaring failure. |
| `completed` | No | Accepted completion proposal; terminal. |
| `failed` | No | Accepted unrecoverable failure; terminal. |
| `cancelled` | No | Explicitly abandoned; terminal. |
| `retired` | No | Historical tombstone/retention terminal. |

Generic transition graph:

```text
 draft ------> active <------ paused
   |             |  ^            ^
   |             |  |            |
   +-> cancelled |  +-- waiting -+
                 |       |
                 +-----> blocked
                 |
                 +-----> completed
                 +-----> failed
                 +-----> cancelled

 completed / failed / cancelled ---> retired
```

Additional transitions require enabled registration policy. Reopening a terminal
Drive is forbidden by default; applications should create a successor Drive with
`metadata.parent_drive_id`. If an enabled registration explicitly allows reopen,
the repository increments `lifecycle_epoch` and records an audit event.

## 3.4 DriveAssignment

```python
@dataclass(frozen=True)
class DriveAssignment:
    drive_id: str
    assignment_id: str
    revision: int
    lifecycle_epoch: int

    assignee_creature_id: str | None
    assignee_graph_id: str
    assignment_state: Literal["unassigned", "assigned", "orphaned"]
    lease_owner: str | None
    lease_expires_at: datetime | None

    assigned_by: ActorRef
    assigned_at: datetime | None
    updated_at: datetime
```

- A Drive has at most one active assignee in v1.
- A creature-scoped Drive's assignee is fixed to its scoped creature while that
  identity exists; removal makes it orphaned rather than silently retargeting.
- A graph-scoped Drive may be unassigned or explicitly assigned to one graph
  member.
- Selection is deterministic. Core v1 does not ask an LLM to choose an assignee.
- `lease_owner` is a runtime dispatcher/writer lease, not an intellectual owner.
  It prevents two nodes from concurrently dispatching the same assignment.

## 3.5 DriveDelivery

```python
@dataclass(frozen=True)
class DriveDelivery:
    delivery_id: str
    drive_id: str
    drive_revision: int
    lifecycle_epoch: int
    assignment_id: str
    assignee_creature_id: str

    reason: Literal[
        "activated", "ready", "retry", "resume", "recovery",
        "reassigned", "dependency_ready", "manual_wake"
    ]
    state: Literal[
        "pending", "claimed", "admitted", "acknowledged",
        "retry_wait", "dead_letter", "superseded"
    ]
    attempt: int
    available_at: datetime
    claimed_at: datetime | None
    admitted_at: datetime | None
    acknowledged_at: datetime | None
    last_error: str | None
    created_at: datetime
```

There is at most one nonterminal logical delivery for a tuple of:

```text
(drive_id, lifecycle_epoch, drive_revision, assignment_id, readiness_generation)
```

A new Drive revision supersedes older pending deliveries. A delivery's physical
transport can occur more than once; the logical key prevents stale work from
being treated as current.

## 3.6 ActorRef and authorization

All mutations carry an actor. The runtime derives it from the trusted ingress
(user/session identity, service credential, or `ToolContext` creature), rather
than trusting an arbitrary actor string supplied by command/tool arguments:

```text
user:<identity> | service:<identity> | creature:<creature_id> |
plugin:<package/name> | system:terrarium
```

Core capabilities:

- `drive.read` — inspect visible Drives;
- `drive.create_self` — create a Drive owned by the caller and scoped/assigned to
  the caller (baseline capability for every creature hosted by a Terrarium whose
  Drive runtime is enabled);
- `drive.create_graph` — create a graph-owned or other-actor-owned Drive;
- `drive.update_owned` — patch a Drive the caller owns;
- `drive.manage_assigned` — report and request allowed transitions on a Drive
  assigned to the caller but owned by somebody else;
- `drive.assign` — assign/reassign/unassign;
- `drive.transition` — pause/resume/wait/block/cancel;
- `drive.propose_terminal` — propose complete/fail;
- `drive.verify_terminal` — approve terminal proposal when required;
- `drive.transfer_owner` — move the ownership boundary;
- `drive.admin` — force repair, dead-letter replay, retirement.

Default framework policy uses **owner/assignee capability**, not an ambiguous
"authorized creature" class:

- **Every creature hosted by a Drive-enabled Terrarium, privileged or not, may
  create and manage its own creature-scoped Drives.** Such a Drive defaults to
  `owner=creature:<caller>`, `scope_type="creature"`, and the caller as assignee.
- An owner creature may read, update, pause/resume/wake/cancel, report progress,
  and propose terminal transitions for its own Drive, subject to enabled
  registration policy.
- Assignment is not ownership. A creature assigned a Drive owned by a user,
  service, plugin, graph, or different creature may read the authorized view,
  report progress, set waiting/blocked when permitted, and propose terminal
  transitions; it may not rewrite/cancel/reassign/retire that Drive merely
  because it is the assignee.
- Privileged creatures additionally receive graph-scoped create, assignment,
  reassignment, owner-transfer, and administrative rights within their graph.
- Studio/application operators may be granted all capabilities.
- User-created Drives remain user-owned unless an explicit ownership transfer
  occurs. A Goal plugin acts with the authenticated user's actor when processing
  `/goal`, not with unrestricted plugin authority.
- A creature cannot create or assign arbitrary cross-graph Drives, take over a
  foreign-owned Drive, forge an actor, or directly write repository tables.
- Registration policy and ACL roles may narrow these defaults. Widening requires
  an explicit capability grant and audit record; it may never happen silently.

Authorization is evaluated on every mutation from actor, owner, assignee, scope,
operation, and enabled registration policy. It is not decided by whether a tool
happens to be registered. Tool injection exposes an operation; `DriveManager`
remains the authoritative enforcement point.

---

# 4. Lifecycle and transition protocol

## 4.1 Mutation contract

Every write uses optimistic concurrency:

```python
# Internal/trusted manager call: ActorRef was derived by the ingress adapter.
await manager.update_drive(
    drive_id,
    patch,
    expected_revision=current_revision,
    actor=actor,
    idempotency_key=request_id,
)
```

- A missing or stale `expected_revision` raises `DriveConflictError` unless the
  method is explicitly append-only (for example, `report_progress`).
- Reusing an `idempotency_key` with the same normalized operation returns the
  original result.
- Reusing it with different content raises `DriveIdempotencyConflictError`.
- Mutation, audit entry, required delivery/outbox row, and revision increment
  commit atomically.

## 4.2 Terminal proposals

Completion and failure use a proposal rather than allowing the model to write a
terminal status directly:

```text
creature/tool -> propose_transition(completed, evidence)
              -> authorization
              -> enabled registration validator
              -> optional required verifier(s)
              -> atomic transition or rejection
```

Verifier modes:

- `none` — authorized proposal is accepted;
- `actor` — only specified actor classes may finalize;
- `extension` — named deterministic verifier must approve;
- `two_party` — proposer and distinct approver are required.

A verifier may inspect deterministic state or call a declared external service.
It must not call the creature's LLM through Terrarium. Missing required
validators/verifiers fail closed.

## 4.3 Progress and evidence

Progress is append-only observation, not canonical state-machine truth:

```python
@dataclass(frozen=True)
class DriveProgress:
    progress_id: str
    drive_id: str
    actor: ActorRef
    summary: str
    evidence: dict[str, Any]
    created_at: datetime
```

Progress does not increment the Drive revision unless the enabled registration
policy reduces it into canonical fields. It is audited, retained by policy, and
can be surfaced in a bounded Drive context.

## 4.4 Waiting and readiness

A waiting Drive may include one or more deterministic wake conditions:

- `not_before` timestamp;
- dependency Drive terminal/status predicate;
- named external signal token;
- enabled registration readiness function;
- manual wake by an authorized actor.

When a condition becomes true, DriveManager atomically moves the Drive to
`active` (or leaves it `waiting` but creates the next readiness generation,
according to enabled registration policy) and enqueues delivery. The manager
does not infer readiness from free-form prose.

---

# 5. Delivery semantics

## 5.1 Ordinary TriggerEvent ingress

A Drive delivery becomes a normal event:

```python
TriggerEvent(
    type="drive_ready",                 # or drive_resume / drive_recovery
    content="",                         # semantic payload stays structured
    context={
        "drive_id": drive.drive_id,
        "drive_kind": drive.kind,
        "drive_revision": drive.revision,
        "lifecycle_epoch": drive.lifecycle_epoch,
        "delivery_id": delivery.delivery_id,
        "assignment_id": assignment.assignment_id,
        "delivery_reason": delivery.reason,
        "drive": projected_bounded_view,
    },
    prompt_override=projected_prompt,
    stackable=False,
)
```

The projection contains only the authorized, size-bounded view. Canonical state
is fetched through the Drive service/tool if needed. Event type and prompt are
kind-projectable, but identity, revision, assignment, and epoch are framework
fields and cannot be patched.

A public engine/creature ingress must be used. DriveManager must not call the
private `Agent._process_event()` method.

## 5.2 Admission and acknowledgement

Physical dispatch and logical acknowledgement are separate:

1. Repository transaction creates a pending delivery/outbox row.
2. Dispatcher claims it with a lease.
3. It verifies current revision, epoch, assignment, status, readiness, and
   creature availability.
4. It calls public creature event ingress.
5. If ingress accepts the event, delivery becomes `admitted`.
6. When the corresponding creature turn reaches a terminal result, delivery
   becomes `acknowledged` with outcome metadata.
7. If process death occurs between any steps, the lease expires and
   reconciliation retries or supersedes the row.

`acknowledged` means the event's turn settled. It does **not** mean the Drive is
complete and does not prove external side effects happened exactly once.

## 5.3 Delivery guarantee

The guarantee is:

> Physical Drive event delivery is **at least once**. Processing is logically
> deduplicated by delivery ID, Drive revision, lifecycle epoch, assignment ID,
> and readiness generation.

Exactly-once side effects are impossible to promise across model/tool/external
systems. Tools handling side effects should use their own idempotency keys;
Drive delivery context exposes `delivery_id` for that purpose.

## 5.4 Stale and duplicate suppression

Before admission, reject/supersede a delivery when:

- Drive no longer exists or is terminal/non-deliverable;
- `drive_revision` is not current;
- `lifecycle_epoch` is not current;
- assignment ID or assignee changed;
- dependency/readiness generation changed;
- delivery already reached `admitted` or `acknowledged` and policy forbids
  another attempt;
- creature has already recorded this logical delivery as admitted.

A creature-side bounded dedupe cache is useful for fast rejection, but the
repository is authoritative.

## 5.5 Ordering and fairness

Per assignee, DriveManager uses a deterministic scheduler:

```text
available_at ASC,
priority DESC,
last_delivered_at ASC,
created_at ASC,
drive_id ASC
```

Rules:

- only one new Drive event is admitted to a creature at a time in v1;
- `stackable=False` prevents a Drive from being folded into an unrelated
  in-flight turn;
- user input already accepted by the Agent is not preempted;
- on cold start/resume, restoration completes first, then explicit startup
  trigger, then Drive reconciliation;
- Drive reconciliation waits for session/state attachment and startup trigger
  completion;
- when several Drives are ready, scheduler order applies;
- after `max_consecutive_drive_turns` (default 3), Drive dispatch yields one
  scheduler opportunity to queued user/channel/trigger work;
- a per-Drive cooldown and exponential retry backoff prevent hot loops;
- starvation age may raise effective priority up to a configured ceiling.

The Agent remains the single-turn serializer. DriveManager schedules admission;
it does not introduce a second reasoning loop.

## 5.6 Retry, backpressure, and dead letter

Default retry policy:

- transient ingress/runtime failure: exponential backoff with jitter;
- stopped/unavailable assignee: no failure count; await lifecycle reconciliation;
- invalid/stale delivery: supersede, never retry;
- policy/projection failure: fail closed, retry only if classified transient;
- repeated turn errors: retry up to kind/Drive limit, then `dead_letter` the
  delivery and transition Drive to `blocked` by default.

Backpressure controls:

- maximum pending deliveries per graph and per creature;
- maximum active Drives per assignee;
- bounded event projection size;
- bounded progress/event retention;
- dispatcher concurrency limit;
- dead-letter inspection and authorized replay.

When a limit is exceeded, creation/activation fails explicitly or the Drive is
left active-but-undelivered with an observable `backpressured` condition. The
runtime must not silently drop it.

---

# 6. Lifecycle reconciliation and failure behavior

## 6.1 Creature stop and restart

If an assigned creature stops while a Drive is active:

- no Drive event is processed while stopped;
- canonical Drive and assignment remain durable;
- an unadmitted delivery returns to pending after claim expiry;
- an admitted-but-unacknowledged delivery is marked uncertain;
- on start, after the restoration barrier, DriveManager reconciles assignments;
- still-current active/ready Drives are reintroduced through `drive_resume` or
  `drive_recovery` events.

For uncertain prior attempts, the event must explicitly say:

> A previous attempt may have executed side effects. Inspect current state and
> reconcile before repeating actions. Use the delivery ID as an idempotency key
> where supported.

It must not instruct blind replay.

## 6.2 Creature removal

Removal is permanent identity loss, not a temporary stop:

| Drive scope/policy | Result |
|---|---|
| Creature-scoped | assignment becomes `orphaned`; Drive becomes `blocked` unless enabled registration says cancel/fail |
| Graph-scoped, manual assignment | assignment becomes `unassigned`; Drive remains active but not ready for delivery |
| Graph-scoped, deterministic auto-assign | select eligible graph member and increment assignment revision/epoch |
| Explicit `on_assignee_removed=cancel` | transition to `cancelled` |

No default silently assigns semantic work to a different creature.

## 6.3 Reassignment

Reassignment is atomic:

1. validate scope and target eligibility;
2. increment Drive revision and lifecycle epoch;
3. supersede all old-assignment pending/claimed deliveries;
4. write new assignment and `reassigned` outbox row;
5. deliver only after commit.

If the old creature is mid-turn, its eventual result is recorded as stale and
cannot mutate the current Drive unless a policy explicitly accepts late evidence.

## 6.4 Engine shutdown and process crash

Graceful shutdown:

- stop claiming new deliveries;
- let admitted turns settle up to the shutdown deadline;
- release dispatcher leases;
- durably flush repository/outbox before closing;
- never mark an unsettled Drive complete merely because the engine stopped.

Crash recovery:

- expired claims are reclaimed;
- admitted without acknowledgement becomes uncertain/recovery delivery;
- current revision/epoch checks suppress obsolete rows;
- audit history makes every replay explainable.

## 6.5 Resume restoration barrier

The current runtime may start a creature before graph session attachment in
some construction paths. Drive requires an explicit barrier:

```text
construct creature
-> restore conversation/scratchpad/plugin/session state
-> attach graph SessionStore and DriveRepository
-> replay runtime topology
-> start creature
-> complete startup trigger
-> mark creature restoration-ready
-> reconcile Drives
```

No Drive may be delivered before this barrier. This prevents pursuit against an
empty conversation or partially restored runtime.

## 6.6 Graph merge

Drive identity does not change during a merge.

- Creature-scoped Drives follow their creature into the surviving graph.
- Graph-scoped Drives from both graphs move to the surviving graph.
- Assignments to surviving creatures remain assigned.
- Dependency IDs remain global IDs and are revalidated.
- ID collision is a corruption error; IDs are globally unique and must never be
  remapped silently.
- Two persisted repositories are merged transactionally into one canonical
  repository with lineage metadata and audit preservation.
- Dispatcher leases are invalidated; the survivor reconciles all ready Drives.

If both source graphs were ephemeral, their in-memory Drive stores union. If one
was persistent and the other ephemeral, merge requires an explicit policy:
`promote_ephemeral` (default when autosession can create a successor store) or
reject. The operation must not quietly lose ephemeral Drives.

## 6.7 Graph split

Graph-scoped Drives cannot be blindly duplicated: that would create two
canonical commitments with the same ID. Split uses deterministic placement:

1. creature-scoped Drive follows its scoped creature;
2. graph-scoped assigned Drive follows its assignee's child graph;
3. graph-scoped unassigned Drive follows `split_policy`:
   - `anchor:<creature_id>` — follow the child containing the anchor;
   - `largest_component` — deterministic size, then graph-ID tie-break;
   - `orphan` — move to a runtime orphan scope for administrator action;
   - `clone` — create new child Drive IDs with `parent_drive_id`; never duplicate
     the original ID;
4. dependencies that now cross graphs remain references but cannot deliver if
   policy disallows cross-graph dependencies; such Drives become blocked with
   an explicit reason.

Repository movement and new outbox rows commit with split bookkeeping. Each
Drive has one canonical post-split owner.

## 6.8 Session fork/branch

Conversation/session branching is not automatically Drive branching. Default:
Drive remains attached to the live runtime graph, while a conversation fork
only changes conversational history. An explicit `fork_drives=True` operation
may clone Drives with new IDs and lineage. This avoids two branches mutating the
same commitment accidentally.

---

# 7. Persistence and transactional repository

## 7.1 Persistence modes

Drive supports two explicit modes:

| Engine/graph setup | Drive behavior |
|---|---|
| SessionStore/autosession attached | Durable; resumes after process restart. |
| No session and no separate Drive repository | In-memory only; survives creature stop but not engine/process shutdown. |
| Explicit `drive_store=` | Durable independently of conversation session, for service/daemon applications. |

`drive_store=` accepts either a repository/factory that can provide graph-scoped
repositories or an explicitly single-graph repository bound by the caller; one
mutable repository is never blindly shared across disconnected graphs. Autosession
creates/attaches the graph's Drive repository before restoration readiness.

Creation APIs return `durability: "persistent" | "ephemeral"`. Constructor or
runtime reconfiguration validation rejects a persistence requirement when no
persistent backend can be resolved; recipe parsing is not involved.

## 7.2 Repository requirements

`DriveRepository` is a narrow engine resource, not arbitrary plugin state:

```python
class DriveRepository(Protocol):
    async def transaction(self) -> DriveTransaction: ...
    async def get(self, drive_id: str) -> DriveRecord | None: ...
    async def list(self, query: DriveQuery) -> tuple[DriveRecord, ...]: ...
    async def claim_deliveries(self, owner: str, limit: int) -> tuple[DriveDelivery, ...]: ...
    async def watch_outbox(self) -> AsyncIterator[DriveOutboxEntry]: ...
```

The transaction must atomically commit:

- current Drive row;
- assignment row;
- progress/audit row where applicable;
- delivery/outbox row;
- idempotency record;
- revision/epoch change.

Existing `SessionStore.append_event()` caching alone does not provide this
contract. Implementation should add dedicated tables/transaction support (or a
Drive repository over the same SQLite file), rather than treating
`SessionStore.state` or plugin state as authoritative.

## 7.3 Suggested persistent tables

```text
drives              drive_id -> current materialized DriveRecord
drive_assignments   drive_id -> current DriveAssignment
drive_deliveries    delivery_id -> DriveDelivery
drive_audit          monotonic audit_id -> immutable mutation record
drive_progress       progress_id -> immutable progress record
drive_idempotency    (actor, key) -> operation hash + result
drive_outbox         outbox_id -> undispatched structural event/delivery intent
drive_dead_letters   delivery_id -> failure snapshot
```

All tables share the backing database transaction. Audit/outbox rows are
append-only. Current rows are materialized for fast reads.

## 7.4 Retention

Defaults are configurable per enabled Drive registration:

- current non-retired Drive records: retained;
- terminal Drive records: 90 days, then eligible for `retired`/archive;
- audit: retained with session/store unless administrator compacts;
- progress: bounded by count/age, with summaries or artifact references;
- acknowledged deliveries: 30 days;
- superseded deliveries: 7 days;
- dead letters: retained until explicit resolution or 90 days.

Compaction must preserve final record, lineage, terminal evidence hash, and
audit proof. It must never remove data still referenced by an active Drive.

---

# 8. Drive registrations, enablement, and creature plugins

## 8.1 Drive registration contract

New Drive **instances** may be created dynamically. New executable Drive
**kinds/policies** come from explicit **Drive registrations**; an LLM may not
generate arbitrary code for Terrarium to execute.

A registration is a runtime extension object, not an Agent plugin and not a
recipe field:

```python
class DriveRegistration(Protocol):
    name: str                  # stable globally unique registration id
    kind: str                  # DriveRecord.kind served by this registration
    schema_version: int

    def validate_spec(self, spec: dict[str, Any]) -> None: ...
    def validate_transition(self, before, proposal, context) -> None: ...
    def readiness(self, drive, dependencies, now) -> Readiness: ...
    def project_event(self, drive, assignment, reason) -> DriveProjection: ...
    def verify_terminal(self, proposal, context) -> VerificationResult: ...
    def prompt_contribution(self) -> str | None: ...
```

The concrete contract may split policy, projection, verifier, and prompt roles
into smaller protocols, but the registration descriptor must identify:

- stable registration and Drive-kind names;
- schema version and supported migration range;
- package source and an import target resolvable by the package loader (for
  example `module` + `class`, following current extension conventions), plus
  description;
- deterministic lifecycle roles and whether each role is required or optional;
- bounded prompt contribution and presentation metadata;
- option schema/defaults and compatibility requirements.

Requirements:

- deterministic for identical inputs, except declared external verifier I/O;
- no direct repository writes;
- no event dispatch;
- no LLM access through Terrarium;
- bounded runtime, prompt, and payload output;
- versioned name/schema with migration support.

The framework ships a built-in `generic` registration providing opaque-spec
behavior and manual terminal proposals. A `goal` registration may be
package-provided or later built in, while `/goal` remains the optional
GoalPlugin contribution described in §11.

## 8.2 Discovery is separate from enablement

Following the repository's existing collision-aware package extension pattern,
installed packages declare a dedicated `drive_registrations:` manifest slot
rather than pretending a registration is an Agent plugin:

```yaml
drive_registrations:
  - name: goal
    kind: goal
    module: kt_biome.drive.goal
    class: GoalDriveRegistration
    description: Durable objective pursuit policy
```

Package scanning and the Studio catalog report **available** registrations. The
catalog descriptor scan must not import registration implementation modules
merely to list Settings. Code is imported/instantiated only while resolving an enabled
registration (or during an explicit validate/apply action), under the same
collision and typed-error contract. Installed registrations are never
automatically enabled.

Rules:

- built-in and package registrations share one collision-checked namespace;
- duplicate `name` is always a hard validation error. Conflicting `kind`
  ownership is a hard error in the enabled registry and is surfaced as a catalog
  conflict before apply even when neither entry is currently enabled;
- a package must be importable on the node whose Terrarium will run it;
- installed-but-disabled registrations are discoverable in Settings from
  manifest metadata but are not imported into the runtime registry and
  contribute no prompt;
- programmatic callers may pass registration instances directly without a
  package manifest;
- serialized settings identify registrations by stable name plus options, never
  by pickled Python objects.

## 8.3 Explicit Terrarium constructor surface

The core Python contract is explicit dependency injection:

```python
engine = Terrarium(
    session_dir="runs/",
    drive_config=DriveRuntimeConfig(
        enabled=True,
        max_active_per_creature=8,
        max_pending_per_graph=100,
        max_consecutive_drive_turns=3,
        retry=DriveRetryConfig(max_attempts=5),
    ),
    drive_registrations=[GenericDriveRegistration(), GoalDriveRegistration()],
    drive_store=None,
)

engine = await Terrarium.from_recipe(
    "team.yaml",
    drive_config=drive_config,
    drive_registrations=registrations,
)
engine = await Terrarium.resume(
    "run.kohakutr",
    drive_config=drive_config,
    drive_registrations=registrations,
)
```

`from_recipe`, `resume`, and `with_creature` forward the same explicit engine
arguments to `Terrarium(...)`; the recipe object itself remains unchanged. The
same rule applies to compose helpers that mint a private Terrarium.

Constructor rules:

- `drive_config=None` means the Drive runtime is disabled and creates no manager,
  tools, prompt, or dispatcher;
- `drive_config.enabled=True` with no supplied registrations fails validation;
  the low-level engine never scans packages or silently invents an enable set.
  A documented convenience helper may return
  `[GenericDriveRegistration()]`, but the caller still passes that explicit
  value;
- `drive_registrations` is normalized and collision-checked before creatures can
  start;
- `drive_store` overrides session-coupled storage when supplied;
- invalid configuration fails at engine construction rather than after a Drive
  is already active;
- programmatic callers retain full control and never need a local settings file.

## 8.4 Studio-managed settings and launch resolution

For `kt-cli`, `kt-tui`, web, desktop, and HTTP usage, Studio owns the managed
configuration file under `config_dir()` (normally
`~/.kohakuterrarium/drive-settings.yaml`). It must not reuse the launcher's
`app-settings.json`, which is update/launcher state.

Illustrative schema:

```yaml
schema_version: 1
runtime:
  enabled: true
  max_active_per_creature: 8
  max_pending_per_graph: 100
  max_consecutive_drive_turns: 3
  dispatcher_concurrency: 4
  retry:
    max_attempts: 5
    initial_backoff_s: 2
    max_backoff_s: 300
  retention:
    terminal_days: 90
    acknowledged_delivery_days: 30
registrations:
  generic:
    enabled: true
    options: {}
  goal:
    enabled: false
    options:
      completion_verifier: actor
```

Studio provides a typed resolver such as:

```python
spec: DriveRuntimeSpec = studio.identity.drives.resolve_runtime(node="_host")
engine = Terrarium(
    session_dir=session_dir,
    drive_config=spec.config,
    drive_registrations=spec.registrations,
    drive_store=spec.store,
)
```

The exact namespace may be `studio.identity.drives` or a dedicated Studio
settings façade, but these semantics are locked:

- the file stores user/operator selection and serializable options, not live
  registration instances or Drive records;
- Studio validates settings against the catalog available on the target node;
- omitted settings use documented defaults; the initial managed-file default is
  `runtime.enabled: false` with registrations disabled unless the user/operator
  explicitly enables them. Malformed settings produce typed validation errors
  and do not silently enable code;
- API routes and the web Settings panel delegate to Studio rather than editing
  arbitrary files directly;
- `kt config path/show/edit` may expose the same canonical file, but raw editor
  save only persists validated configuration; live application is a separate
  typed Studio operation with an explicit result. Rich CLI/TUI Settings use that
  same Studio store/apply contract;
- registration availability, enabled state, load error, schema, source package,
  and restart/live-apply status are exposed as one management DTO;
- settings updates use optimistic concurrency (`revision` or content hash), and
  atomic save/apply returns the committed settings revision so two admin panels
  cannot silently overwrite each other;
- Drive records remain in Drive repositories/session stores, never in the
  settings file.

### Scope

The initial managed scope is **per execution node/config home**, not per recipe
and not per creature. Programmatic explicit arguments are per engine and may
intentionally differ from managed node defaults:

- standalone CLI/TUI/web uses that process's `KT_CONFIG_DIR`;
- in L4 multi-user mode, runtime policy is operator-managed and shared by
  default at `config_dir()/drive-settings.yaml`; each per-user `EnginePool`
  engine receives a fresh immutable resolution of that shared policy while its
  Drive records/session repository remain per-user. A future explicit
  per-user-override feature may use `users/<id>/drive-settings.yaml`, but v1 must
  not infer that scope from UI preferences or silently let ordinary users change
  executable registration enablement;
- lab-host settings routes accept a target node. Host settings configure only a
  real host Terrarium; they must never configure the agent-free coordination
  engine as though it were an execution runtime;
- worker settings live in that worker's `KT_CONFIG_DIR` and are exposed through a
  dedicated node-targeted `studio.settings` adapter reachable as a
  `Studio.nodes[node_id]` management subservice (for example
  `.settings.drives`), parallel to the existing per-node runtime/files/identity/
  catalog surfaces. It should not overload `studio.identity`, whose existing
  host/worker credential direction has different security semantics;
- a host may offer a deliberate “copy/apply these settings to node” operation,
  but it does not pretend that host-installed registration code exists remotely.

## 8.5 End-to-end hierarchy and propagation

Managed flows must respect the actual hierarchy.

### Standalone managed surface

```text
user -> web/CLI/TUI adapter
     -> Studio settings/catalog
     -> resolve DriveRuntimeSpec
     -> Terrarium(drive_config=..., drive_registrations=...)
     -> creature injection
```

Studio-backed constructors and bootstraps must propagate the resolved arguments
to every engine they create, including the API singleton, per-user `EnginePool`,
`Studio()` when it owns an engine, `Studio.from_recipe`, `Studio.with_creature`,
Studio resume, and `kt run`/`kt-cli`/`kt-tui`.

### Programmatic surface

```text
application -> constructs DriveRuntimeConfig + registration instances
            -> Terrarium(...explicit args...)
            -> optional Studio(engine=engine)
```

Passing an existing engine to Studio never overwrites its explicit runtime with
global settings. A programmatic caller may call a public reconfiguration method
intentionally, but no implicit file read occurs.

### Laboratory surface

```text
user -> host Studio/API Settings (target node selected)
     -> Laboratory `studio.settings` APP request
     -> worker-side Studio settings adapter reads/writes worker config home

user -> host Studio session/spawn operation
     -> MultiNodeTerrariumService
     -> Laboratory `terrarium.runtime` request
     -> worker Terrarium already configured from that worker's resolved settings
     -> creature
```

A lab worker constructs its Terrarium from its local Studio settings resolver at
worker boot. Settings updates route to that worker and then either reconfigure
its live Terrarium or return `restart_required`; the host's coordination engine
is not the Drive home for worker creatures. `TerrariumService` remains the only
runtime-control surface Studio uses, and Drive operations route to the worker
that owns the graph/Drive.

## 8.6 Enable, disable, and live reconfiguration

Runtime configuration has two levels:

1. `runtime.enabled` controls whether the Terrarium owns a DriveManager and
   injects generic Drive capabilities at all.
2. each registration's `enabled` flag controls whether its kind can be created,
   validated, projected, scheduled, and represented in prompt guidance.

A public `DriveRuntimeSpec` value groups the resolved `DriveRuntimeConfig`,
concrete registration instances, graph-repository provider/persistence selection,
source revision, and target node for management/service plumbing. It is an
in-process value only;
Laboratory wire DTOs carry serializable registration names/options and runtime
config, and the worker resolves them into its own `DriveRuntimeSpec`.

Initial implementation must provide an explicit result for a settings change:

```text
applied_live | restart_required | rejected
```

V1's minimum acceptable live behavior is registration **enablement plus prompt
refresh** when it can be done atomically. Disabling a registration or the whole
runtime may conservatively return `restart_required` if symmetric tool removal,
in-flight fencing, active-record suspension, or distributed propagation is not
yet proven. The UI must never equate “saved for next start” with “running now.”

Required behavior:

- enabling a registration loads and validates it before publishing a new
  immutable registry snapshot;
- settings file save and live runtime application are a two-phase management
  operation: validate/resolve first, then atomically swap the engine snapshot.
  If live apply fails, the file may remain the desired next-start configuration
  but the response must report the running revision unchanged plus
  `restart_required`/`rejected`; UI must show desired versus running state;
- new creatures receive the new tool/prompt view immediately;
- existing creatures refresh their bounded prompt contribution after a
  successful registry swap;
- disabling removes the registration's prompt contribution and prevents new
  creates/updates that require it;
- generic Drive tools may remain registered while any runtime registration is
  enabled because authorization and kind availability remain manager-enforced;
- disabling the entire runtime for a live engine with nonterminal Drives is
  rejected unless the caller first pauses/migrates them or explicitly chooses a
  safe drain-and-restart operation;
- if tool removal is required, implementation must add a symmetric
  `Agent.remove_tool()` path covering registry, executor, native schema/prompt,
  and in-flight-call behavior. Until that exists, settings must report
  `restart_required` rather than leave a stale executable tool;
- registration changes are serialized with Drive mutation/dispatch so no request
  observes a half-replaced registry.

### Persisted Drives whose registration is disabled or unavailable

Existing records are never deleted or semantically rewritten merely because a
registration is disabled. Registration availability is a derived runtime
condition (`DriveAvailability`) and structural event/audit annotation, not a new
semantic `DriveStatus` and not a reason to consume an arbitrary revision.

- records remain listable and administratively pausable/cancellable/retirable;
- derived availability is `registration_disabled`,
  `registration_unavailable`, or `registration_incompatible`, and no delivery is
  admitted;
- semantic spec edits, readiness evaluation, projection, or terminal
  verification requiring that registration fail closed;
- re-enabling the compatible registration clears the condition and reconciles
  current active records;
- an incompatible schema version requires an explicit migration before delivery;
- generic read/status APIs and saved-session viewers remain usable.

This is distinct from GoalPlugin disablement: disabling the `goal` Drive
registration suspends Goal-kind runtime semantics, while disabling GoalPlugin
only removes `/goal` and its creature-plugin UX.

## 8.7 Prompt composition from enabled registrations

The permanent Drive prompt is derived from the Terrarium's **current enabled
registration snapshot**, not from installed packages and not from active Drive
records. The snapshot stores normalized contribution text/metadata at
registration load time; prompt rendering does not execute arbitrary registration
code on every turn.

A small internal `DriveRuntimePromptPlugin` may reuse
`BasePlugin.get_prompt_content(PluginContext)` so the existing prompt aggregator
and refresh path remain canonical. It contributes:

1. one bounded generic Drive contract when the runtime is enabled;
2. deterministic, bounded contributions from enabled registrations, ordered by
   stable registration name;
3. only guidance applicable to capabilities actually injected into that
   creature.

It must not dump every current Drive into the system prompt. Current records
arrive through Drive events and `drive_status`. Registration prompt text has a
per-registration and aggregate byte budget; failure of an optional prose
contribution logs and omits that prose, while failure to load required runtime
policy keeps the registration disabled.

## 8.8 Operation pipeline and failure policy

Canonical operation pipeline:

```text
request
-> authenticate actor
-> core ACL
-> resolve enabled registration       [required, fail closed]
-> kind schema validator              [required, fail closed]
-> registered policy validators       [required, fail closed]
-> canonical transition calculation
-> optional presentation decorators   [optional, fail open]
-> atomic repository commit + outbox
-> observers                          [optional, fail open]
```

For terminal transitions, required verifiers run before commit and fail closed.
Observers run after commit and cannot roll it back.

| Registration role | Failure behavior |
|---|---|
| Required loader/schema validator | Registration unavailable; reject creation/update; fail closed. |
| ACL/transition validator | Reject mutation; fail closed. |
| Required terminal verifier | Leave proposal uncommitted; fail closed. |
| Readiness calculator | Mark Drive registration-error/blocked; no delivery. |
| Event projector | Retry if transient; dead-letter/block after limit. |
| Prompt/presentation decorator | Log and use prior safe contribution/projection; fail open. |
| Observer/metrics sink | Log and continue; fail open. |

## 8.9 Creature plugins and plugin-contributed user commands

Drive registrations and Agent plugins are deliberately separate. Registrations
supply deterministic Terrarium runtime policy. Ordinary Agent plugins may:

- add bounded creature-specific Drive context through
  `get_prompt_content(PluginContext)`;
- rewrite presentation prose in `pre_llm_call`;
- expose Drive-backed runtime services to tools;
- observe incoming Drive events and turn outcomes;
- contribute user-facing slash commands once the seam below exists;
- adapt a command/UI to public Drive service calls.

They may not change canonical identity fields, write Drive storage, acknowledge
or dispatch deliveries directly, or serve as fail-open lifecycle authority.

`/goal` requires a real **user command**, not a model-facing controller command.
The existing `BasePlugin.contribute_commands()` contributes `##name##`
controller commands and is the wrong protocol. Add:

```python
class BasePlugin:
    def contribute_user_commands(self) -> dict[str, BaseUserCommand]:
        return {}
```

The Agent user-command registry aggregates built-ins, package-declared
`user_commands:`, constructor-injected commands, and active plugin contributions
with explicit collision rules. It refreshes CLI/TUI/web inventories when a
plugin is enabled, disabled, added, or removed.

GoalPlugin uses this hook for `/goal`. It resolves the authenticated user and
focused creature/Terrarium service from trusted context and calls public Drive
APIs. It owns no record, queue, scheduler, repository, or Drive registration.
Disabling GoalPlugin removes `/goal` and GoalPlugin prose but leaves Goal-kind
Drives governed by whether the separate `goal` registration is enabled.

---

# 9. Public APIs

## 9.1 Python engine API

Illustrative target surface for trusted embedded Python callers. HTTP, UI,
plugin-command, and creature-tool adapters derive `actor` from authenticated
context and do not accept a forgeable actor payload:

```python
# Creation / reads
drive = await engine.create_drive(
    graph,
    kind="generic",
    title="Watch the deployment",
    spec={"instruction": "Monitor until stable"},
    scope="graph",
    owner=actor,
    assignee=worker,
    actor=actor,
    idempotency_key=req_id,
)
drive = await engine.get_drive(drive_id)
drives = await engine.list_drives(graph=graph, status={"active", "waiting"})

# Mutation / assignment
drive = await engine.update_drive(drive_id, patch, expected_revision=7, actor=actor)
await engine.assign_drive(drive_id, worker, expected_revision=8, actor=actor)
await engine.unassign_drive(drive_id, expected_revision=9, actor=actor)
await engine.transfer_drive_owner(
    drive_id, new_owner, expected_revision=10, actor=actor
)
await engine.transition_drive(drive_id, "paused", expected_revision=11, actor=actor)
await engine.wake_drive(drive_id, actor=actor)

# Creature/application reporting
await engine.report_drive_progress(drive_id, summary, evidence, actor=actor)
proposal = await engine.propose_drive_transition(
    drive_id, "completed", evidence=evidence, expected_revision=12, actor=actor
)

# Delivery administration
await engine.list_drive_deliveries(drive_id)
await engine.replay_drive_delivery(delivery_id, actor=admin)
await engine.retire_drive(drive_id, actor=admin)
```

A convenience `engine.drives` façade may group these methods, but methods must
also be present on `TerrariumService` so Studio never reaches through `.engine`.

## 9.2 TerrariumService parity

The Protocol and all implementations expose DTO-based methods for:

- create/get/list/update Drives;
- assign/unassign/reassign and explicit owner transfer;
- transition/wake/propose terminal;
- report/list progress;
- list/replay/dead-letter deliveries;
- subscribe to Drive structural events.

Local, Remote, and MultiNode implementations must have the same behavior and
typed errors. Multi-node routing is defined in §10.

## 9.3 Terrarium tool injection and Drive prompt contribution

When a creature is created or adopted through a **Drive-enabled** Terrarium, the
engine follows its existing runtime-injection pattern after binding the creature
to the graph environment. A Terrarium constructed without `drive_config`
performs none of this.

### Tools injected into every creature in a Drive-enabled Terrarium

- `drive_create` — create a caller-owned, caller-scoped Drive using an enabled
  registration/kind;
- `drive_status` — list/get Drives the caller owns or is authorized to see;
- `drive_update` — update a caller-owned Drive subject to CAS and enabled
  registration policy;
- `drive_report` — append progress/evidence to an owned or assigned Drive;
- `drive_transition` — manage an owned Drive or request/propose an allowed
  transition on a foreign-owned assigned Drive.

These tools are safe on non-privileged creatures because `DriveManager` derives
`ActorRef` from `ToolContext` and enforces owner/scope/ACL and registration
availability on every call. Tool presence is not authorization and does not make
a disabled kind usable.

### Tools injected only into privileged creatures

- `group_drive` — create graph-owned Drives; inspect the graph's Drives; assign,
  reassign, unassign, transfer ownership, wake, retire, repair, or replay a dead
  letter within granted scope.

### Runtime prompt contribution

Terrarium injects one small internal `DriveRuntimePromptPlugin`—an ordinary
prompt contributor, not lifecycle authority—while the runtime is enabled. It
uses `get_prompt_content(PluginContext)` and reads an immutable snapshot supplied
by DriveManager. The prompt contains:

- bounded generic Drive/ownership/recovery guidance;
- the generic operations actually available to the creature;
- bounded deterministic prose from **enabled Drive registrations only**, ordered
  by stable registration name.

Installed-but-disabled registrations contribute no prompt. The contributor does
not dump current Drive records; those arrive through bounded event projections
and `drive_status`. GoalPlugin may add current-user/focused-creature Goal UX
context, but the Goal registration's stable kind semantics belong to the runtime
contribution.

Tool and prompt injection is idempotent, survives create/resume/adoption, and
uses full bookkeeping so the live prompt refreshes after an applied registration
change. `add_plugin()` must also refresh plugin-contributed user commands. If a
settings change cannot safely remove stale tools from a live Agent, the
reconfiguration result is `restart_required` rather than a false live success.
Standalone `Agent.build()` receives none of this unless the caller explicitly
injects a Drive client/plugin/service.

## 9.4 EngineEvent kinds

Add structural kinds:

```text
DRIVE_CREATED
DRIVE_UPDATED
DRIVE_ASSIGNED
DRIVE_UNASSIGNED
DRIVE_STATUS_CHANGED
DRIVE_READY
DRIVE_DELIVERY_ADMITTED
DRIVE_DELIVERY_ACKNOWLEDGED
DRIVE_DELIVERY_RETRYING
DRIVE_DELIVERY_DEAD_LETTERED
DRIVE_REGISTRATION_CHANGED
DRIVE_RUNTIME_RECONFIGURE_REQUIRED
DRIVE_ORPHANED
DRIVE_RETIRED
```

Payloads carry IDs, revisions, status, owner/assignee identifiers when the
subscriber may see them, actor, reason, and timestamps—not the entire
potentially sensitive `spec`. Consumers fetch an authorized DTO for details.
Public list/detail DTOs also include an `allowed_actions`/capabilities view so
web, TUI, and CLI can render the same permission-aware controls; the server still
rechecks every mutation.

## 9.5 Typed errors

All derive from `KTError` and an appropriate historical builtin where useful:

```text
DriveError
DriveNotFoundError
DriveConflictError
DriveValidationError
DriveTransitionError
DrivePermissionError
DriveRegistrationNotFoundError
DriveRegistrationDisabledError
DriveRegistrationIncompatibleError
DriveReconfigurationRequiredError
DrivePersistenceRequiredError
DriveBackpressureError
DriveDeliveryError
DriveIdempotencyConflictError
```

## 9.6 Construction API and recipe non-responsibility

Drive runtime arguments belong to Terrarium construction, not to
`TerrariumConfig` or `terrarium/recipe.py`:

```python
registrations = [GenericDriveRegistration(), GoalDriveRegistration(...)]

async with Terrarium(
    session_dir="runs/",
    drive_config=DriveRuntimeConfig(enabled=True, ...),
    drive_registrations=registrations,
) as engine:
    await engine.apply_recipe("deploy-watch/terrarium.yaml")
```

The equivalent managed flow is:

```python
spec = load_drive_runtime_from_studio_settings()
studio = Studio(
    engine=Terrarium(
        drive_config=spec.config,
        drive_registrations=spec.registrations,
        drive_store=spec.store,
    )
)
await studio.sessions.start_terrarium("deploy-watch/terrarium.yaml")
```

where `load_drive_runtime_from_studio_settings()` is an illustrative Studio
identity/settings façade returning `DriveRuntimeSpec`, not a Terrarium helper. Studio loaded/validated settings
and supplied explicit arguments to the Terrarium it owns.
`Studio(engine=existing)` does not replace the existing engine's configuration.

Locked rules:

- no `drive_runtime`, `drives`, Drive registration, or Drive seed field is added
  to `TerrariumConfig`;
- `terrarium/recipe.py` remains limited to creatures, channels, and wiring;
- applying the same recipe to two engines may produce different Drive
  capabilities because engine constructor arguments differ;
- applying a recipe never creates a Drive instance implicitly; its only
  Drive-related effect is the normal one shared by all creature creation: the
  already-configured engine injects its runtime capabilities into newly created
  creatures;
- initial Drive records are created explicitly after graph construction through
  `create_drive()` or an application/Studio workflow, with normal actor,
  authorization, CAS, and idempotency semantics;
- `Terrarium.resume(...)` receives the same explicit Drive runtime arguments as
  the constructor, opens persisted Drive state, and reconciles it. It never
  reapplies recipe Drive seeds because no such seeds exist;
- a persisted Drive whose registration is unavailable follows §8.6 rather than
  being deleted or silently downgraded;
- all existing recipes remain byte-for-byte valid without any Drive awareness.

---

# 10. Multi-node ownership

## 10.1 Single canonical writer

A Drive must never have multiple canonical writers. In Lab/multi-node mode:

- the node hosting the owning graph repository is the **Drive home**;
- host-side `MultiNodeTerrariumService` keeps a `drive_id -> home_node` route;
- all mutations route to the home service;
- reads may fan out and union;
- outbox events replicate to the host for Studio observation, but replicas are
  not writable authorities;
- assignment to a remote creature routes delivery to that creature's worker;
- a short dispatcher lease prevents simultaneous delivery by old/new homes
  during graph movement.

For v1, graph-scoped Drive home should colocate with the graph's canonical
session/coordination owner. If current multi-node graph/session ownership cannot
provide a single writer, cross-node Drive assignment is explicitly unsupported
until that prerequisite lands; the API must return a typed error rather than
silently running two dispatchers.

## 10.2 Node loss

- loss of non-home assignee node: Drive remains at home and awaits availability;
- loss of home node: Drive is unavailable until its repository/lease is
  recovered or promoted by a deterministic failover protocol;
- the host cannot reconstruct canonical Drive state from UI event replicas;
- after reconnect, home performs revision/lease reconciliation before delivery.

## 10.3 Graph moves, merges, and splits across nodes

These operations must be orchestrated by the service layer as one control-plane
workflow. The Drive repository move completes before new-home delivery begins.
Old-home leases are fenced by epoch/token. If atomic movement cannot be
established, the topology operation must pause affected Drives and surface an
administrative repair state.

---

# 11. `/goal` as an optional Goal plugin over Drive

The `/goal` command is not a framework-owned Drive operation and is not required
for Drive to function. It is contributed by an optional **Goal creature plugin**
(or a package containing that plugin). The plugin is a convenience/behavior
adapter over generic Drive APIs:

```text
human /goal input
  -> GoalPlugin-contributed BaseUserCommand
  -> authenticated user ActorRef + focused creature context
  -> TerrariumService.create/update/transition Drive
  -> ordinary Goal-kind Drive record and delivery
```

When the corresponding Drive registration is enabled, a user who does not
install/enable GoalPlugin can still:

- create a `goal` or `generic` Drive through Python/API/CLI/web/TUI;
- ask the creature to call `drive_create` itself;
- have the creature manage its own caller-owned Drive through generic tools;
- inspect/manage authorized Drives through generic Drive surfaces.

Thus `/goal` is optional syntax and UX, not the capability boundary.

## 11.1 Goal Drive schema

`goal` is a Drive kind, not the definition of Drive:

```python
GoalSpec = {
    "objective": str,
    "success_criteria": list[str],
    "constraints": list[str],
    "completion_policy": "self_propose" | "user_confirm" | "verifier",
    "autonomy": "manual" | "continue_when_ready",
    "budgets": {
        "max_turns": int | None,
        "max_tool_calls": int | None,
        "max_walltime_s": int | None,
    },
}
```

Goal projection tells the creature:

- the stable objective and criteria;
- this is a continuing commitment, not a request to invent a new objective;
- inspect the current world before acting on recovery;
- report material progress or blocking;
- propose completion with evidence rather than merely asserting it;
- obey budgets and wait/pause policy.

Terrarium does not parse the objective or judge success criteria.

## 11.2 GoalPlugin responsibilities and command UX

GoalPlugin contributes the `/goal` `BaseUserCommand` through
`contribute_user_commands()`, plus Goal-specific prompt presentation. It must:

- parse command text deterministically without sending the command itself to the
  LLM;
- use `UserCommandContext.extra` (or a public runtime-service resolver) to obtain
  authenticated user identity, focused creature identity, and
  `TerrariumService`;
- create user-owned Drives assigned to the focused creature by default;
- pass `expected_revision` and an idempotency key for mutations;
- return ordinary `UserCommandResult` text/data so CLI, TUI, and web render the
  same operation appropriately;
- never store canonical Goal state inside the plugin;
- disappear cleanly when disabled while leaving its Drives intact.

The plugin may expose:

```text
/goal set <objective>
/goal show
/goal list
/goal pause [id]
/goal resume [id]
/goal cancel [id]
/goal complete [id]        # user-authoritative completion
/goal assign <id> <creature>
```

The command is only plugin-provided UI. It calls the same TerrariumService
methods as Python, HTTP, CLI, TUI, web, or generic Drive tools. There is no
hidden command-local Goal state.

Default plugin behavior may select one active Goal Drive per focused creature
for a simple `/goal show` UX, while the generic Drive runtime supports many
Drives. It must not reject additional Goal Drives created through generic APIs.

Ownership examples:

| Creation path | Default owner | Default assignee | Who may fully manage it? |
|---|---|---|---|
| Human `/goal set ...` | authenticated user | focused creature | user/admin; assignee may report/propose |
| Web/TUI Goal form | authenticated user | selected creature | user/admin; assignee may report/propose |
| Creature calls `drive_create(kind="goal")` | that creature | that creature | creator creature/admin |
| Privileged `group_drive create` | graph or chosen actor | selected graph member | privileged graph authority/admin |
| Application Python/API | supplied service/user actor | explicit | owner/capability policy |

## 11.3 Goal plugin composition

A Goal package contributes ordinary mechanisms; declaring/enabling its
`GoalPlugin` in that creature's ordinary `plugins:` config (or adding it at
runtime) opts that creature into `/goal` and GoalPlugin-specific current-context
UX. Separately, Studio Settings or explicit Terrarium arguments enable the Goal
Drive registration for the runtime. This is a normal plugin choice plus a normal
runtime-registration choice, not an Agent-schema special case:

- `GoalPlugin`, contributing `/goal` as a **user command**;
- `GoalPlugin.get_prompt_content()`, which presents authorized active Goal Drives
  in bounded form and explains Goal-specific completion semantics;
- optional Goal-specific UI metadata/rendering hints exposed by the Goal
  registration descriptor or GoalPlugin adapter; UI bundles are not imported by
  Terrarium;
- optional budget/permgate plugins composed normally;
- a separately enabled deterministic `GoalDriveRegistration` for schema,
  readiness, projection, prompt guidance, and terminal verification policy.

Generic Drive tools (`drive_create`, `drive_status`, `drive_update`,
`drive_report`, `drive_transition`) are injected by a Drive-enabled Terrarium,
not owned by GoalPlugin. They can create/pursue only kinds whose registrations
are enabled, with or without `/goal`.

When GoalPlugin is enabled after Agent start, runtime plugin registration must
load it, register/refresh its user command, and refresh the aggregated prompt so
`get_prompt_content()` is visible. Disabling/unloading it must remove `/goal` and
refresh the prompt without deleting Goal Drives.

No `GoalRunner` is necessary. Continuation is the generic Drive dispatcher
creating ordinary Drive events as readiness changes and prior turns settle.

## 11.4 Example flow

```text
User: /goal set Fix the auth race and prove it with tests
  -> GoalPlugin command resolves user actor + focused creature
  -> command calls create_drive(kind="goal", owner=user, assignee=creature)
  -> repository commits Drive + assignment + delivery outbox
  -> DriveManager admits drive_ready TriggerEvent
  -> creature interprets objective, uses tools/sub-agents, reports progress
  -> turn settles; delivery acknowledged
  -> Goal policy sees still active + autonomy/budget allows continuation
  -> next readiness generation emits another ordinary Drive event
  -> creature proposes completed with test evidence
  -> configured verifier/user policy accepts
  -> Drive becomes completed; no more delivery
```

The repeated turns come from deterministic readiness policy, not a special
Agent loop and not Terrarium reasoning.

## 11.5 GoalPlugin collision and availability rules

- `/goal` is registered only while GoalPlugin is enabled for that creature.
- A built-in/package/plugin command collision is a hard configuration error
  unless an explicit override policy names the winner.
- Rich CLI/TUI/web command inventories refresh after plugin toggles so help,
  autocomplete, command palette, and execution agree.
- A `/goal` command executed without a Terrarium Drive service or without the
  enabled `goal` registration returns a clear unavailable/disabled result. It
  never falls back to plugin-local state.
- Programmatic slash injection and interactive CLI/TUI/web command execution use
  the same command object and authorization path.
- GoalPlugin acts as the authenticated human when invoked by a human-facing
  command. It must not claim `plugin:<name>` or `creature:<id>` to bypass owner
  checks.

---

# 12. User interfaces and operational UX

Drive is a runtime resource, so it needs first-class visibility independently of
GoalPlugin. `/goal` is one convenience entry point; generic Drive status and
control remain available everywhere Terrarium is operated.

## 12.1 Shared UX model

All surfaces consume the same DTOs and structural events. An authenticated human
sees Drives permitted by user/session policy; a creature sees owned/assigned or
explicitly shared Drives; administrators may see graph/global views. They
present:

- active/waiting/blocked/paused/terminal counts;
- title, kind, owner, assignee, scope, status, priority, revision, durability;
- readiness/backoff/dependency summary and last delivery outcome;
- recent progress and terminal proposal/verification state;
- orphaned, dead-letter, registration-error/unavailable, and recovery warnings;
- actions filtered by server-provided current-actor capabilities, not merely
  hidden after a server rejection;
- live updates from Drive `EngineEvent`s with periodic/refocus reconciliation.

Status color alone is insufficient; every state has a text/icon label and an
accessible explanation. Sensitive spec/evidence stays collapsed/redacted unless
the actor is authorized.

## 12.2 Settings: runtime and registration management

Drive configuration is a Settings concern and is deliberately separate from the
live Drives panel:

- **Settings** controls whether the runtime is enabled, which installed Drive
  registrations are enabled, their schema-driven options, scheduler/retry/
  retention limits, and whether an update applied live or needs restart.
- **Drives panel** lists and manages concrete `DriveRecord` instances in a live or
  saved session.

The web Settings page gets a **Drives** tab (or a clearly named section under
Advanced only if the final navigation review requires it). It displays:

- target node selector in Laboratory mode;
- runtime enabled state and persistence/backend summary;
- available registrations from the target node's catalog;
- per-registration enabled toggle, description, source package/version, kind,
  schema version, load/compatibility status, prompt-preview summary, and
  schema-driven options;
- runtime fields for dispatcher concurrency, per-creature/per-graph limits,
  fairness, retry/backoff, retention, and payload budgets;
- unsaved-change state, validation errors, and explicit
  `applied_live`/`restart_required`/`rejected` result;
- warnings for active records whose registration would become disabled and a
  link to the relevant live Drives view.

CLI/TUI parity uses the same Studio settings façade:

- rich CLI `/settings` gains a Drives tab;
- Textual settings gains equivalent fields/toggles;
- plain/operator CLI exposes `kt config drive show`, `kt config drive set`, and
  `kt config drive registrations` (exact spelling may align with the existing
  config dispatcher);
- direct file editing remains available through the canonical config path, but
  typed Studio save operations are the normal path and validate atomically.

In Laboratory mode, selecting a worker routes the settings request through the
Studio settings APP adapter on that worker. The UI never edits the host file and
assumes it controls every worker. Availability is node-specific because package
installation is node-specific. Settings mutation is an authenticated
operator/admin control-plane operation; ordinary creature/user Drive permissions
do not grant the ability to enable executable registrations or retune the whole
node runtime.

## 12.3 Web Drive panel

Each active Terrarium/session workspace gets a **Drives panel/tab**. It is
available even when GoalPlugin is absent.

Recommended layout:

```text
[Drives  2 active • 1 blocked]  [Create] [filters]

left/list                         right/detail
- status icon + title             identity / kind / revision
- owner -> assignee               status + readiness
- priority / next wake            bounded spec/presentation
- warning badges                  progress timeline
                                  delivery/retry/dead-letter
                                  audit summary
                                  allowed actions
```

Required interactions:

- filter by status, kind, owner, assignee, scope, and text;
- create a generic or enabled-registration Drive; GoalPlugin may add a Goal
  preset but not
  a separate store;
- edit with revision-aware 409 conflict refresh/compare UX;
- pause/resume/wake/cancel, propose/approve terminal, assign/reassign/transfer
  only when authorized;
- inspect delivery history and replay dead letters for administrators;
- click a Drive event/badge from chat or graph view to open the detail panel;
- show an active-Drive badge in the workspace/session header and optionally on
  creature nodes/cards;
- render recovery and blocked states prominently, never as ordinary success.

Saved-session viewer gets a read-only Drives tab using persisted records/audit.
A resumed session switches to the live panel and reconciles revisions.

## 12.4 TUI Drive panel

The Textual TUI gets a Drive screen/panel reachable from a key binding and
command palette (for example `d` / "Drives"), plus `/drives` as a generic user
command. It supports:

- per-focused-creature and whole-graph views;
- list/detail split with status, owner, assignee, revision, next wake, and last
  progress/delivery;
- filters and keyboard navigation;
- server-capability-filtered actions through confirmation/select/form widgets;
- live updates while open and unread/error badges while closed;
- `/goal` only when GoalPlugin contributes it; generic `/drives` remains
  available whenever the Drive runtime is present.

The panel must use the service API, not inspect engine private dicts, so local and
remote TUI behavior match.

## 12.5 Rich CLI and plain CLI

Interactive rich CLI gets a Drive overlay/panel parallel to module/settings
pickers. Bare `/drives` opens it in rich mode; subcommands remain scriptable:

```text
/drives list [--mine|--assigned|--graph] [--status active,blocked]
/drives show <id>
/drives create --kind generic --title ...
/drives pause|resume|wake|cancel <id> --revision N
/drives progress <id> <summary>
```

GoalPlugin contributes `/goal`; it may open a Goal-focused form/overlay on bare
`/goal`, but delegates all state to Drive service calls.

The top-level non-interactive `kt drive` command provides operator automation:

```text
kt drive list --session <id> [--json]
kt drive show <id> [--json]
kt drive create ...
kt drive assign <id> <creature> --revision N
kt drive transition <id> <status> --revision N
kt drive deliveries <id>
kt drive replay <delivery-id>
```

Plain CLI output uses stable tables/lines and meaningful exit codes; `--json`
uses the service DTO shape. Mutations that omit required revision fail with a
clear refetch instruction rather than silently overwriting.

## 12.6 UI command results

Plugin-contributed `/goal` and generic `/drives` return ordinary
`UserCommandResult` payloads. Existing `text`, `list`, `select`, `confirm`, and
`info_panel` types cover read/simple action flows; add a generic `form` payload
only if creation/editing needs it. The payload is Drive-generic—the web/TUI/CLI
renderer may apply a Goal preset when `kind="goal"`, but no Goal-only transport
is introduced.

---

# 13. Security, safety, and resource controls

- Every mutation is authenticated, authorized, revision-checked, and audited.
- Creature-created Drive kinds are restricted to enabled registrations and any
  narrower per-creature/graph allowlist.
- `spec`, presentation, evidence, and metadata have independent byte limits.
- Event projections escape/label untrusted content and cannot inject framework
  identity fields.
- Secrets are referenced through secret handles; Drive DTOs and EngineEvents do
  not echo secret values.
- Actor identity is derived from authenticated ingress. GoalPlugin and Drive
  tools cannot forge `user:`, `service:`, `creature:`, or admin actors from
  payload fields.
- Cross-graph and cross-node assignment requires explicit capability.
- Required validators/verifiers are part of node/engine Drive registration
  policy and cannot be disabled by an assigned creature. An operator disabling a
  registration suspends affected records fail-closed as defined in §8.6.
- A Drive cannot grant tools or filesystem/network permissions. Existing
  sandbox/permgate policies remain authoritative.
- Budgets can pause/block a Drive; budget exhaustion never silently marks it
  complete.
- Cancellation prevents future delivery but does not roll back already executed
  external effects.
- Dead-letter replay is an admin capability and creates a new delivery ID with
  lineage to the old one.
- Audit records include actor, old/new revision, normalized operation hash,
  verifier results, and failure class without leaking sensitive payloads.

---

# 14. Compatibility and migration

## 14.1 Backward compatibility

- Agent config schema is unchanged.
- Creature construction and standalone `Agent.build()` are unchanged.
- `Terrarium.__init__` and convenience constructors gain only optional Drive
  keyword arguments; calls that omit them behave as before.
- `TerrariumConfig`, recipe YAML, and `terrarium/recipe.py` gain no Drive fields or
  seed behavior; all existing recipes behave identically.
- Existing channels, sessions, triggers, plugin state, and group tools remain
  valid.
- Drive is opt-in; no default autonomous continuation is introduced.
- Managed CLI/TUI/web defaults come from Studio's Drive settings file, while the
  low-level Terrarium never reads that file implicitly.
- No existing plugin or installed package registration becomes canonical Drive
  authority merely by being present; registration enablement is explicit.

## 14.2 Migration from ad-hoc goal/plugin state

Provide an explicit migration helper, not implicit guessing:

```python
await migrate_goal_state(
    source_store,
    graph_id=...,
    mapper=lambda legacy: CreateDriveRequest(kind="goal", ...),
    dry_run=True,
)
```

Migration rules:

- preserve original payload under migration metadata/evidence;
- assign a new Drive ID and revision 1;
- require explicit assignee/scope mapping;
- never infer `completed` from conversation text;
- idempotently record source key/hash;
- leave legacy state untouched until successful commit.

## 14.3 Relationship to the prior study

`goal-mode-study.md` remains the product/research record. Its architectural
recommendation of an Agent/session-owned `GoalRunner` is superseded because:

1. persistent intention is not a universal Agent component;
2. the reusable missing owner is runtime resource coordination;
3. Terrarium already owns the relevant lifecycle/topology/service boundaries;
4. continuation can be event-driven through the generic Drive resource;
5. Goal remains one kind/composition, not framework ontology.

---

# 15. Rejected alternatives

## 15.1 `DriveModule` in AgentConfig

Rejected: it turns an optional cognitive concept into a universal component,
ties durability to Agent lifetime, and cannot correctly own graph/restart/remote
coordination.

## 15.2 Creature/session-owned `GoalRunner`

Rejected as the general abstraction: goal-specific, duplicates an outer runtime
loop, and makes multi-goal/multi-creature assignment and Studio administration
awkward. The generic Drive dispatcher covers continuation mechanically.

## 15.3 Skill-only or prompt-only goal mode

Rejected for canonical semantics: useful for behavior guidance, but creation,
CAS, authorization, persistence, and recovery become probabilistic and
LLM-mediated.

## 15.4 Ordinary plugin state as source of truth

Rejected: current ordinary plugin hooks are mostly fail-open, plugin lifetime is
Agent-scoped, and arbitrary state writes cannot guarantee atomic
transition+outbox semantics.

## 15.5 Drive as only a Trigger

Rejected: a Trigger is a wake mechanism. A Drive is the durable commitment,
assignment, and lifecycle that may cause wake events. Agent `TriggerManager`
lifetime ends with the Agent and cannot be the canonical durable owner.

## 15.6 Drive as a Channel or queue

Rejected: Channel broadcast history has no assignment, status transition, CAS,
terminal verification, or recovery semantics. Drive may produce events but is
not a message transport.

## 15.7 Exactly-once execution

Rejected as an impossible framework promise across process crashes, LLM turns,
tools, and external systems. Use at-least-once delivery, logical dedupe, and
idempotent side-effect APIs.

## 15.8 Terrarium evaluates progress with an LLM

Rejected: violates the engine's no-reasoning boundary, complicates provider
ownership/cost, and creates hidden semantic authority.

## 15.9 Drive runtime settings in a Terrarium recipe

Rejected: a recipe is thin graph-construction glue—add creatures, declare
channels, wire edges. Runtime configuration belongs in explicit Terrarium
constructor arguments and, for managed products, Studio Settings. Recipe-owned
`drive_runtime`, registration selection, or Drive seeds would invert the current
layer boundaries and miss non-recipe engine construction paths.

## 15.10 Terrarium reads `~/.kohakuterrarium` directly

Rejected: it couples the runtime engine to a user-management concern, breaks
programmatic determinism, and cannot represent node-targeted Laboratory
settings. Studio resolves files/API state into explicit engine arguments.

## 15.11 Every installed registration is automatically active

Rejected: package installation is discovery, not trust or runtime enablement.
Users/operators explicitly select registrations; only enabled registrations may
execute policy or contribute prompt prose.

---

# 16. Invariants and acceptance criteria

The implementation is acceptable only if all of these hold:

1. A creature and Agent can run normally with zero Drives and no Agent config
   change.
2. Terrarium/DriveManager never invokes an LLM or semantically judges a Drive.
3. Every canonical mutation is authorized, idempotent, CAS-protected, audited,
   and atomic with required outbox work.
4. A stopped creature processes no Drive event; its active Drive survives and is
   reconciled after restoration-ready start.
5. Recovery events warn against blind side-effect replay.
6. Physical delivery is documented/tested as at-least-once; stale revision,
   epoch, assignment, and delivery IDs are suppressed.
7. No Drive is delivered before conversation/session/plugin/topology restoration
   and startup trigger completion.
8. Removal, reassignment, graph merge, and graph split leave each Drive with
   exactly one canonical owner or an explicit orphaned state.
9. Required registration validators/verifiers fail closed; optional prompt,
   presentation, and observation roles cannot mutate canonical identity/state.
10. Local, remote, and multi-node service surfaces have behavioral parity or
    return an explicit typed unsupported error for a deferred distributed case.
11. No-session behavior is explicit and reported as ephemeral.
12. Backpressure, retry, starvation, dead letter, and retention are observable;
    nothing is silently dropped.
13. Every creature in a Drive-enabled Terrarium can create and manage its own
    caller-owned Drive through injected generic tools; privilege is required for
    foreign, graph-wide, ownership-transfer, and administrative operations.
14. Assignment does not imply ownership: a foreign-owned assignee can report and
    propose allowed transitions but cannot take over canonical management.
15. Drive tools and the bounded prompt derived from enabled registrations are
    injected idempotently through full runtime bookkeeping and are absent from
    Drive-disabled Terrariums and ordinary standalone Agents unless explicitly
    requested.
16. `/goal` is an optional GoalPlugin-contributed user command. It stores no
    shadow state, disappears cleanly on plugin disable, and leaves existing Goal
    Drives manageable through generic APIs when the Goal registration is enabled,
    or inspectable/admin-resolvable when it is not.
17. Web, TUI, rich CLI, plain CLI, and saved-session viewer expose Drive status,
    ownership, assignment, readiness, recovery/dead-letter warnings, and only
    server-capability-allowed actions.
18. Existing recipes, Agent APIs, channels, sessions, and plugins remain
    backward-compatible; recipe schemas contain no Drive runtime fields.
19. Terrarium accepts explicit Drive runtime arguments, and every convenience
    constructor/factory forwards them without reading Studio settings.
20. Studio is the managed settings owner for CLI/TUI/web/API; Laboratory routes
    node-targeted settings and runtime operations to the actual worker
    Terrarium, never the host coordination engine.
21. Installed registrations are inert until enabled. Agent prompt guidance is
    computed only from the enabled registration snapshot and updates or reports
    `restart_required` honestly.
22. Disabling/uninstalling a registration never deletes persisted Drives; those
    records remain inspectable and fail closed until a compatible registration
    is restored or an administrator resolves them.
23. `DriveRuntimeSpec` is in-process only; Laboratory transports serializable
    names/options/config and resolves implementations on the worker.
24. A Drive settings save is optimistic-concurrency protected and distinct from
    live apply; UI reports desired settings revision and running runtime revision.
25. L4 multi-user engines share immutable operator policy by default while Drive
    records and session-backed repositories remain user-isolated.

---

# 17. Deferred decisions (not blockers for the first local slice)

These are intentionally separated from the locked core design:

- final wire/HTTP endpoint naming, Settings-tab placement, key binding, and exact
  visual styling (the required web/TUI/CLI capabilities in §12 are not
  deferred);
- whether `GoalDriveRegistration` ships in framework core or `kt-biome` after
  the generic runtime stabilizes; `GoalPlugin` remains an optional plugin either
  way;
- cross-node Drive home failover protocol when the home worker is permanently
  lost;
- whether a later release supports multiple simultaneous assignees/cooperative
  assignments;
- rich dependency predicates beyond status/time/signal;
- long-term archival format outside the active Session/Drive database;
- whether Drive event turns appear as a distinct visual turn type in every UI;
- support for cron/recurring Drives (likely a registration policy, not core
  status).

The implementation must not smuggle these deferred choices into irreversible
public contracts.
