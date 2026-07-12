# Drive runtime resource — Phase 0 spike findings

> **Status:** engineering input for Phases B and E. Investigation only; no
> `src/` or `tests/` changes were made. Prototype code lives in the session
> scratchpad (`drive_repo_spike.py`), not in the tree.
>
> **Baseline inspected:** `main` @ `9af5362e` (2026-07-11).
>
> **Environment:** Windows 11, repo venv Python 3.13.13, bundled sqlite
> 3.53.0, `kohakuvault` 0.8.2.

Each question below ends with **one** recommendation. Evidence is cited as
`path:line`.

---

## Question 1 — Persistent repository strategy (feeds Phase B)

### What KohakuVault actually is

`KVault` (`.venv/Lib/site-packages/kohakuvault/proxy.py:115`) is a Rust/PyO3
key→bytes store: one `_KVault` per `(file, table)`. Its full compiled method
surface is:

```
['auto_pack_enabled', 'checkpoint_wal', 'delete', 'disable_auto_pack',
 'disable_cache', 'disable_headers', 'enable_auto_pack', 'enable_cache',
 'enable_headers', 'exists', 'flush_cache', 'get', 'get_to_file',
 'headers_enabled', 'len', 'optimize', 'put', 'put_stream', 'scan_keys',
 'set_cache_locked']
```

There is **no** transaction / begin / commit / savepoint, and **no** access
to the underlying `sqlite3` connection (it is owned by Rust). `set_cache_locked`
(`proxy.py:788` `lock_cache`) only defers a write-back-cache flush — it is not a
DB transaction and gives no crash atomicity. **Conclusion: KohakuVault cannot
provide the atomic multi-row commit the Drive repository requires** (design
§7.2). This confirms impl-plan Phase 0 / §10 risk row 1.

### How SessionStore uses the file today

`SessionStore._open_tables()` (`src/kohakuterrarium/session/store.py:161-186`)
opens **nine** separate `_KVault`/`TextVault` handles — `meta`, `state`,
`events`, `channels`, `subagents`, `jobs`, `conversation`, `turn_rollup`, `fts`
— **all against the same `.kohakutr` file**, each a distinct SQLite connection.
WAL is on by default (`KVault.__init__ ... enable_wal=True`, `proxy.py:164,207`).
So **multiple connections to one `.kohakutr` in WAL mode is already the
production norm** — a Drive connection is the tenth, not a novel pattern.

Writer exclusivity is an OS advisory lock on a sidecar `.lock` file
(`session/store_lock.py:19-36`, `acquire_writer_lock`), taken only when
`writer_lock=True`; it is **not** SQLite-level and does not serialise
individual writes. Windows teardown requires dropping the native handle
(`del table._inner`) or the file stays locked with WinError 32
(`store_lock.py:45-68`, `close_tables`).

Fork and merge/split are **logical row copies, not file copies**:
`store_fork.perform_fork` opens a fresh dest file and `_copy_table`s row by row
(`session/store_fork.py:321-427`); `session_coord.copy_events_into` copies only
the **events** table via `append_event` (`terrarium/session_coord.py:43-75`).
So Drive tables **do not ride along automatically** through fork/merge/split
regardless of storage choice — they need explicit Drive-aware copy/move hooks in
Phase F (already budgeted: `session_coord.py +100–220`, `drive_topology.py`).
The one path that *is* a raw byte copy is the resume→worker mirror
(`SessionStore.checkpoint()` docstring, `store.py:842-853`); same-file Drive
tables ride that for free, a sidecar file would not.

### Options weighed

| Option | Atomicity | Windows/WAL | Fork/merge | Verdict |
|---|---|---|---|---|
| (a) Drive tables via KVault's own sqlite conn | — | — | — | **Impossible**: conn is Rust-owned, unreachable in Python |
| (b) 2nd `sqlite3` conn, Drive tables in the same `.kohakutr` | Real BEGIN/COMMIT/SAVEPOINT | Coexists in WAL (proven) | Rides byte-copy mirror; needs explicit hook for row-copy fork/merge | **RECOMMENDED** |
| (c) sidecar `<graph>.drives.sqlite` | Real, own WAL, zero KVault contention | Own file+lock | Needs explicit hook for *every* copy path incl. mirror; cross-file crash gap | Rejected for v1 |
| (d) extend KohakuVault (Rust) | Real | — | — | Rejected: upstream Rust change, out of v1 scope |

