# Native role Terrariums — local implementation record

Branch: `feat/native-role-terrariums` (local only; no remote push).

Completed milestones:

- Official `main` baseline recorded at `5fc84629`; prior local `main` retained as
  `backup/main-pre-upstream-20260802`.
- Windows-native daemon state follows `KT_CONFIG_DIR`.
- `group_observe` exposes only bounded, same-graph, redacted activity metadata.
- Prompt-cache scopes are isolated by session, creature, canonical model and
  effective reasoning effort.
- Output wires now support deterministic `max_content_chars` projection and
  `stackable: false`. The latter remains an independent turn in initial inbox
  batching, interrupted handoff and mid-turn injection. Existing awaited-input
  folding remains unchanged.

Output-wiring verification: 458 focused core, Terrarium, Laboratory and API
tests passed; Ruff and Black checks passed. Default entries remain unlimited and
stackable for backward compatibility.

Next milestones: create and test the local `lin-terrariums` package, install it
editable, then rebuild and verify the native daemon.
