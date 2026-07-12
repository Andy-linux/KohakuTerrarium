# Confirmed findings

Locations are from the reviewed working tree. Line numbers may shift during repair; use the named symbols as the stable anchors.

---

# Critical

## R1-01 — Saved-session Drive viewer bypasses L4 user/session isolation

**Locations**

- `src/kohakuterrarium/api/routes/persistence/saved_drives.py:76-90`
- `src/kohakuterrarium/studio/persistence/store.py` (`resolve_session_path_default` path)

**Problem**

`saved_session_drives()` has no authentication/user dependency and resolves from the process-global session directory. Unlike `get_service`, it never enters the L4 per-user namespace. In required L4 mode, an anonymous request can reach the route before any per-user routing check; an authenticated user can also probe a global or another user's saved-session name.

Redacting `spec` and evidence does not fix the isolation violation: titles, ownership, status, assignment, timestamps, dependencies, and existence are still disclosed.

**Required fix**

- Enforce the same L4 authentication rule as other user-scoped persistence routes.
- Resolve the saved session inside the authenticated user's session namespace.
- Do not fall back from a user namespace to the global session directory.

**Regression tests**

1. `multi_user="required"`, anonymous request → `401`.
2. User A cannot read User B's saved sidecar → `404` or policy-appropriate denial.
3. User A can read its own saved Drive rows.
4. L4-disabled single-user mode retains current local behavior.

---

## R1-02 — Live Drive routes are not bound to their `{session_id}` graph, and child history reads bypass record ACL

**Locations**

- `src/kohakuterrarium/api/routes/sessions_v2/drives.py:163-199`
- `src/kohakuterrarium/api/routes/sessions_v2/drives.py:226-413`
- `src/kohakuterrarium/terrarium/drive/service.py` ID-addressed methods

**Problem**

Only the list/create paths use `session_id`. Detail, update, assignment, owner transfer, transition, proposal, approval, progress, delivery history, and replay route by global Drive/delivery ID and ignore the path graph. A caller can put a Drive from graph A under graph B's URL and still read or mutate it.

`list_deliveries()` and `list_progress()` additionally discard the resolved user and call service methods that take no actor/privilege at all, exposing evidence/errors/history without record-level authorization.

This is a confused-deputy defect, not a cosmetic REST issue. The URL claims a graph boundary that the service does not enforce.

**Required fix**

- Add graph-bound service operations or an explicit `assert_drive_in_graph(drive_id, graph_id)` check before every ID-addressed read/write.
- Bind proposal approval and delivery replay to the path graph by resolving their parent Drive.
- Require actor/privilege authorization before returning progress, audit, or deliveries.
- Prefer enforcing graph scope in the service layer so HTTP, Studio, and future adapters cannot omit it accidentally.

**Regression tests**

- For every ID route, create a Drive in graph A and call it through graph B; assert not-found/denial and no mutation.
- Non-owner/non-admin cannot read progress/delivery evidence.
- Authorized owner/admin can read the same resources.
- Exercise real `LocalTerrariumService`, not only a fake route service.

---

## R1-03 — Anonymous optional-L4 callers are elevated to privileged operators

**Locations**

- `src/kohakuterrarium/api/routes/sessions_v2/drives.py:32-42`
- `src/kohakuterrarium/api/deps.py:112-160`
- `src/kohakuterrarium/api/auth/dependencies.py:115-166`

**Problem**

`_actor_privilege(None)` always means local privileged/operator. But `None` has two distinct meanings:

1. L4 is disabled — trusted single-user local mode;
2. L4 is enabled in optional mode and this request is anonymous.

`get_service()` intentionally permits case 2 on the shared anonymous engine. The Drive route then grants graph-wide/operator authority to that anonymous caller.

**Required fix**

Derive authority from both authentication state and active auth configuration. Only the explicit L4-disabled local-console case may receive local operator elevation. Anonymous optional-L4 requests must be unprivileged, or Drive mutation routes must require authentication.

**Regression tests**

- L4 disabled + local request retains intended operator behavior.
- L4 optional + anonymous cannot perform operator-only create/assign/approve/admin operations.
- L4 optional + authenticated admin succeeds; normal user remains non-operator.

---

## R1-04 — Laboratory workers trust peer workers for control-plane Drive settings and forged runtime authority

**Locations**

- `src/kohakuterrarium/laboratory/adapters/studio_settings.py:80-126`
- `src/kohakuterrarium/laboratory/adapters/terrarium_runtime_drive.py:61-254`
- `src/kohakuterrarium/laboratory/_internal/host.py:696-728`

**Problem**

The host forwards APP envelopes between authenticated clients. Worker adapters do not require `msg.sender_node == "_host"`:

