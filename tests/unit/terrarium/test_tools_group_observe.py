"""Read-only, bounded and redacted group observation."""

import json
from datetime import datetime
from types import SimpleNamespace

import kohakuterrarium.terrarium.tools_group_observe as observe_mod
from kohakuterrarium.core.job import JobState, JobStatus, JobType
from kohakuterrarium.terrarium.tools_group import ENGINE_BASIC_TOOL_NAMES


class _Store:
    def __init__(self, events):
        self.events = events
        self.calls = []

    def get_recent_events(self, agent, *, limit, after_event_id=None):
        self.calls.append((agent, limit, after_event_id))
        return self.events


def _job(job_type, name, job_id):
    return JobStatus(
        job_id=job_id,
        job_type=job_type,
        type_name=name,
        state=JobState.RUNNING,
        start_time=datetime(2026, 8, 2, 12, 0, 0),
        preview="must not leak",
        error="must not leak",
        context={"secret": "must not leak"},
    )


def _context(events):
    store = _Store(events)
    tool_job = _job(JobType.TOOL, "shell", "shell_deadbeef")
    subagent_job = _job(JobType.SUBAGENT, "research", "research_cafebabe")
    root_agent = SimpleNamespace(
        config=SimpleNamespace(name="general"),
        session_store=store,
        executor=SimpleNamespace(get_running_jobs=lambda: [tool_job]),
        subagent_manager=SimpleNamespace(get_running_jobs=lambda: [subagent_job]),
        _processing_task=SimpleNamespace(done=lambda: False),
    )
    root = SimpleNamespace(
        creature_id="general-id",
        name="general",
        is_privileged=True,
        status="busy",
        agent=root_agent,
    )
    mentor = SimpleNamespace(
        creature_id="mentor-id",
        name="mentor",
        is_privileged=False,
        status="idle",
        agent=SimpleNamespace(config=SimpleNamespace(name="mentor")),
    )
    graph = SimpleNamespace(graph_id="g1", creature_ids={"general-id", "mentor-id"})
    engine = SimpleNamespace(
        _creatures={"general-id": root, "mentor-id": mentor},
        _session_stores={"g1": store},
    )
    return SimpleNamespace(engine=engine, caller=mentor, graph=graph), store


def _events():
    return [
        {
            "type": "user_input",
            "event_id": 10,
            "ts": 1_785_666_000.0,
            "content": "deploy api_key=super-secret-value then continue " + "x" * 300,
        },
        {
            "type": "tool_call",
            "event_id": 11,
            "ts": 1_785_666_001.0,
            "name": "shell[abc123]",
            "args": {"command": "print super-secret-value"},
        },
        {
            "type": "tool_result",
            "event_id": 12,
            "ts": 1_785_666_002.0,
            "name": "shell[abc123]",
            "output": "private file contents",
            "error": "credential super-secret-value",
        },
        {
            "type": "subagent_call",
            "event_id": 13,
            "ts": 1_785_666_003.0,
            "name": "researcher",
            "task": "look up password=hunter2",
        },
        {
            "type": "text_chunk",
            "event_id": 14,
            "ts": 1_785_666_004.0,
            "content": "assistant private output",
        },
    ]


class TestGroupObserve:
    async def test_returns_only_bounded_redacted_allowlist(self, monkeypatch):
        gctx, store = _context(_events())
        requested = {}

        def _resolve(context, *, require_privileged=True):
            requested["require_privileged"] = require_privileged
            return gctx, None

        monkeypatch.setattr(observe_mod, "resolve_or_error", _resolve)

        result = await observe_mod.GroupObserveTool()._execute(
            {"target": "root", "limit": 12, "after_event_id": 9}
        )
        body = json.loads(result.output)
        encoded = json.dumps(body)

        assert requested["require_privileged"] is False
        assert store.calls == [("general", 12, 9)]
        assert body["target"]["status"] == "busy"
        assert body["cursor"]["next_event_id"] == 14
        assert body["task_preview"]["text"].endswith("…")
        assert len(body["task_preview"]["text"]) <= 256
        assert "super-secret-value" not in encoded
        assert "hunter2" not in encoded
        assert "private file contents" not in encoded
        assert "assistant private output" not in encoded
        assert "args" not in encoded and "output" not in encoded
        assert body["active"]["tools"] == [
            {"name": "shell", "state": "running", "started_at": "2026-08-02T12:00:00Z"}
        ]
        assert body["active"]["subagents"][0]["name"] == "research"

    async def test_cross_graph_resolution_error_is_fail_closed(self, monkeypatch):
        gctx, _ = _context([])
        monkeypatch.setattr(
            observe_mod,
            "resolve_or_error",
            lambda context, **kwargs: (gctx, None),
        )
        sentinel = observe_mod.err("target is not in caller graph")
        monkeypatch.setattr(
            observe_mod,
            "resolve_target_or_error",
            lambda context, target: (None, sentinel),
        )

        result = await observe_mod.GroupObserveTool()._execute({"target": "outside"})

        assert result.error == "target is not in caller graph"

    def test_not_auto_granted_to_engine_creatures(self):
        assert "group_observe" not in ENGINE_BASIC_TOOL_NAMES
