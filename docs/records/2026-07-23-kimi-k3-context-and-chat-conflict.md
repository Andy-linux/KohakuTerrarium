# Kimi K3 context policy and chat conflict recovery

## Plan record

- Add the official Moonshot Kimi K3 OpenAI-compatible backend and `kimi-k3`
  preset from the current Kimi platform documentation.
- Give Kimi K3 and GPT-5.6 a 272K compact trigger and 372K hard stale-tool
  elision boundary. Keep GPT-5.5 and other GPT models on the legacy 258K × 80%
  policy. Explicit creature settings remain authoritative.
- Resync canonical history after an edit-and-rerun HTTP 409 while preserving the
  backend conflict detail for the editor.
- Keep all work on the personal fork; do not include the separate audio
  transcription preset repository.

## Milestone record

- Added `kimi` / `MOONSHOT_API_KEY`, official `kimi-k3` model routing,
  reasoning-effort variations, `max_completion_tokens`, and provider docs.
- Centralized inherited compact defaults so main agents, sub-agents, and model
  switches resolve the same model-aware boundaries.
- Added edit-conflict rollback + canonical resync and focused tests.
- Existing committed Kohaku changes were backed up to the personal fork branch
  `codex/windows-native-local-deploy`; audio transcription changes remain in the
  separate `kt-biome` repository and were not pushed here.

## Official references

- https://platform.kimi.ai/docs/guide/kimi-k3-quickstart
- https://platform.kimi.ai/docs/api/overview
- https://platform.kimi.ai/docs/api/chat