- a peer can send `studio.settings` `drive_save`/`drive_apply` directly to another worker;
- a peer can send `terrarium.runtime` Drive operations with forged `actor`, `is_privileged`, and eventually `operator` fields.

The shared cluster token authenticates node membership; it does not make every worker an operator over every other worker. Host API admin gating is bypassed.

**Required fix**

- Enforce `_host` origin on worker control-plane handlers, or add host-level namespace ACLs that prohibit client-to-client use for these namespaces.
- Do not trust privilege/operator booleans from peer payloads.
- If worker-to-worker data-plane Drive messages are ever needed, define a separate narrowly authorized namespace/verb set.

**Regression tests**

1. Host-originated settings/runtime request succeeds.
2. Peer worker → worker `drive_save`/`drive_apply` is rejected.
3. Peer worker cannot forge actor/privilege on Drive mutations.
4. Rejection is typed/observable and does not mutate disk/runtime.

---

# High

## R1-05 — Initial readiness semantics are internally contradictory and the runtime never consults the registration

**Locations**

- `src/kohakuterrarium/terrarium/drive/manager_readiness.py:163-186`
- `src/kohakuterrarium/terrarium/drive/manager_readiness.py:204-317`
- `src/kohakuterrarium/terrarium/drive/goal.py:215-235`

**Problem**

`_maybe_enqueue()` checks status, assignment, time/dependencies, live delivery, and backpressure, but not registration readiness. `readiness()` is called only in `_reevaluate_readiness()` after an acknowledged generation.

The resulting contract is contradictory: design §5.2 requires readiness verification before admission, and the Goal implementation returns `ready=False` for manual autonomy; however, design §11.4 also illustrates `/goal set` producing an initial delivery, while the implementation plan says manual mode requires explicit wake/input. The implementation resolves none of this deliberately—it simply ignores registration readiness for initial delivery.

This must be fixed as a contract-and-code issue before release. A registration whose readiness function unambiguously returns false cannot be delivered merely because it is active; Goal's initial-vs-continuation behavior should then be encoded explicitly rather than inferred from this omission.

**Required fix**

First lock the initial-vs-rearm contract: if Goal manual mode receives one initial event, represent that explicitly in registration/policy rather than bypassing readiness globally. Then evaluate enabled-registration readiness before every admission where the contract requires it, fail closed on required readiness errors, and preserve the separate `re_arm` continuation meaning after settlement.

**Regression tests**

- A custom registration with unambiguous `readiness=False` is not admitted on create or scan.
- Readiness true delivers once.
- Goal manual mode's initial event behavior is explicitly specified and tested separately from continuation.
- Manual wake override behavior is explicit rather than accidental.

---

## R1-06 — Assignment accepts arbitrary/mismatched creature and graph identifiers

**Locations**

- `src/kohakuterrarium/terrarium/drive/manager.py:257-299`
- `src/kohakuterrarium/terrarium/drive/repository.py:388-456`
- `src/kohakuterrarium/terrarium/drive/service.py:246-270`

**Problem**

Manager assignment forwards caller-provided `assignee_creature_id` and `assignee_graph_id`. Repository validation only ensures a creature-scoped Drive stays tied to its scope ID. It does not establish that:

- the creature exists;
- the graph exists;
- the creature belongs to that graph;
- the target graph is the Drive's canonical graph.

A privileged/operator path can therefore create cross-graph or nonexistent assignments, leading to inaccessible records, cross-graph delivery attempts, or ownership drift.

**Required fix**

Validate the assignment target against trusted Terrarium topology before commit. Keep this validation at the service/runtime boundary where topology is available, and re-check during reconciliation.

**Regression tests**

- unknown creature rejected;
- unknown graph rejected;
- creature/graph mismatch rejected;
- target in another graph rejected with typed cross-graph error;
- valid member assignment succeeds.

---

## R1-07 — `DriveRecord` is frozen only shallowly; canonical payloads can mutate outside CAS/audit

**Locations**

- `src/kohakuterrarium/terrarium/drive/models.py:167-203`
- `src/kohakuterrarium/terrarium/drive/memory.py:53-81,119-139`

**Problem**

`DriveRecord` is a frozen dataclass containing mutable dictionaries. The memory repository returns stored record objects directly. A caller can mutate `spec`, `metadata`, `presentation`, `policy_options`, or terminal evidence in place without a revision increment, authorization, audit, outbox, or repository transaction.

The SQLite backend happens to deserialize copies, so behavior differs by durability mode.

**Required fix**

Use immutable/deep-frozen canonical payloads or deep defensive copies on ingress, persistence, and reads. Ensure both repositories expose identical mutation isolation.

**Regression tests**

Fetch a record, mutate nested structures, fetch again, and assert canonical state/revision/audit are unchanged for memory and SQLite repositories.

---

