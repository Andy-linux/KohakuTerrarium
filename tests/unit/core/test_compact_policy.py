from types import SimpleNamespace

from kohakuterrarium.core.compact_policy import (
    build_compact_config,
    compact_defaults_for_llm,
)


def _llm(model: str, max_context: int = 1_000_000):
    return SimpleNamespace(model=model, _profile_max_context=max_context)


def test_gpt56_and_kimi_k3_share_long_context_operating_boundaries():
    for model in ("gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna", "kimi-k3"):
        defaults = compact_defaults_for_llm(_llm(model))
        assert defaults.max_tokens == 372_000
        assert defaults.trigger_tokens == 272_000
        assert defaults.tool_elision_tokens == 372_000


def test_legacy_gpt_models_keep_258k_eighty_percent_policy():
    for model in ("gpt-5.5", "gpt-5.4", "gpt-4.1"):
        config = build_compact_config({}, _llm(model, 400_000))
        assert config.max_tokens == 258_000
        assert config.threshold == 0.8
        assert config.trigger_tokens is None
        assert config.tool_elision_tokens is None
        assert config.effective_trigger_tokens() == 206_400


def test_non_gpt_model_uses_profile_context_with_legacy_threshold():
    config = build_compact_config({}, _llm("claude-sonnet-5", 333_000))
    assert config.max_tokens == 333_000
    assert config.effective_trigger_tokens() == 266_400
    assert config.keep_recent_turns == 8
    assert config.cooldown_seconds == 30.0


def test_explicit_compact_fields_override_model_defaults():
    config = build_compact_config(
        {
            "max_tokens": 500_000,
            "threshold": 0.5,
            "trigger_tokens": 123_000,
            "tool_elision_tokens": 456_000,
            "compact_model": "openai/gpt-5.4-mini",
        },
        _llm("kimi-k3"),
    )
    assert config.max_tokens == 500_000
    assert config.threshold == 0.5
    assert config.trigger_tokens == 123_000
    assert config.tool_elision_tokens == 456_000
    assert config.compact_model == "openai/gpt-5.4-mini"
