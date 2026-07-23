# Cache-stable tool-result elision

## Outcome

Ordinary user turns, unedited reruns, and tool-only continuations now preserve
previously sent conversation bytes. Old tool results are elided only as a
one-shot fallback after an over-threshold compaction attempt fails or is
skipped.

The installed `kt-biome/general` preset uses a 400,000-token context budget and
starts normal compaction at 272,000 prompt tokens (`threshold: 0.68`).

## Root cause

The upstream controller called `elide_stale_tool_results()` before every LLM
request. Replacing an old tool result with a marker changed the prompt in the
middle of its prior cached prefix. Prompt caching matches the longest unchanged
prefix, so tokens after the first replacement became uncached even when their
content was otherwise unchanged.

The affected observed turn sent 913,043 input tokens, of which 464,384 were
cached (50.86%). Comparable stable-prefix turns reached roughly 94.12%. At the
current 10:1 ordinary-to-cached input rate, the same-token-volume comparison is
495,097 versus 139,652 uncached-equivalent input tokens. This comparison is not
an exact no-elision counterfactual because preserving full tool output makes the
prompt somewhat longer, but it confirms that cache invalidation was a material
quota cost rather than only a display metric.

## Implementation

- `Controller` owns a pending one-shot fallback flag.
- Normal request construction does not elide previously sent tool feedback.
- `CompactManager` arms the fallback only when a failed/skipped compact still
  has `prompt_tokens >= max_tokens * threshold`.
- Starting or completing a compact clears stale fallback state.
- Applying an actual elision clears the one-shot flag; if no eligible result
  exists, it remains armed for a later turn.
- Successful compaction remains the primary reclamation path and preserves the
  recent live zone.

## TDD and verification

Red tests first reproduced unconditional elision during a tool continuation and
showed that merely crossing the threshold was too early. The revised tests then
required a compact failure before fallback cleanup.

Final checks:

- Focused fallback regressions: 7 passed.
- Controller, compact, agent-model, and agent-real suites: 390 passed.
- Codex provider suite: 8 passed.
- Ruff on all changed Python and test files: passed.
- `git diff --check` in the source and installed preset repositories: passed
  (line-ending conversion warnings only).

No commit, push, or pull request was created. The changes remain local-only.