## R1-08 — Pending terminal proposals are volatile and can approve a later revision

**Locations**

- `src/kohakuterrarium/terrarium/drive/manager.py` `_pending_proposals`
- `src/kohakuterrarium/terrarium/drive/manager_ops.py:193-311`

**Problem**

Actor/two-party proposals live only in an in-memory dict and disappear on restart or manager/topology replacement. `expected_revision` is optional; when omitted, `_finalize_proposal()` substitutes the Drive's current revision at approval time. A proposal made against one spec/owner/assignment can therefore finalize a later, materially changed Drive.

The design's mutation contract requires CAS on non-append-only writes. Approval is a canonical terminal write.

**Required fix**

Persist proposals transactionally, including proposed revision/epoch, proposer, evidence, verifier mode, and state. Pin the proposal to the revision at proposal creation even if the caller omits a revision. Approval must conflict if the canonical record changed incompatibly.

**Regression tests**

- proposal survives manager/process resume;
- update, owner transfer, reassignment, or epoch change before approval causes conflict;
- two-party distinct-actor rule still holds after resume;
- proposal completion/removal is atomic with terminal transition.

---

## R1-09 — Runtime payload limits are not centrally enforced

**Locations**

- `src/kohakuterrarium/terrarium/drive/config.py:100-142`
- `src/kohakuterrarium/terrarium/drive/manager.py:182-253`
- `src/kohakuterrarium/terrarium/drive/manager_readiness.py:90-108`
- `src/kohakuterrarium/terrarium/drive/requests.py:62-161`

**Problem**

`spec_max_bytes`, `presentation_max_bytes`, and `metadata_max_bytes` are configured but not centrally enforced on create/update. Generic registration has its own default spec cap, which is not wired to runtime configuration. Dict-valued payloads are also not uniformly checked for JSON safety at the manager boundary. The terminal proposal path (`manager_ops.py:193-244`) constructs evidence directly and does not call `_check_evidence_size`; only `manager.report_progress()` invokes that helper at `manager.py:513`.

This makes settings misleading and permits oversized or non-wire-safe canonical data.

**Required fix**

Add one central payload validator used by create, patch, proposal evidence, and progress evidence. Validate JSON safety and encoded byte size for each configured field. Pass the effective runtime spec cap into generic behavior or make the manager cap authoritative.

**Regression tests**

Boundary tests for every payload field at limit, limit+1, non-serializable nested values, and create/update/propose/progress paths.

---

## R1-10 — Explicit `drive_store` is consumed during a presence check and ignored by topology movement

**Locations**

- `src/kohakuterrarium/terrarium/drive/partition.py:38-59,157-180,270-280`
- `src/kohakuterrarium/terrarium/drive/topology.py:167-203,438-460`

**Problem**

For a single repository provider, `bind_store()` calls the provider merely to test presence. That first call claims the repository; `manager_for()` calls it again and receives `None`, so the session sidecar replaces the explicitly supplied store. Stateful factories can allocate/leak two repositories.

Merge and split destinations then choose session/memory repositories directly, bypassing the explicit provider entirely. Caller-selected durability/isolation is not preserved across topology changes.

**Required fix**

Resolve each graph's explicit repository exactly once and cache the result. Provide one registry destination-repository resolver used by initial bind, merge, and split. Define ownership/close rules for provider repositories.

**Regression tests**

- single repository + session attachment keeps the explicit repository;
- stateful factory is called once per graph;
- merge/split use the provider's destination repositories;
- no repository leak or double close.

---

## R1-11 — Topology movement loses idempotency history and duplicates persistent audit/progress

**Locations**

- `src/kohakuterrarium/terrarium/drive/repository_ops.py:290-373`
- `src/kohakuterrarium/terrarium/drive/topology.py:55-63,167-209,403-409`
- `src/kohakuterrarium/terrarium/drive/store.py:166-175`

**Problem**

Export/import omits `drive_idempotency`, and topology payload keys/copy logic omit it too. After merge/split, retrying a previously committed idempotent mutation can execute again.

For persistent merge, payloads include the survivor's rows and import the combined payload into the survivor's existing sidecar. Drives/assignments/deliveries/outbox are replace-like, but audit and progress use append-only inserts with no stable unique key column. Survivor history is duplicated on every merge.

**Required fix**

- Export/import/partition idempotency rows and collision-check `(actor, key)` transactionally.
- Do not re-import survivor append-only rows into the same store, or add stable unique IDs/constraints with conflict-safe inserts.
- Verify exact cardinality after repeated merges/splits.

**Regression tests**

- same idempotency key after merge/split returns original result with no second audit/outbox;
- survivor audit/progress counts remain unchanged except for legitimate topology records;
- repeated persistent merges do not multiply history.

---

