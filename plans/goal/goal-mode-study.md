# Goal mode: product study and framework fit

> Research and architecture note. This document studies persistent `/goal`
> workflows in agent products and evaluates how the capability should fit into
> KohakuTerrarium. It is not an implementation specification and does not imply
> that the APIs proposed below already exist.

Study date: 2026-07-11

Repository snapshot studied: `028fe1fe513f132f9dc017b54e2d6a1aee44361e`

## Executive conclusion

1. Current OpenAI Codex **does have** a first-class `/goal` feature. A stale
   pre-feature source snapshot initially created contradictory evidence, but
   Codex Git history, current source, and current official documentation agree:
   Goals landed in Codex 0.128.0 in April 2026.
2. A **persistent pinned objective** can be prototyped from a human
   `UserCommand`, `SessionStore`, model tools, and prompt hooks. Those are real
   reusable mechanisms, but no current object owns the resulting long-lived
   operation end to end.
3. A full Codex-style goal — "continue ordinary Agent turns until this run is
   completed, paused, blocked, or limited" — is **not robustly expressible
   through the current component contracts**. The concrete missing runtime is
   a creature/session-scoped **GoalRunner**.
4. The physical construction is:

   - **GoalDefinition**: revisioned objective and completion contract;
   - **GoalRun**: the durable live instance and its status, usage, evidence,
     limits, dependencies, and version;
   - **GoalRunner**: the in-memory runtime object that starts/stops, restores and
     mutates GoalRun state, contributes model context, settles turn outcomes,
     and arms continuation;
   - **GoalRunRepository**: transactional persistence and compare-and-set;
   - **GoalContinuationTrigger**: the real trigger that wakes the Agent;
   - **ConditionalTurnRequest**: a stale-safe precondition checked by Agent
     admission immediately before a continuation turn.
5. Do not add a speculative motivational `Drive` module family. Implement the
   concrete GoalRunner first and extract a generic durable-run component only
   after another real feature shares the same lifecycle. Plugins remain the
   patch layer: they may authorize commands, tighten limits, add completion
   checks, decorate context, veto a goal turn, annotate progress, or observe
   transitions. They do not own GoalRun state or enqueue continuation directly.

## 1. What `/goal` actually is

The slash command is only a control surface. A complete goal workflow combines
several different concepts:

| Concept | Responsibility |
|---|---|
| Objective | Desired end state, constraints, and definition of done |
| Plan | Current decomposition of the objective into steps |
| GoalRun | Durable execution instance for one objective revision |
| Progress ledger | Attempts, outcomes, evidence, and verification state |
| Continuation policy | Whether and when another autonomous turn starts |
| Budget | Limits on turns, tokens, time, tools, cost, or retries |
| Verification policy | Evidence required before completion |
| Lifecycle | Active, paused, blocked, completed, limited, cancelled |
| Control surface | Slash command, API, UI controls, and model tools |

These should not be collapsed:

- A **goal is not a plan**. Plans can change while the desired end state stays
  stable.
- A **goal is not a trigger**. A trigger answers *when should an event fire?*;
  an objective answers *what state should become true?*
- A **goal is not memory**. Memory retains information; a GoalRun has an active
  lifecycle that can cause later Agent turns.
- A **todo list is not a goal**. Todos track steps but often omit the root
  success criterion.
- A **conversation is not an authoritative goal record**. Compaction,
  branching, and summarization can rewrite or omit the original objective.

The semantic idea behind `/goal` is persistent commitment, but semantic ideas
are not automatically module types. KT's component abstractions are physical:
they run loops, wait on resources, execute calls, transport data, or wrap those
operations. The concrete object missing here is therefore not “motivation”; it
is a **durable run controller for one goal**.

A GoalRunner has observable runtime behavior:

1. it opens/restores a GoalRun;
2. it accepts versioned commands;
3. it injects the run's objective into each controller request;
4. it receives and settles concrete turn outcomes;
5. it persists transitions;
6. it arms/disarms a real continuation Trigger;
7. it starts and stops with the creature.

That makes GoalRunner comparable to `TriggerManager` and `SubAgentManager`,
rather than a philosophical label applied across several existing owners.

## 2. Product and code study

### 2.1 OpenAI Codex: the closest first-class implementation

#### User-visible semantics

Current Codex documentation defines a Goal as a persistent, thread-scoped
completion contract:

- `/goal <objective>` sets an objective.
- `/goal` inspects it.
- `/goal edit`, `/goal pause`, `/goal resume`, and `/goal clear` control it.
- The objective can continue across multiple turns while the thread is idle.
- User input and pending work take priority over automatic continuation.
- Completion should be evidence-based rather than inferred from a plausible
  final message.
- A token budget can stop substantive work without falsely marking the goal
  complete.

The protocol bounds objective text to 4,000 characters.

#### Implementation history

Codex added the feature as five intentionally separated layers on 2026-04-24:

