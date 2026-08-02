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

## Specialist runtime isolation

The same engine opt-out now covers procedural-skill discovery and Drive tool
and prompt injection. `disable_engine_plugins` also lets a recipe reject a
host-default plugin such as Terrarium's `goal` without disabling the plugin
system globally. Ninety-nine focused bootstrap, config, Drive and creature-host
tests pass.

A real-profile build of the four-role research recipe produced the intended
boundary: Reviewer, Mentor and Researcher have only their declared tools, zero
skills and zero enabled plugins; General retains the official full tool, skill
and plugin surfaces. No model request was made during this build preflight.

## Final regression before deployment

The feature branch passes 13,752 backend tests with 14 skips: 13,504 unit,
169 integration and 79 effective end-to-end tests. The official baseline's
known `tests/e2e/test_multinode_journey.py` environment failures remain
explicitly excluded. The focused feature set separately passes 783 tests, and
the local recipe package passes all 12 contract/runtime tests.

The frontend passes 951 tests across 94 files, ESLint exits successfully and
the production build completes. Existing CRLF/prettier and Vite chunk warnings
remain non-fatal. Repository-wide Ruff checks and Black checks for all changed
Python files pass.

## Native deployment acceptance

The editable core install points at commit `be60913c`; `lin-terrariums` remains
an editable local package. The Windows daemon runs natively at
`127.0.0.1:8001` with `KT_CONFIG_DIR=G:\KohakuTerrarium\config`, reports the
same commit in `config/run/web.json`, and passes `/healthz` and `/readyz` in
standalone mode. The `--lab-bind 127.0.0.1:8100` option is retained in the
launch command; the current official server only opens that transport in
authenticated `lab-host` mode, so a local standalone deployment does not expose
port 8100.

The official Studio API created validation graph `graph_6d5022079150` with all
four real profile bindings. Two same-role General calls went from a cold cache
to 4,608 cached tokens out of 5,716 prompt tokens (about 80.6%). The emitted
`cache_stats` event contains `role=root`, the canonical LLM selector and only a
12-character redacted cache scope.

Observed runtime delivery counts match the recipes: each General completion
produced one Mentor turn; one direct Researcher completion produced exactly one
General input and then one Mentor turn; direct Mentor observation did not alter
General; direct Reviewer chat did not feed General. Reviewer was otherwise idle
until explicitly contacted. The graph's session and Drive files are stored
under `G:\KohakuTerrarium\config\sessions`.