## R1-12 — A cross-graph `group_wire` merge does not drain pending Drive topology work

**Locations**

- `src/kohakuterrarium/terrarium/tools_group_wire.py:67-96`
- `src/kohakuterrarium/terrarium/channels.py:465-512`
- `src/kohakuterrarium/terrarium/engine.py:580-645,971+`

**Problem**

`ensure_same_graph()` performs graph/session merge and stashes Drive topology movement, but it does not drain it. Normal `Terrarium.connect()` drains after channel connection; `group_wire` calls `ensure_same_graph()` directly and then `wire_output()`, which also does not drain.

The absorbed graph's Drive rows remain in its obsolete manager/repository and are absent from the surviving graph until some unrelated topology operation happens.

**Required fix**

Make the graph-merge primitive's async contract include Drive draining, or explicitly drain in every caller before returning success. Avoid relying on future unrelated operations.

**Regression test**

Create Drives in two disconnected graphs, add cross-graph output wiring through the privileged tool, and immediately assert the survivor lists both Drives and the dropped manager is gone.

---

## R1-13 — Session deletion leaves the `.drives` database and can resurrect stale records

**Locations**

- `src/kohakuterrarium/studio/persistence/store.py:251-306`
- `src/kohakuterrarium/terrarium/drive/store.py:405-413`

**Problem**

Session deletion removes the main `.kohakutr` and its `-wal/-shm` files, but not `<session>.kohakutr.drives`, `.drives-wal`, or `.drives-shm`. Sensitive Drive records remain on disk. Recreating a session with the same filename reopens the orphan sidecar and can surface stale commitments.

**Required fix**

Delete the full Drive sidecar family before deleting the main session file, using the same retry/Windows-handle policy. Include the sidecars in returned/deletion accounting as appropriate.

**Regression tests**

- deletion removes all five possible sidecar files;
- same-name recreation starts with zero Drives;
- partial sidecar deletion failures are logged/reported consistently.

---

## R1-14 — Existing Drive store schema version is read but never enforced

**Locations**

- `src/kohakuterrarium/terrarium/drive/store.py:360-381`
- `src/kohakuterrarium/terrarium/drive/store.py:446-485`

**Problem**

The repository reads `drive_meta.schema_version` but never parses or compares it. A valid Drive sidecar declaring a future schema is opened and mutated by v1 code.

Separately, legacy migration skips whenever a sidecar path exists. A zero-byte or interrupted destination therefore suppresses migration from intact same-file Drive rows and is only discovered later as a generic SQLite/open failure or an empty replacement store.

**Required fix**

- Validate schema version as an integer and reject unsupported future versions with a typed migration-required error before writes.
- Treat an existing migration destination as complete only after validating its schema/completion marker; quarantine or rebuild interrupted destinations rather than blindly skipping.

**Regression tests**

Future/invalid version, zero-byte or interrupted migration destination, and concurrent open/migration. Broader corruption hardening may be added, but is not required to prove this finding.

---

## R1-15 — Operator authority is dropped across MultiNode/Remote/worker Drive APIs

**Locations**

- `src/kohakuterrarium/terrarium/drive/service_protocol.py:60-92,159-166`
- `src/kohakuterrarium/terrarium/drive/multi_node_ops.py:161-230,375-399`
- `src/kohakuterrarium/terrarium/drive/remote_ops.py:129-194,334-345`
- `src/kohakuterrarium/laboratory/adapters/terrarium_runtime_drive.py:131-161,230-236`

**Problem**

The protocol/local service accept `operator` for create, assign, and proposal approval. MultiNode signatures omit it, so Studio/API calls passing `operator=` fail with `TypeError` on lab-host. Remote DTOs and worker dispatch omit it too, so local operator-grant behavior and audit cannot be reproduced remotely.

**Required fix**

Add `operator: bool = False` consistently through MultiNode, Remote, wire DTO, worker adapter, and Local service calls. This must be combined with R1-04's trusted-origin enforcement; merely serializing an operator bit from arbitrary peers would worsen the security issue.

**Regression tests**

Remote create/assign/approve using operator-only authority succeeds via host and emits the same `operator_grant` audit semantics as local. Untrusted peers cannot set it.

---

## R1-16 — Multi-node fencing is implemented only as an unused helper

**Locations**

- `src/kohakuterrarium/terrarium/drive/multi_node.py:134-178`
- no production integration references to `FencingRegistry`

**Problem**

The design and implementation notes claim stale-home fencing, but production routing/dispatch does not issue, persist, transmit, or validate the fencing tokens. After graph/repository home movement, an old worker is not mechanically prevented from dispatching late work.

**Required fix**

Either:

1. integrate persistent monotonic graph-home epochs/tokens into home acquisition, delivery claim/admission, and worker requests; or
2. explicitly disallow every home-movement path until fencing exists and correct the release claims/docs.

