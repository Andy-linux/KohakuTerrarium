# Accepted deviations and rejected candidate findings

This review does not require literal plan conformance when the implementation preserves the underlying invariant. The following items were explicitly reviewed and are **not** defects by themselves.

## Sidecar Drive database instead of same-file Drive tables

Accepted. The implementation notes document a measured single-WAL-writer livelock and a one-way migration to `<session>.kohakutr.drives`. This is a reasonable architectural correction. Findings R1-13 and R1-14 concern lifecycle/schema integration of the sidecar, not the choice to use one.

## Additional generic lifecycle edges

Accepted. Administrative pause/block/cancel edges for unavailable registrations are consistent with preserving records while failing semantic operations closed. Terminal reopen remains registration-controlled.

## Additional module splits

Accepted. Splitting requests, snapshots, ACL, repository, manager, service, topology, and multi-node helpers is appropriate under the repository's 600-line guideline. The Drive package's largest inspected files remain below 600 lines.

## Goal registration and GoalPlugin shipped in-tree

Accepted as a user-directed product decision. The important invariant remains: Goal semantics are a registration, `/goal` is contributed by an optional plugin, and the two toggles are independent.

## Cross-node assignment and `fork_drives=True` remain typed unsupported in v1

Accepted because the design explicitly permitted limited v1 behavior when unsupported cases fail loudly and safely. The review does require the supported same-node/operator routes to work and the documentation/status to be honest.

## Conservative live reconfiguration

Accepted. Returning `restart_required` for runtime enable/disable, tuning changes, or unsafe removal is preferable to partial hot mutation.

## Local terminal UI acting as an operator

Accepted when the adapter is explicitly the trusted local operator console. The defect is not that local Rich/TUI/CLI can be operator; it is defaulting missing context to operator and confusing anonymous optional-L4 callers with local single-user mode.

## Frontend filtering performed client-side

Accepted. Fetching a complete authoritative list and filtering client-side avoids corrupt overview counts. This audit does not require server-side filtering.

## No dedicated reject-proposal endpoint in v1

Accepted as a deferred product feature. The current UI's mapping must still be accurately labeled and authorized, but absence of a dedicated reject route is not a release blocker by itself.

## Reduced `kt drive` verb set

Accepted. Not every advanced operation must exist in the plain CLI if HTTP and interactive surfaces expose them and documentation accurately describes the subset.

## Suggestions not retained as standalone findings

The following focused-audit suggestions were either duplicates of stronger findings, insufficiently established as defects, or minor documentation polish:

- stale “Phase H” wording in one exception message;
- HTTP documentation saying every mutation needs a revision (covered during documentation correction, not a standalone architectural defect);
- unread/error badge while panels are closed;
- Rich overlay event-dirty/conflict-message polish;
- Textual markup escaping and broad transport exception handling;
- saved-session tab empty/error presentation;
- dead-letter aggregate badge cold-load accuracy;
- `_host` settings/runtime-status mixed view (should be revisited while fixing node semantics, but no separate blocker was retained);
- plain `kt config drive --node` support: managed Studio/Laboratory node targeting is required, but the finalized documents do not unambiguously require this exact plain-CLI flag;
- event projector retry/dead-letter behavior: design §8.8 explicitly requires retry then block, so it is not an optional-decorator fail-open case;
- whether a required prompt must make a registration unavailable on aggregate overflow was retained as R1-27 because required-role semantics are explicit; ordinary optional prompt omission remains accepted.

## One implementation-notes deferral explicitly rejected

“Stable creature identity across resume” cannot remain deferred for this release. Durable assigned-Drive recovery is a core capability, so it is promoted to R1-43.
