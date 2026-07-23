"""Resolve model-aware default compaction boundaries.

Explicit creature ``compact`` settings always win. These defaults only fill
fields the user did not provide, so model switches can update inherited limits
without overwriting deliberate local tuning.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.compact import DEFAULT_THRESHOLD, CompactConfig

_GPT_56_PREFIX = "gpt-5.6"
_KIMI_K3_MODEL = "kimi-k3"
_LONG_CONTEXT_TRIGGER = 272_000
_LONG_CONTEXT_HARD_LIMIT = 372_000
_LEGACY_GPT_CONTEXT = 258_000


@dataclass(frozen=True)
class CompactDefaults:
    """Inherited compaction defaults for one resolved controller model."""

    max_tokens: int
    threshold: float = DEFAULT_THRESHOLD
    trigger_tokens: int | None = None
    tool_elision_tokens: int | None = None


def _model_name(llm: Any) -> str:
    raw = getattr(llm, "model", None)
    if not raw:
        raw = getattr(getattr(llm, "config", None), "model", "")
    return str(raw or "").rsplit("/", 1)[-1].strip().lower()


def compact_defaults_for_llm(llm: Any) -> CompactDefaults:
    """Return model-family defaults while preserving unknown model windows."""

    model = _model_name(llm)
    profile_max = int(
        getattr(llm, "_profile_max_context", CompactConfig.max_tokens)
        or CompactConfig.max_tokens
    )

    if (
        model == _KIMI_K3_MODEL
        or model == _GPT_56_PREFIX
        or model.startswith(f"{_GPT_56_PREFIX}-")
    ):
        return CompactDefaults(
            max_tokens=_LONG_CONTEXT_HARD_LIMIT,
            trigger_tokens=_LONG_CONTEXT_TRIGGER,
            tool_elision_tokens=_LONG_CONTEXT_HARD_LIMIT,
        )

    if model.startswith("gpt-"):
        return CompactDefaults(max_tokens=_LEGACY_GPT_CONTEXT)

    return CompactDefaults(max_tokens=profile_max)


def build_compact_config(data: dict[str, Any], llm: Any) -> CompactConfig:
    """Merge explicit compact settings over model-aware inherited defaults."""

    defaults = compact_defaults_for_llm(llm)
    return CompactConfig(
        enabled=bool(data.get("enabled", True)),
        max_tokens=int(data.get("max_tokens") or defaults.max_tokens),
        threshold=float(data.get("threshold", defaults.threshold)),
        trigger_tokens=(
            int(data["trigger_tokens"])
            if data.get("trigger_tokens") is not None
            else defaults.trigger_tokens
        ),
        tool_elision_tokens=(
            int(data["tool_elision_tokens"])
            if data.get("tool_elision_tokens") is not None
            else defaults.tool_elision_tokens
        ),
        keep_recent_turns=int(
            data.get("keep_recent_turns", CompactConfig.keep_recent_turns)
        ),
        cooldown_seconds=float(
            data.get(
                "cooldown",
                data.get("cooldown_seconds", CompactConfig.cooldown_seconds),
            )
        ),
        compact_model=data.get("compact_model"),
    )