**Regression test**

Move a graph/home, attempt a delayed old-home delivery with the stale token, assert rejection; current home token succeeds.

---

## R1-17 — Registration settings options are stored and rendered but ignored at runtime

**Locations**

- `src/kohakuterrarium/studio/identity/drive_settings.py:85-109,324-352`
- `src/kohakuterrarium/studio/catalog/drive_registrations.py:156-173`
- `plans/goal/implementation-notes.md:311-312`

**Problem**

Settings serialize per-registration `options`, and descriptor/UI support exists, but `resolve_runtime()` instantiates registrations by name only. Options are neither validated against schema/defaults nor injected. Operators can save settings that appear accepted but have no runtime effect.

This is acknowledged as deferred in implementation notes, but it is part of the finalized product/settings contract and cannot ship as silent no-op behavior.

**Required fix**

Define the constructor/configuration contract, validate effective options against descriptor schema/defaults, instantiate/configure with them, and include effective options in runtime status/revision. If v1 intentionally does not support options, reject non-empty options and remove/disable the misleading editor until support lands.

**Regression tests**

Non-default option changes registration behavior; invalid/unknown option is rejected; disabled registrations remain unimported.

---

## R1-18 — Manifest registration metadata and implementation compatibility are not preserved/enforced

**Locations**

- `src/kohakuterrarium/terrarium/drive/registration.py:126-234,237-270,347-386`

**Problem**

`DriveRegistrationDescriptor` supports compatibility, min schema, roles, prompt metadata, option defaults/schema, and verifier mode. `from_manifest()` retains only identity/import fields and description. `resolve_registration()` compares only name/kind, not schema compatibility.

A catalog entry can therefore advertise incomplete metadata and an implementation with incompatible schema can be accepted.

**Required fix**

Parse and validate every supported manifest descriptor field. On resolution, compare implementation descriptor identity/schema/compatibility to the manifest contract and fail closed on mismatch.

**Regression tests**

Min/current schema mismatch, required role mismatch, verifier-mode mismatch, option metadata round-trip, and compatible range success.

---

## R1-19 — Installed package registrations may be discoverable but not importable when enabled

**Locations**

- `src/kohakuterrarium/studio/catalog/drive_registrations.py:143-170`
- `src/kohakuterrarium/terrarium/drive/registration.py:347-386`
- `src/kohakuterrarium/packages/resolve.py:99+`
- `src/kohakuterrarium/bootstrap/agent_init.py:735` as the existing package-command precedent

**Problem**

Registration resolution directly imports the manifest module but never calls `ensure_package_importable(source_package)`. Installed package roots outside current `sys.path` can be scanned successfully and then fail only when enabled.

**Required fix**

At the Studio/package resolution boundary, prepare the package import path before importing the enabled implementation. Keep disabled catalog scans import-free.

**Regression test**

Install/build a test package under `config_dir()/packages`, keep it off `sys.path`, verify catalog discovery does not import it, then enable/validate successfully through the supported resolver.

---

## R1-20 — Web/Lab service command path bypasses the live plugin command registry and trusted Drive context

**Locations**

- `src/kohakuterrarium/api/routes/sessions_v2/creatures_command.py:13-24`
- `src/kohakuterrarium/terrarium/creature_ops.py:510-534`
- `src/kohakuterrarium/studio/sessions/creature_command.py:15-62`

**Problem**

The API calls `TerrariumService.execute_command()`, whose helper resolves built-ins only and builds `UserCommandContext` without service, focused creature, principal, or operator authority. The newer Studio helper correctly resolves the agent's live registry and supplies context, but is not on this path.

Consequences:

- plugin-contributed `/goal` is unknown over web/Lab;
- built-in `/drives` resolves but reports unavailable because it lacks service/creature context;
- authenticated identity and operator policy cannot be propagated consistently.

**Required fix**

Make service-level command execution use the target agent's live aggregated registry and a trusted context DTO that works locally and remotely. The HTTP adapter must derive principal/operator from auth; the wire must preserve only host-authorized context.

**Regression tests**

API and real multinode tests for `/goal`, `/drives list`, authenticated principal, plugin enable visibility, plugin disable removal, and unprivileged denial.

---

## R1-21 — Command adapters default missing operator context to `True`

**Locations**

- `src/kohakuterrarium/builtins/plugins/goal/plugin.py:319-333`
- `src/kohakuterrarium/builtins/user_commands/drives.py:228-246`

**Problem**

Both commands use `extra.get("is_operator", True)`. Any adapter that supplies service/creature but forgets the authorization bit silently grants operator elevation. The current Studio command context supplies no `is_operator`, so fixing R1-20 without fixing this would create a privilege escalation.

**Required fix**

