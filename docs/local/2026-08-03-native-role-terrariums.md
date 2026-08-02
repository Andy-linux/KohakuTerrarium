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

## Required profile slots

Configuration interpolation now accepts `${VAR:?message}`. Unlike the legacy
`${VAR}` form, an unset or empty value raises before profile fallback can occur.
The role recipes can therefore require four explicit profile selectors while
still allowing each selector to include its own model variation/reasoning level.
The interpolation and config/profile regression set passes 175 tests.

## Selective engine tools

`disable_engine_tools` now gates only Terrarium's automatic tool injection. It
does not remove an explicitly configured tool. This lets bounded specialist
roles omit `group_send` and `send_channel`, preventing manual duplicate result
delivery while General keeps the full privileged surface. Configuration,
registration and recipe regressions pass 140 tests.
