"""Stable prompt-cache isolation across role, model and effort scopes."""

from kohakuterrarium.core.agent_model import build_prompt_cache_scope


def test_scope_is_stable_for_identical_effective_identity():
    first = build_prompt_cache_scope("session", "mentor", "openai/gpt", "low")
    second = build_prompt_cache_scope("session", "mentor", "openai/gpt", "low")

    assert first == second
    assert first[0].startswith("kt:v2:")
    assert "session" not in first[0]
    assert "mentor" not in first[0]


def test_each_identity_dimension_rotates_the_scope():
    base = build_prompt_cache_scope("session", "mentor", "openai/gpt", "low")
    variants = {
        build_prompt_cache_scope("other", "mentor", "openai/gpt", "low"),
        build_prompt_cache_scope("session", "reviewer", "openai/gpt", "low"),
        build_prompt_cache_scope("session", "mentor", "openai/gpt-2", "low"),
        build_prompt_cache_scope("session", "mentor", "openai/gpt", "high"),
    }

    assert base not in variants
    assert len(variants) == 4