Default to false. Only explicit trusted local-console and authenticated-admin adapters set true. Treat missing authority context as unprivileged.

**Regression tests**

Omitted/false operator denies graph-authority verbs; explicit trusted true succeeds and is audited.

---

## R1-43 — Cold resume remints creature IDs, so persisted assignments do not resume pursuit

**Locations**

- `src/kohakuterrarium/terrarium/resume.py:121-150`
- `src/kohakuterrarium/terrarium/creature_host.py:722-731`
- `plans/goal/implementation-notes.md:305-308`

**Problem**

A resumed creature is assigned `_safe_creature_id(agent.config.name)`, which appends a fresh random suffix. Persisted `DriveAssignment.assignee_creature_id` and creature-scoped `scope_id` retain the old runtime ID. Reconciliation runs for the newly minted ID and therefore cannot match/redeliver the saved assignment.

The implementation notes defer this as a cross-cutting identity issue, but durable resume of assigned Drives is a core Drive release requirement, not optional polish. The record surviving while pursuit never resumes is a silent behavioral failure.

**Required fix**

Persist and restore stable creature identity for session resume, or add an explicit, deterministic, audited assignment remapping step based on persisted topology identity. Name-only best-effort remapping must reject ambiguity rather than silently choosing.

**Regression tests**

- create assigned active Drive, persist, cold-resume, and observe recovery delivery to the same logical creature;
- creature-scoped Drive remains bound correctly;
- ambiguous/missing mapping produces explicit orphaned/blocked state, not silent non-delivery.

---

# Medium

## R1-22 — `/goal <verb> <id>` can mutate a non-Goal Drive

**Locations**

- `src/kohakuterrarium/builtins/plugins/goal/plugin.py:269-290,370-380`

**Problem**

Explicit ID selection returns any authorized Drive without checking `record.kind`. Pause/resume/complete and assignment paths can target generic or package kinds through `/goal`.

**Required fix/test**

Require `kind == "goal"` for every explicit-ID action. Add negative tests for each mutating verb against a generic Drive.

---

## R1-23 — Plugin toggle refreshes commands but not prompt, and collision failure is swallowed after state mutation

**Locations**

- `src/kohakuterrarium/modules/plugin/manager.py:110-127`
- `src/kohakuterrarium/modules/plugin/manager_commands.py:82-102`
- `src/kohakuterrarium/core/agent_extensions.py` runtime add path

**Problem**

Enable/disable notifies only `refresh_user_commands()`. GoalPlugin prompt prose can remain after disable or remain absent after enable. Command aggregation failures are caught/logged after plugin state changes, leaving plugin enabled/disabled while command inventory did not update. Runtime add can similarly partially install before a collision is known.

**Required fix**

Preflight contributions, then atomically change plugin state and refresh both prompt and user commands. On collision/refresh failure, rollback and propagate a typed/configuration error.

**Regression tests**

- GoalPlugin toggle updates `/goal` and prompt together.
- Collision on enable/add leaves plugin state, prompt, and registry unchanged.

---

## R1-24 — Command aliases bypass collision validation

**Locations**

- `src/kohakuterrarium/modules/user_command/aggregate.py:52-90`
- `src/kohakuterrarium/modules/input/base.py` alias map construction

**Problem**

Aggregation validates canonical contribution names only. Alias maps are assembled later and overwrite silently. A plugin/package alias can hijack a built-in canonical command or another alias.

**Required fix/test**

Validate canonical names and aliases in one namespace with provenance/override rules. Test canonical-vs-alias and alias-vs-alias collisions.

---

## R1-25 — Registration-defined extra lifecycle transitions cannot be committed

**Locations**

- `src/kohakuterrarium/terrarium/drive/manager.py:356-402`
- `src/kohakuterrarium/terrarium/drive/repository_base.py:277-313`
- `src/kohakuterrarium/terrarium/drive/policy.py:92+`

**Problem**

The manager calls the registration validator but never passes an approved extra edge to repository `transition_drive()`. Repository support exists through `extra_transitions`, but every manager transition uses its empty default. The design explicitly allows registration-approved additional transitions, including controlled terminal reopen.

**Required fix/test**

Define how the registration returns/declares approved edges and pass that explicit decision into the repository. Test a custom reopen, lifecycle-epoch fencing, and generic rejection.

---

## R1-27 — Required prompt can be silently omitted by aggregate budget

**Locations**

- `src/kohakuterrarium/terrarium/drive/snapshot.py:247-281`

**Problem**

A required prompt over the per-registration cap marks the registration unavailable. The same required prompt over the aggregate cap is merely omitted while the registration remains available.

**Required fix/test**

Apply the same fail-closed availability rule for required prompts at aggregate overflow. Test ordering and aggregate overflow with multiple registrations.