| Commit | Layer |
|---|---|
| [`0ee737cea6`](https://github.com/openai/codex/commit/0ee737cea69f0907effceefa5da49e5ea5d0f39f) | persistence foundation |
| [`6c874f9b34`](https://github.com/openai/codex/commit/6c874f9b341a8fcb01bdc35999aad1ca093afea2) | app-server API |
| [`32ace07ac5`](https://github.com/openai/codex/commit/32ace07ac57ef0c7774cbc6fe55ac089fa307868) | model-facing tools |
| [`4167628622`](https://github.com/openai/codex/commit/4167628622a0af70374a7a6c44a547a99b5075eb) | continuation runtime |
| [`f1c963d77e`](https://github.com/openai/codex/commit/f1c963d77eabe02b0ebb26bea1d117ca14ffed9c) | TUI UX |

That split is important: `/goal` is not fundamentally a command handler. It is
one vertical feature spanning persistence, API, model authority, runtime
lifecycle, prompting, accounting, and UI.

#### Materialized state

Codex stores one goal per thread, separately from transcript history. The
materialized record includes the equivalent of:

```text
thread_id
goal_id
objective
status
token_budget
tokens_used
time_used_seconds
created_at
updated_at
```

Current lifecycle values include:

```text
active
paused
blocked
usage_limited
budget_limited
complete
```

Notable invariants:

- `goal_id` is a generation identity. Mutations can require the expected id, so
  a late tool call from an old goal cannot complete its replacement.
- Supplying a new objective resets accounting; status or budget changes can
  preserve accounting.
- Goal state is independent of conversation compaction.
- Temporary/ephemeral threads are rejected by the TUI because the feature
  promises durable state.

#### API and events

Codex exposes goal state through app-server operations:

```text
thread/goal/set
thread/goal/get
thread/goal/clear
```

Clients receive materialized change notifications:

```text
thread/goal/updated
thread/goal/cleared
```

This lets the TUI, IDE, SDK, and remote clients share one authoritative state
machine rather than reimplementing it in each UI.

#### Model-facing authority

Codex exposes constrained model tools:

- `get_goal`
- `create_goal`
- `update_goal`

The authority boundary is deliberate:

- The model may create a goal only when the user or a higher-priority
  instruction explicitly asks it to do so.
- The model may mark the goal `complete` or, in newer revisions, `blocked`.
- Pause, resume, clear, usage-limit, and budget-limit transitions remain
  user- or runtime-owned.

This avoids allowing the model to silently dismiss the user's long-running
commitment or weaken its budget.

#### Continuation is event-driven, not `while goal: run()`

The core runtime continues only at safe lifecycle boundaries:

1. The active physical turn finishes.
2. Pending user input and mailbox work are drained first.
3. The thread becomes idle.
4. The goal is still active and within policy.
5. The runtime attempts to start a synthetic continuation turn.

Additional safeguards include:

- No automatic continuation in plan mode.
- Interrupting work pauses/stops continuation.
- Resuming reconstructs the materialized goal state.
- A continuation turn that performs no tool calls suppresses another immediate
  continuation, preventing a text-only spin loop.
- Terminal errors move the goal to a stopped state rather than repeatedly
  burning tokens.

#### Prompt authority and completion audit

Codex injects the objective as contextual **user** data, explicitly stating
that it is not higher-priority instruction text. The objective is XML-escaped
and delimited. Continuation context asks the model to:

- inspect current world/worktree state rather than trust old narration,
- preserve the full requested end state,
- avoid redefining success around a smaller result,
- map every requirement to concrete evidence,
- treat missing or weak evidence as incomplete,
- call `update_goal` only after the evidence proves completion.

This authority placement matters. User-controlled goal text must not be
promoted into system authority merely because the runtime persists it.

#### Accounting and budgets

Codex accounts usage at multiple boundaries rather than only at turn end:

- turn start/stop/abort/error,
- tool completion,
- external goal mutation,
- idle time,
- resume and interruption boundaries.

When the token budget is reached, the runtime moves the goal to
`budget_limited` and injects wrap-up steering. Budget exhaustion is not
completion.

#### Evolution into an extension

A later Codex commit,
[`6d30a02994`](https://github.com/openai/codex/commit/6d30a0299475920850ae875cb6597e94f27f69e4),
moved Goal out of core into `codex-rs/ext/goal`. The extension composes:

- thread lifecycle callbacks (`start`, `resume`, `idle`, `stop`),
- turn lifecycle callbacks (`start`, `stop`, `abort`, `error`),
- token-usage callbacks,
- tool lifecycle callbacks,
- contributed model tools,
- private durable state and runtime services.

That is strong evidence for the correct framework boundary: goal semantics need
not live in the controller, but the extension system must expose the lifecycle
facts that only the host knows.

#### Observed failure modes

The Codex issue tracker is also instructive:

- [#19910](https://github.com/openai/codex/issues/19910) reports premature
  completion after compaction when the active objective/completion-audit
  context was not reliably reattached.
- [#24094](https://github.com/openai/codex/issues/24094) reports a release where
  UI goal state existed but goal tools were missing from the model-visible tool
  surface, leaving the mission unable to complete itself.

These failures demonstrate two architectural rules:

1. Durable state without reliable model context is insufficient.
2. UI state, runtime state, and model authority must be wired as one vertical
   capability and tested end to end.

Primary Codex references:

- [Using Goals in Codex](https://developers.openai.com/cookbook/examples/codex/using_goals_in_codex)
- [Follow a goal](https://developers.openai.com/codex/use-cases/follow-goals)
- [Long-running work](https://developers.openai.com/codex/long-running-work)
- [Slash commands](https://developers.openai.com/codex/reference/slash-commands)
- [App-server goal API](https://developers.openai.com/codex/app-server#manage-a-thread-goal)
- [`codex-rs/ext/goal`](https://github.com/openai/codex/tree/main/codex-rs/ext/goal)
- [`slash_command.rs`](https://github.com/openai/codex/blob/main/codex-rs/tui/src/slash_command.rs)

Codex source snapshot inspected:
`a328f30172c606cfdc150c009790a3f05bfb4d22`.

### 2.2 `pi-goal`: proof that a rich extension API can host the feature

[`pi-goal`](https://github.com/code-yeongyu/pi-goal) is a small open-source
extension that ports Codex-style goals into the Pi coding-agent runtime. It is
useful as a minimal comparison because the feature is implemented outside the
host core.

It composes:

- one `/goal` command,
- `create_goal`, `get_goal`, and `update_goal` tools,
- a per-session JSON goal store,
- `session_start`, `agent_start`, `agent_end`, and `session_shutdown` hooks,
- hidden follow-up messages that trigger another turn,
- token/time accounting,
- footer/status UI.

Its core continuation rule is approximately:

```text
if goal is active
and the agent is idle
and no messages are pending:
    enqueue hidden continuation context and trigger a follow-up turn
```

The implementation reinforces the Codex lessons:

- objective state is separate from transcript history,
- continuation is tied to agent-end/idle boundaries,
- goal text is escaped and framed as untrusted user data,
- model completion authority is narrower than user lifecycle authority.

It also illustrates why lifecycle hooks matter more than a generic timer. The
extension does not poll every N seconds; it reacts to exact host-owned session
and turn transitions.

Snapshot inspected: `28f2ef869f81d59ac4cbe19f539d9313af7cb26c`.

### 2.3 Products with adjacent, but not equivalent, primitives

The broader survey found that most agent products historically had only pieces
of the capability.

| Product | Closest analogue | Important difference from a first-class goal |
|---|---|---|
| Claude Code | Initial prompt plus persistent task checklist, plan mode, resume, `CLAUDE.md` | Task list survives compaction, but is execution decomposition rather than one canonical root objective with a goal lifecycle |
| Gemini CLI | `GEMINI.md` memory, `/memory`, custom commands, todo tools | Durable generic instructions/memory; custom commands expand a prompt once rather than owning mutable mission state |
| OpenCode | Persistent session todo table plus Plan/Build agents and custom commands | Structured progress ledger, not a separately versioned completion contract |
| Roo Code | Orchestrator mode, `new_task`, todo tracking, parent/child “Boomerang” tasks | Strong task decomposition; root intent still belongs to the task/conversation rather than a narrow set/show/pause/clear goal object |
| Cline | One prompt-defined task, task history/checkpoints, todo/focus-chain state, auto-compact | “One task = one goal,” but changing or clearing only the objective is not a first-class state transition |
| Goose | Recipe `prompt`/`instructions`, retries, checks, max turns, subrecipes | Excellent reusable workflow/run specification, but changing the objective generally means launching/editing a recipe rather than mutating one live goal |
| OpenHands | Historical `Task.goal`/`RootTask` task tree | The old task tree was removed as obsolete in May 2025; current behavior is primarily event/conversation driven |
| Aider / Continue | Conversation, rules, plan modes, saved sessions | No independent durable objective lifecycle |

Useful details from this survey:

- Claude Code documents that its task checklist persists across context
  compaction. That is a good pattern for progress state, but not a substitute
  for the root completion criterion.
- Gemini CLI and OpenCode custom slash commands are prompt macros. They are
  excellent command extensibility, but invocation does not itself create
  authoritative mutable state or liveness.
- Goose's recipe `retry.checks` is a valuable verification-policy analogue:
  run, execute objective checks, retry if checks fail, and stop at a bounded
  limit. It belongs closer to GoalRunner's completion/retry policy than to
  memory or a trigger.
- Roo's orchestrator cleanly separates parent workflow context from child task
  contexts and returns concise completion summaries. This is relevant if a
  mission later coordinates multiple creatures or sub-agents.
- OpenHands is a warning against treating a generic task tree as automatically
  useful. Its historical `Task.goal`/`RootTask` implementation was explicitly
  removed as obsolete, suggesting that an abstraction must be connected to
  real runtime policy rather than merely model a hierarchy.

Primary adjacent-product references:

- [Claude Code interactive mode and task list](https://docs.anthropic.com/en/docs/claude-code/interactive-mode#task-list)
- [Gemini CLI custom commands](https://geminicli.com/docs/cli/custom-commands/)
- [Gemini CLI memory command source](https://github.com/google-gemini/gemini-cli/blob/main/packages/cli/src/ui/commands/memoryCommand.ts)
- [OpenCode custom commands](https://opencode.ai/docs/commands/)
- [OpenCode persistent todos](https://github.com/anomalyco/opencode/blob/dev/packages/opencode/src/session/todo.ts)
- [Roo Code Boomerang Tasks](https://docs.roocode.com/features/boomerang-tasks)
- [Cline task management](https://docs.cline.bot/core-workflows/task-management)
- [Cline auto-compact](https://docs.cline.bot/features/auto-compact)
- [Goose recipe reference](https://block.github.io/goose/docs/guides/recipes/recipe-reference)
- [OpenHands removal of obsolete task tree](https://github.com/All-Hands-AI/OpenHands/commit/fb516dfa0f8deca70a94425631186326b4fe8396)

## 3. KohakuTerrarium architecture relevant to Goals

KohakuTerrarium already has most of the ingredients, but they live at different
levels of the framework.

### 3.1 Scope and ownership

The four-layer hierarchy is:

```text
Studio -> Terrarium -> Creature -> controller/modules
```

A default Goal should be **creature/session scoped**, not graph-global:

- The controller, prompt, tool calls, and conversation belong to one creature.
- One graph can contain multiple peer creatures with distinct responsibilities.
- A terrarium-wide objective is a higher-level orchestration concept and should
  be modeled explicitly rather than accidentally shared through one
  creature's scratchpad.

### 3.2 Human slash commands

Human commands are represented by `UserCommand`, with `INPUT` and `AGENT`
layers and structured UI payloads:

- `src/kohakuterrarium/modules/user_command/base.py`
- `src/kohakuterrarium/modules/input/base.py`
- `src/kohakuterrarium/bootstrap/agent_init.py`

An exact `/goal` command is therefore a natural `BaseUserCommand` at
`CommandLayer.AGENT`. It can inspect and mutate agent/session state without an
LLM call.

Unknown slash names can fall back to a skill. This means a skill named `goal`
could produce a no-core prototype, but that path is model-mediated and cannot
guarantee parsing, state transitions, persistence, or completion authority.

There is also a surface inconsistency to fix for externally supplied commands:
Studio and Terrarium command APIs resolve directly from the built-in global
registry rather than the target agent's runtime command registry:

- `src/kohakuterrarium/studio/sessions/creature_command.py`
- `src/kohakuterrarium/terrarium/creature_ops.py`

A built-in Goal command would work through those paths. A plugin-provided Goal
command would not be universally reachable today.

### 3.3 Plugins

Plugins have excellent cross-cutting access:

- `pre_llm_call` can insert dynamic objective context on every model request.
- `on_event` can observe incoming events.
- pre/post tool and sub-agent hooks can enforce policies or account work.
- `runtime_services` can prototype exposing a goal state service to tools.
- `contribute_termination_check` can stop the current controller loop.
- plugin state can be stored in `SessionStore.state`.

Relevant files:

- `src/kohakuterrarium/modules/plugin/base.py`
- `src/kohakuterrarium/modules/plugin/manager.py`
- `src/kohakuterrarium/core/controller.py`
- `src/kohakuterrarium/core/executor.py`

Important limitations:

1. `inject_message_before_llm()` is one-shot. It is drained before the next
   request, so persistent objective context should be rendered by
   `pre_llm_call`, not queued once.
2. Plugin callbacks do not currently include a public **processing-end** or
   **agent-idle** callback.
3. `contribute_termination_check()` can only vote to stop. It cannot settle a
   GoalRun and arm a version-bound continuation after the turn ends.
4. The termination checker is created only when `config.termination` is
   present, so plugin termination participation is not fully independent of
   core termination configuration.
5. Plugins do not contribute human `UserCommand`s or model `Tool`s through one
   unified extension contract. They can publish runtime services and legacy
   controller `##commands##`, but Goal still needs separate registration paths.
6. `PluginContext.inject_event()` pushes directly into the controller queue. It
   does not independently run the agent's `_process_event()` boundary and is
   not a safe wake-idle API.
7. Plugin callbacks are intentionally error-isolated. That is appropriate for
   optional observers, but canonical GoalRun transitions need explicit failure
   semantics rather than a logged-and-skipped mutation.
8. Plugins are dynamically disableable, while an active GoalRun must either
   retain its runner or transition visibly to `BLOCKED`.
9. `PluginContext.set_state()` is an unversioned direct state write and cannot
   provide GoalRunRepository's compare-and-set and durable-ack contract.

### 3.4 Triggers and `TriggerEvent`

`TriggerEvent` is the universal inbound event envelope, and `TriggerManager`
correctly calls the agent's `_process_event()` boundary:

- `src/kohakuterrarium/core/events.py`
- `src/kohakuterrarium/modules/trigger/base.py`
- `src/kohakuterrarium/core/trigger_manager.py`

Triggers are useful for **external wake policy**:

- a deadline,
- a scheduled retry,
- periodic monitoring,
- waiting for an external condition.

A Goal itself should not be represented as a timer or condition trigger,
because continuation should occur immediately at an exact idle boundary, not
on a polling interval. A timer-based emulation introduces:

- latency,
- duplicate firings,
- races with queued user input,
- work starting while another request is pending,
- awkward cancellation/resume behavior,
- confusing ownership of goal state versus trigger state.

There is also a current persistence hole relevant to any trigger-based design:
`TriggerManager.add()` snapshots resumable triggers, while `remove()` does not
persist the reduced trigger list. A removed autonomous goal trigger could
reappear on resume.

### 3.5 Session persistence

`SessionStore` already supplies:

- per-agent state,
- append-only events,
- conversation snapshots,
- trigger snapshots,
- jobs/sub-agent data,
- search indexes,
- explicit checkpointing.

Relevant files:

- `src/kohakuterrarium/session/store.py`
- `src/kohakuterrarium/session/output.py`
- `src/kohakuterrarium/session/resume.py`

A prototype can store a goal record in `SessionStore.state`, but GoalRunner
needs typed GoalRun transitions and materialized snapshots through a
transactional GoalRunRepository. Scratchpad alone is a poor authoritative store
because:

- it is a string-to-string working-memory abstraction,
- its docs say “cleared on restart,” while resume currently restores it,
- ordinary scratchpad persistence happens at processing end,
- a consumed `/goal set ...` command may not produce a processing turn,
- a generic scratchpad `clear` should not silently destroy framework mission
  state.

Session persistence remains the backing mechanism, but GoalRunRepository must
be the only canonical writer and must durably acknowledge a transition before
command success.

### 3.6 Controller lifecycle and the missing idle seam

`Agent._process_event()` is the real serialized turn boundary. It owns:

- branch and turn bookkeeping,
- session event writes,
- user-input rendering,
- plugin event notification,
- the controller loop,
- final output/session bookkeeping.

Relevant files:

- `src/kohakuterrarium/core/agent_handlers.py`
- `src/kohakuterrarium/core/agent_turn.py`
- `src/kohakuterrarium/core/controller.py`

A goal continuation must be admitted **after** the prior `_process_event()` has
finished and only if no pending user or system work should win. The wake should
still travel through TriggerManager; the missing Agent primitive is a
version-bound conditional admission check.

Trying to schedule the next event from `pre_llm_call`, `post_llm_call`, a tool
hook, or a generic `on_event` callback is too early. Calling `_process_event()`
recursively from turn finalization would deadlock or race the held lock. A timer
is too late and imprecise. This is the core reason the full feature is not a
clean composition today.

## 4. Requirement-to-component fit

| Goal requirement | Existing component | Fit |
|---|---|---|
| `/goal` set/show/pause/resume/clear | `UserCommand` | Excellent |
| Structured current goal | `GoalDefinition` + `GoalRun` | Missing owning runtime; storage primitives exist |
| Audit/history | `GoalRunRepository` backed by Session | Needs transactional append+snapshot |
| Model sees current objective every request | GoalRunner context provider; plugin hook can prototype it | Partial |
| Objective survives compaction | final-request context from restored GoalRun | Missing canonical provider seam |
| Model inspect/create/propose completion | tools over a restricted GoalRunner handle | Tool mechanism exists; handle is missing |
| User/runtime authority split | `GoalRunner.mutate()` with actor/version validation | Missing canonical owner |
| External scheduled retry | resumable trigger | Excellent |
| Current-turn stop | termination checker | Partial |
| Continue when safely idle | `GoalContinuationTrigger` + `ConditionalTurnRequest` | Trigger path exists; conditional admission is missing |
| Pause on interrupt/error | normalized `TurnOutcome` settled by GoalRunner | Missing |
| Account every model round/tool/elapsed interval | hooks expose pieces, not a unified turn/usage lifecycle | Partial |
| Resume active GoalRun safely | session restore exists; runner reconciliation does not | Partial |
| Universal Goal command/API surface | current APIs bypass an agent-owned runtime registry | Missing |
| GoalRun status in all UIs | generic output events can carry it, but no first-class snapshot model | Partial |

## 5. Can `/goal` be implemented as a combination of existing components?

### 5.1 Mechanically yes, architecturally no

A useful pinned-objective prototype can be assembled now from:

- `GoalCommand(BaseUserCommand)` for set/show/pause/resume/clear;
- a typed service over `SessionStore.state`;
- `pre_llm_call()` for bounded user-authority context;
- ordinary tools for inspect and completion proposals;
- budget and trigger plugins for optional constraints and scheduled wakes.

That prototype demonstrates that GoalRunner should **reuse** commands,
sessions, prompt assembly, tools, triggers, and plugins. It does not establish
that Goal belongs to any one of them. Even manual/pinned mode has authoritative
revision, completion, resume, and actor-authority semantics. Implementing those
semantics in plugin-scoped state would create a temporary architecture that
must be replaced before autonomous mode can be safe.

Therefore the product can be approximated with existing pieces, but the owning
runtime should begin as `GoalRunner(autonomy="manual")`. Existing components
remain its concrete collaborators rather than jointly pretending to own a run.

### 5.2 Autonomous pursuit exposes the missing component most clearly

The full behavior requires host-owned facts and atomicity that no current
single component exposes:

- exact turn start/end/error/interrupt outcome,
- exact transition to idle,
- knowledge of queued user input and other pending work,
- safe scheduling after the processing lock is released,
- no-progress detection based on what the turn actually did,
- scoped accounting of all LLM and tool work,
- recovery policy after process/session resume,
- durable pause gates when human input is required.

A proof of concept can reach into private fields such as `_processing_lock`,
`_pending_mid_turn_inputs`, `_turn_usage_accum`, and `_process_event`, but that
would be coupling to implementation details rather than composing the public
framework.

Therefore the accurate answer is:

- **Mechanisms:** mostly reusable from existing components.
- **Owning runtime:** missing even for a durable manual GoalRun.
- **Autonomous continuation:** additionally requires conditional Agent
  admission on the existing Trigger path.

That owner is GoalRunner, backed by GoalRunRepository and
GoalContinuationTrigger.

## 6. The concrete construct: GoalRunner

### 6.1 Why `Drive` was the wrong component proposal

`Drive` names a useful semantic property—persistent motivation—but not a
physical subsystem. In the previous proposal, the supposed Drive only decided
policy while `DriveManager`, Session, TriggerManager, and the Agent scheduler
did the actual work. That makes Drive a strategy object split across several
owners, unlike KT's existing components:

```text
Controller    actually runs an LLM deliberation loop
Tool          actually executes an operation
Trigger       actually waits and emits a TriggerEvent
Input/Output  actually receives or delivers data
Sub-agent     actually runs another controller
Plugin        actually wraps or patches those operations
```

The new construct should likewise be a runtime object with a concrete lifecycle,
owned state, inputs, and outputs. For `/goal`, that object is a **GoalRunner**.

> A GoalRunner owns one durable GoalRun and repeatedly drives ordinary Agent
> turns until that run reaches a terminal or waiting state.

The goal is its specification. The run is its durable state. The runner is the
physical component.

### 6.2 What physically exists

| Construct | Physical responsibility |
|---|---|
| `GoalDefinition` | Immutable/revisioned objective, constraints, and completion checks. Data. |
| `GoalRun` | Persisted instance: run id, definition revision, status/version, limits, usage, evidence, pending dependencies, and no-progress count. |
| `GoalRunner` | Live creature-scoped runtime object that loads/mutates the GoalRun, contributes controller context, settles turn outcomes, and asks its continuation Trigger to fire when more work is needed. |
| `GoalRunRepository` | Transactional persistence for the event and materialized GoalRun snapshot. |
| `GoalContinuationTrigger` | Concrete resumable trigger that waits until the GoalRunner arms it, then emits a conditional continuation `TriggerEvent`. |
| `ConditionalTurnRequest` | Versioned condition attached to that event and rechecked by the Agent immediately before starting the turn. |

This is deliberately one built-in component, not a speculative generic
`drives:` family. A generic `RunSupervisor` or `TaskRunner` module type should be
extracted only after a second concrete feature demonstrates the same lifecycle.

### 6.3 Runtime shape

A GoalRunner is installed at most once per creature/session:

```yaml
goal:
  enabled: true
  autonomy: manual       # manual | idle
  max_no_progress: 1
  max_continuations: 50
  verification: evidence
```

It has real resources and lifecycle methods:

```python
class GoalRunner:
    async def start(self, session: SessionStore) -> None:
        """Open repository, restore GoalRun, register context/tools/trigger."""

    async def stop(self) -> None:
        """Disarm continuation trigger, flush state, unregister adapters."""

    async def mutate(
        self,
        command: GoalCommand,
        *,
        actor: Principal,
        if_version: int | None,
        request_id: str,
    ) -> GoalSnapshot: ...

    async def settle(self, outcome: TurnOutcome) -> GoalSnapshot | None: ...

    def context_for(self, call: ModelCallContext) -> UserContextFacet | None: ...

    async def arm_continuation(self) -> None: ...
```

Internally it owns:

```text
_repository             GoalRunRepository
_continuation_trigger   GoalContinuationTrigger
_current                GoalSnapshot | None
_mutation_lock          serializes state changes
_registration           command/tool/context/output adapters
```

That makes it comparable to `TriggerManager` or `SubAgentManager`: there is an
object in memory, it starts and stops, it owns collaborators, and every state
transition goes through it.

### 6.4 GoalRun state

```python
@dataclass(frozen=True)
class GoalRun:
    run_id: str
    goal_id: str
    goal_revision: int
    state_version: int
    status: GoalRunStatus
    objective: str
    completion_checks: tuple[CompletionCheck, ...]
    constraints: tuple[str, ...]
    limits: GoalLimits
    usage: GoalUsage
    evidence: tuple[EvidenceRef, ...]
    waiting_on: tuple[DependencyRef, ...]
    continuation_count: int
    no_progress_count: int
    created_by: PrincipalRef
    created_at: str
    updated_at: str
```

Suggested status values:

```text
ACTIVE | WAITING | PAUSED | BLOCKED | LIMITED
| COMPLETED | FAILED | CANCELLED
```

A GoalRun is not another background `JobStatus`. Jobs represent one tool,
command, or sub-agent execution. A GoalRun spans many Agent turns and Jobs and
owns the condition under which that whole pursuit ends.

### 6.5 The physical continuation path

Do not create a second scheduler beside TriggerManager. Reuse the real trigger
path and add the one missing Agent primitive: conditional admission.

```text
controller turn finishes
  -> Agent creates normalized TurnOutcome
  -> GoalRunner.settle(outcome)
  -> GoalRunRepository atomically writes transition + snapshot
  -> if ACTIVE and more work is justified:
       GoalRunner arms GoalContinuationTrigger(run_id, state_version)
  -> trigger emits goal_continue TriggerEvent
  -> TriggerManager calls Agent._process_event(event)
  -> Agent validates ConditionalTurnRequest under its processing/admission lock
  -> if run version still matches and no user work supersedes it: start turn
  -> otherwise drop the stale continuation event
```

The event carries identifiers and preconditions, not a mutable GoalRun:

```python
@dataclass(frozen=True)
class ConditionalTurnRequest:
    source: Literal["goal"]
    run_id: str
    expected_version: int
    dedupe_key: str
    priority: int = LOW_PRIORITY
```

This keeps responsibilities concrete:

- `GoalRunner` decides that its GoalRun needs more work.
- `GoalContinuationTrigger` performs the wake.
- `TriggerManager` delivers the event.
- `Agent` owns race-safe admission.
- `Controller` performs the next turn.

### 6.6 Interaction with existing components

| Component | GoalRunner interaction |
|---|---|
| **Controller** | GoalRunner registers a mandatory context provider. After the turn, Agent gives it a normalized `TurnOutcome` containing usage, actions, errors, interruption, and evidence references. |
| **Input/UserCommand** | `/goal` is an adapter to `GoalRunner.mutate()`. It never writes session state directly. |
| **Tool** | `get_goal`, `append_goal_evidence`, `report_goal_blocked`, and `propose_goal_completion` call a restricted GoalRunner handle with run/version preconditions. |
| **Trigger** | GoalRunner owns one internal resumable `GoalContinuationTrigger` and may also wait on ordinary timer/condition/job triggers. Trigger remains the only component that wakes an idle Agent. |
| **I/O** | GoalRunner emits typed `goal_run.*` OutputEvents and accepts UI/API commands through the same mutation interface. |
| **Sub-agent** | Delegations are tagged with `goal_run_id`; their Job completion becomes a TurnOutcome/dependency event. A child cannot directly complete the parent GoalRun. |
| **Plugin** | Plugins patch GoalRunner through validated hooks described below. They do not own the GoalRun or continuation trigger. |
| **Session** | `GoalRunRepository` uses a dedicated table or transaction-capable store, not scratchpad or `plugin:*` keys. |
| **Jobs** | Job IDs may be recorded in `waiting_on`; completion re-enters GoalRunner through ordinary events. |
| **Terrarium/channels** | GoalRunner is creature-scoped. Graph-wide campaigns should coordinate several creature GoalRuns rather than share one mutable record. |

### 6.7 Repository and durability contract

`GoalRunRepository` is necessary because the current `SessionStore` event cache
flushes by count/time. “Command succeeded” cannot mean “the write might flush
within a second.” The repository needs one transaction boundary:

```python
class GoalRunRepository:
    async def apply(
        self,
        transition: GoalTransition,
        *,
        expected_version: int,
        request_id: str,
    ) -> GoalSnapshot:
        """Atomically append transition, update snapshot, and durably commit."""
```

Required behavior:

- compare-and-set on `state_version`;
- idempotency by `request_id`;
- transition and snapshot committed atomically;
- durable acknowledgement before returning success;
- explicit recovery of `ACTIVE`/`WAITING` runs;
- visible `BLOCKED(recovery_required)` after an ambiguous side-effecting crash.

This can be backed by new SessionStore transaction support or a dedicated Goal
Run table, but the contract belongs to the repository rather than ordinary
cached state assignment.

### 6.8 Plugin patch surface

A plugin patches concrete GoalRunner operations:

```python
authorize_goal_command(snapshot, command, actor) -> command | Reject
tighten_goal_limits(snapshot, limits) -> GoalLimits
add_goal_completion_checks(snapshot) -> Sequence[CompletionCheck]
decorate_goal_context(snapshot, facet) -> UserContextFacet
veto_goal_turn(snapshot, request) -> request | Reject
annotate_goal_progress(snapshot, outcome) -> ProgressAnnotations
on_goal_transition(transition, snapshot) -> None
```

Examples:

- budget plugin lowers token/time/turn limits;
- permission plugin rejects autonomous continuation under unsafe permissions;
- verifier plugin adds deterministic test/benchmark checks;
- organization plugin restricts who can replace or resume the GoalRun;
- UI plugin decorates status and progress.

Core validates patch monotonicity. Plugins may tighten policy or add evidence;
they may not:

- rewrite run/goal identity or objective text;
- loosen limits, permissions, or autonomy;
- directly mark a run complete;
- remove mandatory context/checks;
- arm the continuation trigger themselves;
- write repository state directly.

Optional decorators/observers remain fail-open. A required authorization,
budget, or verifier patch is recorded by plugin identity/version in GoalRun
state and fails closed to `BLOCKED(policy_unavailable)` when missing.

### 6.9 Why not make GoalRunner a plugin?

Current plugins are dynamically disableable and their ordinary exceptions are
logged and skipped. `PluginContext.set_state()` is an unversioned write, and
`inject_event()` bypasses the full Agent trigger/admission path. Those are good
semantics for patches, but not for an object promising durable run ownership.

GoalRunner may be **installed by a package** and extensively patched by
plugins; it should not inherit ordinary plugin failure and persistence
semantics.

### 6.10 When to generalize

Do not add `RunnerModule` yet merely because a generic name sounds elegant.
First implement GoalRunner and observe whether another physical facility needs
the same contract, for example:

- a durable deployment run;
- an experiment/evaluation run;
- a remediation run.

If two implementations share lifecycle, repository, trigger, context, and
settlement behavior, extract:

```text
RunDefinition
DurableRun
RunRunner / RunSupervisor protocol
ConditionalTurnRequest
```

Until then, `GoalRunner` is the honest abstraction: concrete enough to build and
narrow enough not to invent a motivational ontology for the whole framework.

## 7. Why existing components are individually insufficient

### Plugin alone

Correct as the patch/constraint layer, not the run owner. Current plugins are
dynamically disableable and ordinary failures are logged and skipped. A plugin
can decorate GoalRunner operations, but a GoalRun cannot inherit fail-open
persistence or lifecycle semantics.

### Trigger alone

Trigger is a required collaborator, not the whole feature. It can physically
wake the Agent, but it does not own the objective revision, evidence, limits,
completion checks, turn settlement, or command authority. GoalRunner arms a
GoalContinuationTrigger; it does not replace Trigger.

### Skill alone

A skill supplies procedure text. It cannot own a live runtime object, enforce
versioned state transitions, or durably reconcile an interrupted run.

### Tool alone

A tool executes one operation. Goal tools are adapters into GoalRunner; they do
not keep context present or receive every turn outcome.

### UserCommand alone

A command is an entry point. `/goal` starts or mutates GoalRunner but does not
remain alive after invocation.

### Scratchpad/memory alone

These store or retrieve information. They do not have start/stop behavior,
transactional state transitions, a continuation trigger, or settlement logic.

### Termination checker alone

It can stop a controller loop. GoalRunner must also settle why that turn ended,
update the GoalRun, and decide whether to arm another wake.

### Job alone

Current Jobs track one tool/sub-agent/command execution. A GoalRun spans many
Agent turns and Jobs and owns the completion condition for the overall pursuit.
Adding `JobType.GOAL` would not create context injection, turn settlement,
continuation, recovery, or verification.

## 8. Other concrete runners this may eventually generalize to

Do not use these examples to justify a generic module before GoalRunner exists.
They are candidates for later comparison:

- **ExperimentRunner**: run trial -> collect metric -> choose/retry -> stop on
  convergence or budget.
- **DeploymentRunner**: deploy -> await health trigger -> verify -> retry or
  roll back -> await approval.
- **RemediationRunner**: receive incident trigger -> attempt bounded repair ->
  await propagation -> escalate or complete.
- **ResearchRunner**: perform investigation turns -> maintain evidence ledger ->
  wait for inputs -> produce an auditable report.

If these concrete objects truly share `start/stop`, transactional run state,
turn settlement, context contribution, trigger arming, and conditional
admission, extract a `DurableRunner` protocol then. Until that evidence exists,
`GoalRunner` should remain a focused built-in facility.

A graph-wide campaign is also not one shared GoalRun. It is an orchestrator
coordinating creature-scoped runs through channels and child run identities.

## 9. Proposed implementation path

### Phase A: GoalRunner in manual mode

1. Add `GoalDefinition`, `GoalRun`, `GoalSnapshot`, `GoalTransition`, and
   `GoalRunner` under a focused goal package.
2. Add `GoalRunRepository` with compare-and-set, idempotency, atomic
   transition+snapshot commit, and durable acknowledgement.
3. Bind Session before `GoalRunner.start()` can restore or mutate state. This
   requires addressing Terrarium's current start-before-session-attach order.
4. Normalize `TurnOutcome` across success, interrupt, controller error,
   termination, timeout, and cancellation.
5. Implement `/goal` and Goal model tools as adapters to `GoalRunner.mutate()`.
6. Register a mandatory context provider at final model-request assembly.
7. Emit typed `goal_run.*` OutputEvents and expose one GoalSnapshot through
   Studio/API/session readers.

Manual mode keeps the GoalRun durable and visible but never arms continuation.

### Phase B: continuation using the existing Trigger path

1. Implement one internal resumable `GoalContinuationTrigger` owned by
   GoalRunner.
2. Add `ConditionalTurnRequest` validation to Agent event admission rather than
   building another scheduler.
3. Include `run_id`, expected state version, dedupe key, and low priority in the
   continuation event.
4. Recheck the request immediately before the event becomes a turn; stale
   requests are discarded.
5. Ensure user input/pending external work supersedes an unstarted goal
   continuation.
6. Persist trigger removal/disarming so a cancelled GoalRun cannot reappear on
   resume.
7. Add no-progress limits and a non-disableable emergency continuation cap.

### Phase C: plugin patch points

1. Add validated hooks for command authorization, limit tightening, completion
   checks, context decoration, turn veto, progress annotation, and transition
   observation.
2. Separate fail-open decorator/observer hooks from fail-closed required policy
   hooks.
3. Pin required policy plugin identity/version in GoalRun state; missing policy
   transitions the run to `BLOCKED(policy_unavailable)`.
4. Adapt budget, permission, sandbox, and verification plugins through these
   hooks. Plugins may tighten policy but never loosen it or write GoalRun state.
5. Use one Goal command/runtime registry consistently through input, CLI/TUI,
   Studio, Terrarium, HTTP, and remote forwarding.

### Phase D: verification, dependencies, and recovery

- deterministic completion checks and optional evaluator checks;
- typed `waiting_on` Job/Trigger/user dependencies;
- child GoalRun lineage for delegated work;
- explicit handling of ambiguous side-effecting crashes;
- branch/fork semantics and evidence provenance;
- only then evaluate whether a generic DurableRunner protocol is warranted.

## 10. Critical invariants and tests

1. GoalDefinition revisions are immutable; replacing/editing invalidates stale
   commands, tools, and continuation events.
2. Exactly one current objective projection appears in every relevant model
   request and cannot be lost to compaction.
3. Accepted commands atomically persist transition and snapshot before success.
4. `request_id` makes command retries idempotent.
5. Pause, clear, replace, interrupt, and user input disarm or supersede an
   unstarted continuation.
6. TriggerManager remains the only wake path; GoalRunner cannot call
   `_process_event()` directly.
7. Agent conditionally admits a continuation using current run version and
   pending-input state.
8. A no-action continuation cannot spin forever.
9. Budget exhaustion yields `LIMITED`, never `COMPLETED`.
10. Model completion is a proposal with evidence, not an unrestricted state
    write.
11. Missing runner/verifier/required plugin code on resume becomes visibly
    `BLOCKED`, never silently inert.
12. An ambiguous side-effecting crash is not automatically replayed.
13. GoalRun state is creature-scoped and does not collide in a shared graph
    session.
14. Plugin patches may only tighten or annotate within declared authority.
15. Command behavior is identical across all local and remote control surfaces.

## 11. Final recommendation

Do **not** add `Drive` as a new module family.

Implement one concrete creature runtime:

```text
GoalRunner
  owns GoalRun lifecycle
  owns Goal command/tool/context/output adapters
  owns GoalRunRepository
  owns and arms GoalContinuationTrigger
  receives normalized TurnOutcome
  starts and stops with the creature
```

Its collaborators remain the existing physical components:

```text
Input/UserCommand -> GoalRunner.mutate()
Controller        <- GoalRunner context
Controller result -> GoalRunner.settle()
GoalRunner        -> GoalRunRepository
GoalRunner        -> arm GoalContinuationTrigger
TriggerManager    -> conditional TriggerEvent
Agent             -> validate and admit the turn
Tools             -> restricted GoalRunner handle
Output            <- goal_run transition/snapshot
Plugins           -> patch concrete GoalRunner operations
```

The only new core-general primitive required for autonomous continuation is a
**conditional event admission contract** on the Agent, so a TriggerEvent can be
dropped if its run/version precondition became stale or user work superseded it.

Plugins patch GoalRunner as follows:

```text
authorize_goal_command
tighten_goal_limits
add_goal_completion_checks
decorate_goal_context
veto_goal_turn
annotate_goal_progress
on_goal_transition
```

They do not own repository state and do not enqueue turns.

The corrected design sentence is:

> `/goal` is a durable run. GoalRunner is the physical object that owns that run;
> Trigger wakes it, Agent admits it, Controller advances it, Session persists
> it, and plugins patch its policies.
