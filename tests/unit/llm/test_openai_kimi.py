from types import SimpleNamespace

import pytest

from kohakuterrarium.llm.openai import OpenAIProvider


class _FakeCompletions:
    def __init__(self):
        self.kwargs = None

    async def create(self, **kwargs):
        self.kwargs = kwargs

        async def _stream():
            yield SimpleNamespace(choices=[], usage=None)

        return _stream()


@pytest.mark.asyncio
async def test_kimi_k3_uses_top_level_reasoning_and_completion_token_field():
    provider = OpenAIProvider(
        api_key="test",
        base_url="https://api.moonshot.ai/v1",
        model="kimi-k3",
        temperature=None,
        max_tokens=131_072,
    )
    fake = _FakeCompletions()
    provider._client = SimpleNamespace(chat=SimpleNamespace(completions=fake))
    provider._profile_reasoning_effort = "high"

    chunks = []
    async for chunk in provider._raw_stream_chat(
        [{"role": "user", "content": "hello"}]
    ):
        chunks.append(chunk)

    assert chunks == []
    assert fake.kwargs["model"] == "kimi-k3"
    assert fake.kwargs["max_completion_tokens"] == 131_072
    assert "max_tokens" not in fake.kwargs
    assert fake.kwargs["reasoning_effort"] == "high"
    assert "temperature" not in fake.kwargs
    assert "extra_body" not in fake.kwargs