---

## R1-28 — Settings save uses a fixed temporary path and non-atomic compare/write across writers

**Locations**

- `src/kohakuterrarium/studio/identity/drive_settings.py:287-316`

**Problem**

Two writers can both pass `current_revision()`, race on the shared `.kt-tmp` file, and replace each other's update. The optimistic check and replace are not protected by a lock, and the temporary filename is not unique.

**Required fix/test**

Lock the read-compare-write operation, use a unique same-directory temp file, flush/fsync as appropriate, replace atomically, and clean up on failure. Add a concurrent-writer test proving exactly one stale writer conflicts.

---

## R1-29 — Running runtime revision omits effective implementation identity/options

**Locations**

- `src/kohakuterrarium/studio/identity/drive_settings.py:392-401`

**Problem**

The running revision hashes registration names plus runtime tuning only. A same-name implementation/schema/package/options change can alter runtime semantics without changing the reported revision.

**Required fix/test**

Hash kind, schema/min schema, source/provenance/version if available, compatibility identity, and normalized effective options. Test same-name upgrade/option changes.

---

## R1-30 — L4 settings apply reports only one request engine as live-applied

**Locations**

- `src/kohakuterrarium/api/routes/identity/settings.py:91-113`
- `src/kohakuterrarium/api/deps.py:112-160`
- `src/kohakuterrarium/api/auth/engine_pool.py:90-160`

**Problem**

Drive settings are shared per config home, but under L4 each user has a separate active engine. The request-scoped service applies only to the requesting user's engine, while the response can say `applied_live`. Other active engines remain on stale policy.

**Required fix/test**

Either declare/apply scope as one engine/user honestly, or have the management layer atomically reconfigure/evict all pooled engines and report per-engine results. Test two active users before/after one settings apply.

---

## R1-31 — Rich CLI Drive service is not wired in normal single-creature mode

**Locations**

- `src/kohakuterrarium/builtins/cli_rich/app.py:159-163`
- `src/kohakuterrarium/terrarium/engine_rich_cli.py:125-139`

**Problem**

`RichCLIApp.engine` starts as `None` and is populated only by multi-creature setup. Single-creature runs mount output but do not inject engine/service/focus context. `/drives` and live settings application cannot resolve the runtime in the most common mode.

**Required fix/test**

Initialize engine/service/focus for every engine-backed Rich CLI run; multi-creature setup should add roster behavior, not be the only dependency injection path. Test bare `/drives` and settings apply in a single-creature session.

---

## R1-32 — Textual intercepts all `/drives` invocations, swallowing subcommands

**Locations**

- `src/kohakuterrarium/terrarium/engine_cli.py:68-80`

**Problem**

`/drives list`, `/drives show`, and mutations open the panel instead of reaching the command registry. Rich CLI intercepts only the bare modal command; TUI lacks plain-command parity.

**Required fix/test**

Intercept only when arguments are empty. Bare `/drives` opens the panel; subcommands execute through the registry.

---

## R1-33 — Plain `kt drive` mis-scopes creature creation and chooses an arbitrary graph

**Locations**

- `src/kohakuterrarium/cli/drive.py:42-85,100-135,181-201`
- `src/kohakuterrarium/studio/sessions/drives.py:181-220`

**Problem**

`--scope creature` supplies no creature scope ID, so `build_create_request()` defaults `scope_id` to the graph. The CLI also takes `creatures[0].graph_id` for every operation. Multi-graph sessions target arbitrary insertion order, and sessions with no current creatures cannot perform graph-independent reads such as show/deliveries.

**Required fix/test**

Require/pass an explicit creature for creature scope; add explicit graph selection for graph-scoped operations; do not require graph resolution for globally ID-addressed read operations unless service scoping is intentionally changed under R1-02. Test multi-graph and no-creature saved/resumed cases.

---

## R1-35 — Frontend stale editor can overwrite a newer revision

**Locations**

- `src/kohakuterrarium-frontend/src/components/drives/DriveEditor.vue:139-158`
- `src/kohakuterrarium-frontend/src/components/panels/DrivesPanel.vue:185-199`
- `src/kohakuterrarium-frontend/src/stores/drives.js:326-329`

**Problem**

The editor emits its captured base revision, but the panel discards it. The store reads the latest polled record revision when saving. If the editor opened at revision 4 and reconciliation advanced the store to 5, stale form data is submitted with revision 5 and passes CAS.

**Required fix/test**

Pass the editor's `expectedRevision` through to the API unchanged. Test open at rev 4 → reconcile rev 5 → save stale draft must conflict.

---

## R1-36 — Frontend settings conflict flow permits stale overwrite after dismiss

**Locations**