Option (b) matches impl-plan Phase 0 "option 2" and design §7.1 ("durable in the
session file"). Its only real cost vs (c) is sharing the file's single WAL
writer with KVault — which the prototype proves safe.

### Prototype results (`drive_repo_spike.py`, repo venv)

```
python: 3.13.13  sqlite3: 3.53.0

=== TEST 1: atomic all-or-nothing (crash between stages) ===
  injected: injected crash after drive row
  crash_after=drive      rows_on_reopen={'drives': 0, 'assignments': 0, 'audit': 0, 'outbox': 0} -> ROLLED BACK (all zero)
  injected: injected crash after assignment row
  crash_after=assignment rows_on_reopen={'drives': 0, 'assignments': 0, 'audit': 0, 'outbox': 0} -> ROLLED BACK (all zero)
  injected: injected crash after audit row
  crash_after=audit      rows_on_reopen={'drives': 0, 'assignments': 0, 'audit': 0, 'outbox': 0} -> ROLLED BACK (all zero)
  clean commit         rows_on_reopen={'drives': 1, 'assignments': 1, 'audit': 1, 'outbox': 1} -> PERSISTED
  RESULT: PASS

=== TEST 2: CAS concurrency (exactly one winner) ===
  results per thread: {'A': 1, 'B': 0}
  winners=['A'] losers=['B']
  final revision=2 status='touched-by-A' audit=['create', 'update-A']
  RESULT: PASS  (exactly one winner, revision advanced once, one audit row)

=== TEST 3: 2nd connection on a LIVE SessionStore .kohakutr ===
  file journal_mode (as seen by 2nd conn): wal
  created Drive tables via 2nd connection: OK
  concurrent writers finished in 0.26s  deadlocked=False
  KVault: events=200 turn_count=199
  Drive : drives=200 outbox=200
  PRAGMA integrity_check -> ok
  after close+reopen: KVault events=200 Drive drives=200
  RESULT: PASS

=== SUMMARY ===
  Test 1 atomicity           : PASS
  Test 2 CAS                 : PASS
  Test 3 live-coexistence    : PASS
```

- **Atomicity**: one `BEGIN IMMEDIATE` covering drive+assignment+audit+outbox;
  an exception injected after any stage `ROLLBACK`s all four rows, verified on a
  fresh reopen (durable, not in-memory). A clean commit persists all four.
- **CAS**: `UPDATE ... SET revision=revision+1 WHERE drive_id=? AND revision=?`
  under a two-thread barrier → exactly one thread sees `rowcount==1`; revision
  advances exactly once; exactly one audit row. (This is the correct behaviour;
  the initial `FAIL` in the first run was a bug in the test's own assertion,
  since fixed.)
- **Live coexistence**: with a real `SessionStore(writer_lock=True)` holding the
  `.lock` + 9 KVault WAL connections, a 2nd `sqlite3` connection created Drive
  tables and ran 200 interleaved commits while KVault wrote 200 events + state
  concurrently. No deadlock, `PRAGMA integrity_check -> ok`, both datasets
  intact across close+reopen.

Supplementary Windows lifecycle check:

```
unlink with Drive-conn-open: BLOCKED as expected -> PermissionError: 32
unlink after BOTH closed: SUCCEEDED (file lifecycle clean)
```

An open Drive connection blocks `unlink`/rename with WinError 32 exactly like
KVault's native handles; after both close, the file is movable.

### Recommendation

**Adopt (b): a dedicated `sqlite3` connection owning `drive_*` tables inside the
same physical file** — the `.kohakutr` when a session is attached; a standalone
`.sqlite` when `drive_store=` supplies one; `MemoryDriveRepository` when no
session (design §7.1 mode table). Non-negotiable integration constraints proven
here:

1. Open with `isolation_level=None` and explicit `BEGIN IMMEDIATE ... COMMIT`;
   set `PRAGMA busy_timeout` (≥5000 ms) so the shared WAL writer contends
   cleanly against KVault instead of raising `SQLITE_BUSY`.
2. The Drive connection **must be closed inside `SessionStore.close()`'s
   teardown** (alongside `close_tables`) and its handle dropped, or fork /
   merge / split file operations fail on Windows.
3. Phase F must add **explicit Drive-aware copy/move** into
   `store_fork.perform_fork` and `session_coord` merge/split — row-copy paths do
   not carry non-events tables.
4. `drive_*` table names are private to the repository; KVault never touches
   them, so no session-format collision. A `session/version.py` bump is only
   needed if old-file open must assert schema presence (Phase B decides).

### Addendum 2026-07-12 — reversed to Option (c) sidecar (resume livelock)

Option (b) was adopted through Phases B–H, but a Drive-enabled **resume** on a
worker deadlocked in practice (journeys 32d/32g). Root cause: the prototype's
Test 3 measured *steady-state* interleaving, not the **resume window**. On
resume the agent replays its conversation and calls `save_state` in a tight loop
(KVault, `_with_retries` on `SQLITE_BUSY`) at the same instant the Drive
dispatcher starts claiming/redelivering (its own `BEGIN IMMEDIATE`). Two writers
on the *same file's single WAL writer* each hold `busy_timeout` against the
other; with the agent loop re-arming continuously the dispatcher never wins a
write and resume does not settle. Deferring the dispatcher to the restoration
barrier (§6.5) narrowed the window but the post-resume steady state still
serialized both writers onto one lock — a bounded in-process repro still took
~53 s (vs ~4 s once decoupled).

**Decision: switch the session-attached repository to a dedicated sidecar file
`<name>.kohakutr.drives` (the previously-rejected Option (c)).** Different file
⇒ different sqlite database ⇒ no shared WAL writer, so Drive writes and
`save_state` never contend. This resolves the only reason (b) was preferred over
(c) — the "rides the byte-copy mirror for free" convenience — which was never
load-bearing: Phase F already carries Drives through fork/merge/split with
explicit row-copy hooks, and the resume→worker mirror re-derives Drive rows
through those same paths, not the raw byte copy. Concretely:

- `open_session_drive_repository` derives the sidecar path and opens the repo
  there; the companion-closer + WinError-32 close-before-move contract now
  applies to the **sidecar** file (its move test carries both files).
- **Fork** (§6.8) copies only the `.kohakutr`, never the sidecar, so a fork is
  born with zero Drives by construction; `store_fork`'s `drive_*` purge stays as
  a belt for legacy same-file files.
- **Merge/split** capture references the repo's own path, which is now the
  sidecar — no code change beyond the open site.
- **Legacy same-file sessions** (written under (b)) are migrated once, on first
  attach: `open_session_drive_repository` detects `drive_*` rows inside the
  `.kohakutr` and copies them into a fresh sidecar atomically (temp file +
  rename), leaving the `.kohakutr` untouched. Idempotent by the sidecar's
  existence; logged.

Constraints 1–3 above still hold, now against the sidecar file. Constraint 4 is
moot (the sidecar shares no file with KVault). The steady-state isolation is
pinned by `test_sidecar_isolates_drive_and_session_writes`; the resume repro
(`test_resume_drive_enabled_session_completes`) went from hanging to ~4 s.

---

## Question 2 — Public creature ingress + turn-settlement seam (feeds Phase E)

### What exists today

- `Agent.inject_event(event: TriggerEvent) -> bool` **already exists and is
  public** (`src/kohakuterrarium/core/agent.py:779-783`); it calls
  `_process_event(event)` and returns its bool. So a public path to inject an
  arbitrary `TriggerEvent` already exists on `Agent`.
- **`Creature` does not expose it** — `creature_host.py` only forwards
  `inject_input` (`creature_host.py:281-288`) and offers `run`/`run_stream`
  (`creature_host.py:244-259`) which build a `user_input` event internally.
- `Agent.run` / `_drive_turn` (`core/agent_turn.py:42-174`) **already implement
  correlated single-event settlement**: `_drive_turn` builds one event, attaches
  a scoped `TurnCapture` secondary sink, `await`s `self._process_event(event)`,
  and returns a `TurnResult` with `status ∈ {ok, error, timeout, interrupted}`
  (`core/turn.py:55-75`). But it builds its own `create_user_input_event`
  (`agent_turn.py:133`) and calls the **private** `_process_event`.

### The three sub-questions

**(a) Inject a `TriggerEvent` without `_process_event`.** `Agent.inject_event`
does exactly this publicly today; it just isn't surfaced on `Creature`.

**(b) Rejected-because-stopped vs admitted.** `_process_event`
(`core/agent_handlers.py:112-300`) after acquiring the lock checks
`if not self._running:` (`agent_handlers.py:177-190`) → drops the event and
returns `False` (raises `AgentNotRunningError` only for strict `user_input`).
A stackable event arriving mid-turn is buffered and also returns `False`
(`agent_handlers.py:153-170`). A **non-stackable** event (Drive uses
`stackable=False`, design §5.1) skips buffering and waits for the lock, so for a
Drive event a `False` return means *stopped* unambiguously and `True` means it
ran. The coarse bool is therefore usable but conflates "stopped" and "buffered"
for stackable events — a typed admission result is cleaner.

**(c) Correlated settlement (ok/error/interrupted) of the turn that consumed
THAT event.** Not available for arbitrary events today. Turn settlement happens
in `_process_event_with_controller` → `_run_controller_loop` →
`_finalize_processing` (`agent_handlers.py:306-346, 789`); errors are caught and
surfaced as a `processing_error` activity, which `TurnCapture` maps onto
`TurnResult.error` (`core/turn.py:136-165`). Only `run`/`_drive_turn` wire that
capture to a specific event — and only for a self-built `user_input` event.

**Does `TriggerEvent.context` survive to finalization?** Yes. `context` is a
free `dict[str, Any]` (`core/events.py:61-67`) passed unchanged through
`_process_event(event)` → `_process_event_with_controller(event, ...)` →
`_finalize_processing(event, ...)`. So `context["delivery_id"]` /
`context["drive_id"]` (design §5.1) reach turn end. `TurnResult` itself has **no**
correlation field (`core/turn.py:55-71`).

### Recommendation

Add a thin, additive settlement-returning ingress; reuse the existing
`_drive_turn` machinery rather than duplicating it.

1. **`core/agent_turn.py`** — refactor `_drive_turn` to accept a *prebuilt*
   `TriggerEvent` (extract the `create_user_input_event` step) and add:
   ```python
   async def run_event(
       self, event: TriggerEvent, *,
       timeout: float | None = None,
       raise_on_error: bool = False,
   ) -> TurnResult: ...
   ```
   It drives the given event through the same capture path and returns the
   correlated `TurnResult`. Pre-check `self._running` and return
   `TurnResult(status="rejected")` (new status literal) when stopped, so
   admitted-vs-rejected is explicit and no `_process_event` change is needed.

2. **`terrarium/creature_host.py`** — add the public creature seam:
   ```python
   async def inject_event(
       self, event: TriggerEvent, *,
       correlation_id: str | None = None,
       timeout: float | None = None,
       raise_on_error: bool = False,
   ) -> TurnResult: ...
   ```
   DriveManager puts `delivery_id` in `event.context` and holds it; the returned
   `TurnResult` *is* the correlated settlement (status distinguishes
   rejected / ok / error / timeout / interrupted). This is the admission +
   acknowledgement split of design §5.2 collapsed into one awaitable — the
   dispatcher `await`s it under its lease.

3. **`core/turn.py`** *(optional)* — add `correlation_id: str | None = None` to
   `TurnResult`/`TurnEnded` so an out-of-band `attach()` observer can also match
   settlements; not required when the dispatcher awaits `inject_event` directly.

No private-method dependency; `Agent._process_event` stays untouched.

---

## Question 3 — Restoration barrier placement (feeds Phases E/F)

Design §6.5 requires:
`construct → restore state → attach session+DriveRepository → replay topology →
start → startup trigger settled → restoration_ready → reconcile Drives`, and no
delivery before that barrier.

### Current ordering per path

**Fresh `add_creature` (start=True) — INVERTED.**
`engine.py:341-342` `if start: await creature.start()` runs **before**
`engine.py:349-351` `await _autosession.attach_for_new_creature(...)`. The
docstring is explicit: "resolve the `session=` argument AFTER the agent starts"
(`engine.py:343-348`). So the creature starts, spawns `_drive_input`, and can
fire its startup trigger **before the session store is attached**. This is the
design §6.5 "some construction paths start before attach" case.

**`apply_recipe` / `from_recipe` (start=True) — INVERTED.**
`_recipe.apply_recipe` starts every creature at step 8
(`terrarium/recipe.py:239-242`), then `engine.apply_recipe` attaches the graph
store **after** `_recipe.apply_recipe` returns
(`engine.py:663` then `engine.py:665` `attach_for_recipe`). Same inversion.

**Terrarium resume — CORRECT.** `_resume_terrarium_body`:
`apply_recipe(start=False)` (`resume.py:218-220`) → per-creature
`inject_saved_state` + `attach_session_store` (`resume.py:256-264`) →
`attach_session(sid, store)` (`resume.py:272`) → `_topo_snap.replay`
(`resume.py:282`) → **then** the `creature.start()` loop (`resume.py:287-292`).
Comments at `resume.py:204-209` and `284-286` state start is deferred so startup
triggers/input see the restored conversation and graph.

**Agent resume — CORRECT.** `_resume_agent_into_engine`:
`add_creature(start=False, session=False)` (`resume.py:124`) →
`attach_session` (`resume.py:132`) → `creature.start()` (`resume.py:135`).

### How "startup trigger settled" is observable today

It is **not**. `_fire_startup_trigger()` (`core/agent_handlers.py:96`) is
`await`ed privately inside `_drive_input` (`core/agent.py:677`), which
`Creature.start` spawns as a detached background task
(`creature_host.py:121-127`). Nothing external can await its completion, and
`Creature.status` (`creature_host.py:207-238`) only exposes
`not_started/idle/busy/stopped/error` — it cannot say "startup settled".

### Recommendation

1. Add a runtime-only readiness state machine on `Creature` (design/impl-plan
   Phase E: `added → restoring → started → startup_settled → restoration_ready`)
   with an observable (an `asyncio.Event` or a settlement callback set right
   after `_fire_startup_trigger()` returns). This is the missing "startup
   settled" signal and must **not** be an Agent cognitive state.
2. **DriveManager reconciles a creature only at `restoration_ready`.** On the two
   inverted fresh paths, gate reconciliation behind `attach_for_new_creature` /
   `attach_for_recipe` completion **plus** startup-settled — do not tie it to
   `creature.start()`. (A brand-new singleton graph usually has no Drives to
   reconcile; the barrier bites when a creature joins a Drive-bearing graph or a
   graph-scoped Drive awaits an assignee.)
3. Phase F: bind the session-backed **DriveRepository at the same call site as
   `attach_session`/`attach_for_*`** (design §7.1 "before restoration
   readiness"), so repository attach and store attach are one ordering unit on
   every path. The resume paths already give the correct insertion point
   (`resume.py:132` and `resume.py:272`).

---

## Question 4 — Engine construction-path matrix (feeds Phases F/G/H)

Every site that constructs a `Terrarium` (or a factory that does) and must
forward `drive_config` / `drive_registrations` / `drive_store`:

| # | Path | file:line | Constructor shape today |
|---|---|---|---|
| 1 | Direct ctor | `terrarium/engine.py:82` | `Terrarium(*, pwd=None, session_dir=None)` — the low-level surface to extend |
| 2 | `from_recipe` | `terrarium/engine.py:114-126` | `cls(pwd=pwd)` then `apply_recipe` |
| 3 | `resume` (classmethod) | `terrarium/engine.py:129-143` | `cls(pwd=pwd)` then `_resume.resume_into_engine` |
| 4 | `with_creature` | `terrarium/engine.py:160-174` | `cls(pwd=pwd)` then `add_creature` |
| 5 | `adopt_session` (instance) | `terrarium/engine.py:145-157` | not a ctor — resumes into an existing engine; inherits its Drive config |
| 6 | CLI `kt run` | `cli/run.py:178` | `async with Terrarium(pwd=pwd) as engine:` then `apply_recipe` (`run.py:187`) |
| 7 | CLI `kt resume` | `cli/resume.py:107` | `await Terrarium.resume(store, pwd=pwd_override, llm=llm)` |
| 8 | API singleton / lazy engine | `api/deps.py:154` and `:169` | `Terrarium(session_dir=_session_dir())` |
| 9 | API lab-host coordination engine | `api/app.py:200` | `Terrarium(session_dir=_session_dir())` — **must stay Drive-disabled** (design §8.4/§8.5: host coordination engine is not a Drive runtime) |
| 10 | Per-user EnginePool | `api/auth/engine_pool.py:118` | `Terrarium(session_dir=str(session_dir))` — each user gets a *fresh immutable* resolution of shared operator policy (design §8.4 scope) |
| 11 | Studio owned engine | `studio/studio.py:117` | `engine if engine is not None else Terrarium()`; `Studio(engine=…)` must NOT overwrite explicit args (design §8.5) |
| 12 | Studio `from_recipe` / `with_creature` | `studio/studio.py:171`, `:192` | delegate to the engine factories (#2/#4) |
| 13 | Studio persistence resume | `studio/persistence/resume.py:98` | `async with Terrarium() as t:` |
| 14 | compose private engine | `compose/agent.py:205` | `engine = Terrarium()` — the "compose helper mints a private Terrarium" case (design §8.3) |
| 15 | Lab worker boot | `cli/lab_client.py:209` | `engine = Terrarium()` — worker resolves its **own** node-local Drive settings (design §8.5 Laboratory) |
| 16 | Test harness | `testing/terrarium.py:243` | `engine = Terrarium()` (`TestTerrariumBuilder.with_creature`) |

Forwarding hubs (not ctors, but where explicit args must thread through):
`engine.apply_recipe` (`engine.py:630-668`) → `_recipe.apply_recipe` +
`attach_for_*`; `_resume.resume_into_engine` (`resume.py:41`);
`studio/sessions/lifecycle.py:330` and `terrarium/resume.py:218`
(`engine.apply_recipe` on an existing engine — inherit the engine's Drive config,
add nothing from the recipe).

**Notes.** The rich CLI / Textual TUI apps (`builtins/cli_rich/*`,
`builtins/tui/*`, `terrarium/engine_cli.py`, `engine_rich_cli.py`) do **not**
construct a `Terrarium` — they receive one from `kt run` (#6), so no separate
forwarding point. Multi-node service modules (`terrarium/multi_node_*`,
`cli/service.py`) drive the **worker's** engine via #15, not a fresh ctor.
Recipes stay graph-only: none of the `apply_recipe` paths read Drive config from
the recipe (impl-plan rule 11 / §Phase F recipe guard).

---

## Question 5 — Live reconfiguration boundary (feeds Phases E/G)

### What exists

- `Agent.add_tool` (`core/agent_extensions.py:26-37`): `registry.register_tool`
  + `executor.register_tool` + `refresh_system_prompt()`. Idempotent-replace by
  `tool_name`, fully live.
- `Agent.add_plugin` (`agent_extensions.py:39-60`): async; registers + fires
  `on_load` when running. **Does NOT call `refresh_system_prompt`** — a plugin's
  `get_prompt_content` contribution is not picked up until the next refresh.
- `Agent.add_subagent` (`agent_extensions.py:62-69`): register + refresh.
- `Agent.refresh_system_prompt` (`agent_extensions.py:71-89`): re-runs
  `_build_aggregated_prompt()` (`bootstrap/agent_init.py:396-450+`) and swaps the
  live conversation's system message. `_build_aggregated_prompt` rebuilds a fresh
  `PluginContext` and re-aggregates plugin content each call, so **plugin prompt
  contributions refresh on demand and are NOT cached**
  (`aggregator.aggregate_with_plugins`, `prompt/aggregator.py:530`).

### Symmetric removal

- `Registry.unregister_tool` **exists** (`core/registry.py:39`, returns bool).
- The **executor has no unregister** — only `register_tool`
  (`core/executor.py:97`); a removed tool stays executable there.
- There is **no `Agent.remove_tool` / `remove_plugin`** anywhere in
  `agent_extensions.py`.

So symmetric tool removal does **not** exist end-to-end (registry can forget a
tool, but the executor and native tool schema/prompt cannot), exactly as design
§8.6 anticipates.

### Recommendation / conclusion

**"Enable live + prompt refresh" is achievable with current seams.** The Drive
injection path (`drive_injection.py`, Phase E) registers the generic Drive tools
via `add_tool` (which already does registry+executor+prompt) and a
`DriveRuntimePromptPlugin` via `add_plugin`, then must call
`refresh_system_prompt()` explicitly (or extend `add_plugin` to refresh) so the
plugin's bounded contribution enters the prompt — that one call is the **only**
minimal addition needed for live-enable. New creatures already aggregate the new
state at construction.

**"Disable → `restart_required`" is the correct v1 boundary.** There is no
symmetric executor unregister, no native-tool-schema removal, and no in-flight
tool fencing, so a live disable cannot cleanly retract an executable tool.
Making disable live later requires the design §8.6 addition: a real
`Agent.remove_tool()` covering **registry + executor + native tool schema +
`refresh_system_prompt` + in-flight-call behavior**. Until that lands,
`reconfigure_drives(...)` returns `restart_required` on disable (design §8.6 v1
minimum), and generic Drive tools may stay registered while any registration is
enabled because authorization/kind availability are manager-enforced.

---

## Cross-cutting notes for Phases B and E

- The Drive connection's lifecycle is **coupled to `SessionStore` close** on
  Windows (WinError 32). Whatever owns the repository must also own the close.
- Restoration-barrier work (Q3) and the ingress seam (Q2) are both **Phase E**
  and share the `Creature` readiness state; design them together.
- The two inverted fresh-construction paths (Q3) are the only ordering risk to
  existing behaviour; the resume paths already model the target ordering, so
  Phase F should make fresh-add/recipe attach the store+repo *before* starting,
  or gate Drive reconciliation strictly on the new `restoration_ready` signal
  without moving `creature.start()`.