- `src/kohakuterrarium-frontend/src/stores/driveSettings.js:239-305`
- `src/kohakuterrarium-frontend/src/components/settings/DriveSettingsPanel.vue` conflict dismissal

**Problem**

After 409, `loadConflict()` updates `savedRevision` to the server revision while preserving the stale draft. If the operator dismisses rather than adopts/merges, the next save uses the new revision and overwrites the concurrent edit.

**Required fix/test**

Keep the original expected revision while a stale draft exists. Disable save until explicit reload/adopt/merge, or retain a conflict token that cannot be dismissed into a saveable state. Test conflict → dismiss → resave cannot overwrite.

---

## R1-37 — Transient config-read failure produces saveable defaults

**Locations**

- `src/kohakuterrarium-frontend/src/stores/driveSettings.js:145-184`

**Problem**

Any rejected `getConfig()` request takes the malformed-file repair branch and creates defaults, including network errors/timeouts/500s. An operator may then overwrite a valid remote config with defaults.

**Required fix/test**

Only expose repair defaults for the explicit malformed-file response. Other failures must leave the draft unavailable and show retryable load failure. Test status success plus config 500/timeout.

---

## R1-38 — Frontend creature scope, node lookup, wake action, and detail timeline are wired incorrectly

**Locations**

- `src/kohakuterrarium-frontend/src/components/panels/DrivesPanel.vue:151-188`
- `src/kohakuterrarium-frontend/src/components/drives/DriveDetail.vue:149-152,203-207`
- `src/kohakuterrarium-frontend/src/stores/drives.js:262-297,421-427`

**Problem**

Several related product-surface bugs remain:

- creature-scoped create always sends the session/graph ID; no creature picker exists;
- registration lookup uses `instance.homeNode`, but instance DTOs use `home_node`, so worker sessions query `_host`;
- registration lookup failure falls back to `generic`, allowing invalid create attempts instead of surfacing unavailable kinds;
- the “Wake” button emits transition to `waiting` instead of calling the dedicated wake operation;
- detail loads record + deliveries only, while UI expects `detail.progress` and `detail.audit`, so timeline sections stay empty.

**Required fix/test**

Correct each API binding and add mounted interaction tests for DriveEditor, DriveDetail, DrivesPanel, and real response schemas.

---

## R1-39 — Frontend request/reconnect races can expose stale session/node state

**Locations**

- `src/kohakuterrarium-frontend/src/stores/drives.js:130-199,255-297`
- `src/kohakuterrarium-frontend/src/stores/driveSettings.js:145-190`
- `src/kohakuterrarium-frontend/src/components/panels/DrivesPanel.vue:131-149`

**Problem**

Loads lack generation/abort guards. Rapid session/node changes allow an older response to overwrite the current view, and failures may leave prior records/detail visible. WebSocket reconnect uses an untracked timeout whose callback can reopen after unmount.

**Required fix/test**

Guard commits by request identity/generation, clear session-owned state before load, track/cancel reconnect timers, and recheck shutdown state. Use deferred promises/fake timers in tests.

---

## R1-40 — Operator-grant audit is committed after the elevated mutation

**Locations**

- `src/kohakuterrarium/terrarium/drive/manager.py:204-209,280-288`
- `src/kohakuterrarium/terrarium/drive/manager_ops.py:103-125`

**Problem**

Create/assign commit first; `operator_grant` audit is a separate transaction. A crash or repository failure can leave an operator-elevated mutation without its required audit proof. Proposal approval writes the audit before finalization, creating the opposite mismatch if finalization fails.

**Required fix/test**

Include operator-grant evidence in the same canonical mutation transaction as the elevated operation. Add fault injection around commit boundaries.

---

## R1-41 — Per-graph durability is reported from whichever repository was inserted first

**Locations**

- `src/kohakuterrarium/terrarium/drive/partition.py:118-126`
- `src/kohakuterrarium/terrarium/drive/service.py:181-194`
- Drive tool/status projections using runtime durability

**Problem**

A mixed engine can contain persistent and ephemeral graph repositories, but runtime `durability` returns the first repository's mode. Records/status for another graph can be mislabeled.

**Required fix/test**

Report durability per manager/graph/record, or return an explicit `mixed` aggregate. Test one persistent and one ephemeral graph in both insertion orders.

---

## R1-42 — Multi-node graph home resolution silently accepts duplicate homes

**Locations**

- `src/kohakuterrarium/terrarium/multi_node_routing.py:138-145`
- `src/kohakuterrarium/terrarium/drive/multi_node_ops.py:161-172`

**Problem**

Graph home resolution returns the first worker reporting the graph ID. If two workers report the same graph, create can choose an arbitrary writer before Drive-ID duplicate detection applies.

**Required fix/test**

Probe all workers and raise a typed integrity error for multiple graph homes. Test duplicate graph reporting fails closed.
