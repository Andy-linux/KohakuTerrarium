"""Bounded, read-only observation of one creature in the caller's graph."""

import re
from datetime import datetime, timezone
from typing import Any

from kohakuterrarium.builtins.tool_catalog import register_builtin
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.terrarium.tools_group_common import (
    err,
    ok,
    resolve_or_error,
    resolve_target_or_error,
)

_DEFAULT_LIMIT = 12
_MAX_LIMIT = 20
_MAX_PREVIEW_CHARS = 256
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|token|password|passwd|secret|authorization)"
    r"\b\s*[:=]\s*(?:\"[^\"]*\"|'[^']*'|\S+)"
)
_BEARER = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+")
_OPENAI_STYLE_KEY = re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b")


@register_builtin("group_observe")
class GroupObserveTool(BaseTool):
    """Expose a deliberately small observer view without conversation access."""

    needs_context = True

    @property
    def tool_name(self) -> str:
        return "group_observe"

    @property
    def description(self) -> str:
        return (
            "Read bounded status and redacted activity metadata for one creature "
            "in your graph; never returns prompts, outputs, arguments or files"
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "target": {"type": "string", "default": "root"},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": _MAX_LIMIT,
                    "default": _DEFAULT_LIMIT,
                },
                "after_event_id": {"type": ["integer", "null"], "minimum": 0},
            },
        }

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        gctx, error = resolve_or_error(context, require_privileged=False)
        if error is not None:
            return error

        target_name = args.get("target", "root") or "root"
        if not isinstance(target_name, str):
            return err("target must be a creature name/id or 'root'")
        limit = args.get("limit", _DEFAULT_LIMIT)
        if isinstance(limit, bool) or not isinstance(limit, int):
            return err(f"limit must be an integer between 1 and {_MAX_LIMIT}")
        if not 1 <= limit <= _MAX_LIMIT:
            return err(f"limit must be between 1 and {_MAX_LIMIT}")
        after_event_id = args.get("after_event_id")
        if after_event_id is not None and (
            isinstance(after_event_id, bool)
            or not isinstance(after_event_id, int)
            or after_event_id < 0
        ):
            return err("after_event_id must be a non-negative integer")

        if target_name == "root":
            target = _graph_root(gctx)
            if target is None:
                return err("caller graph has no privileged root creature")
        else:
            target, error = resolve_target_or_error(gctx, target_name)
            if error is not None:
                return error

        agent = getattr(target, "agent", None)
        store = getattr(agent, "session_store", None)
        if store is None:
            store = getattr(gctx.engine, "_session_stores", {}).get(gctx.graph.graph_id)
        if store is None or not hasattr(store, "get_recent_events"):
            return err("target graph has no observable session store")

        event_agent = getattr(getattr(agent, "config", None), "name", None)
        if not isinstance(event_agent, str) or not event_agent:
            event_agent = getattr(target, "name", "")
        try:
            events = store.get_recent_events(
                event_agent,
                limit=limit,
                after_event_id=after_event_id,
            )
        except (TypeError, ValueError) as exc:
            return err(f"bounded event read rejected: {exc}")

        event_ids = [
            event.get("event_id")
            for event in events
            if isinstance(event.get("event_id"), int)
        ]
        next_event_id = max(event_ids, default=after_event_id)
        task_preview = _latest_task_preview(events)
        payload: dict[str, Any] = {
            "observed_at": _utc_now(),
            "graph_id": gctx.graph.graph_id,
            "target": {
                "creature_id": getattr(target, "creature_id", ""),
                "name": getattr(target, "name", event_agent),
                "status": getattr(target, "status", "unknown"),
                "is_processing": _is_processing(agent),
            },
            "cursor": {
                "after_event_id": after_event_id,
                "next_event_id": next_event_id,
            },
            "recent_activity": _safe_activity(events),
            "active": {
                "tools": _active_jobs(getattr(agent, "executor", None)),
                "subagents": _active_jobs(getattr(agent, "subagent_manager", None)),
            },
        }
        if task_preview is not None:
            payload["task_preview"] = task_preview
        return ok(payload)


def _graph_root(gctx: Any) -> Any | None:
    candidates = []
    for creature_id in sorted(gctx.graph.creature_ids):
        creature = gctx.engine._creatures.get(creature_id)
        if (
            creature is not None
            and getattr(creature, "creature_id", None) == creature_id
            and getattr(creature, "is_privileged", False)
        ):
            candidates.append(creature)
    if not candidates:
        return None
    caller = gctx.caller
    if caller in candidates:
        return caller
    return candidates[0]


def _latest_task_preview(events: list[dict[str, Any]]) -> dict[str, str] | None:
    for event in reversed(events):
        if event.get("type") != "user_input":
            continue
        content = event.get("content")
        if not isinstance(content, str) or not content.strip():
            continue
        return {"source": "user_input", "text": _redacted_preview(content)}
    return None


def _redacted_preview(text: str) -> str:
    text = _SECRET_ASSIGNMENT.sub(lambda match: f"{match.group(1)}=[REDACTED]", text)
    text = _BEARER.sub("Bearer [REDACTED]", text)
    text = _OPENAI_STYLE_KEY.sub("[REDACTED]", text)
    text = " ".join(text.split())
    if len(text) <= _MAX_PREVIEW_CHARS:
        return text
    return text[: _MAX_PREVIEW_CHARS - 1] + "…"


def _safe_activity(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for event in events:
        event_type = event.get("type")
        item: dict[str, Any] | None = None
        if event_type == "tool_call":
            item = {
                "kind": "tool",
                "name": _base_name(event.get("name")),
                "state": "started",
            }
        elif event_type == "tool_result":
            item = {
                "kind": "tool",
                "name": _base_name(event.get("name")),
                "state": "error" if event.get("exit_code") else "completed",
            }
        elif event_type == "subagent_call":
            item = {
                "kind": "subagent",
                "name": _base_name(event.get("name")),
                "state": "started",
            }
        elif event_type == "subagent_result":
            item = {
                "kind": "subagent",
                "name": _base_name(event.get("name")),
                "state": "error" if event.get("error") else "completed",
            }
        elif event_type in {"processing_start", "processing_end"}:
            item = {
                "kind": "turn",
                "state": "started" if event_type.endswith("start") else "completed",
            }
        if item is None:
            continue
        event_id = event.get("event_id")
        if isinstance(event_id, int):
            item["event_id"] = event_id
        timestamp = _format_timestamp(event.get("ts"))
        if timestamp:
            item["at"] = timestamp
        out.append(item)
    return out


def _active_jobs(owner: Any) -> list[dict[str, str]]:
    getter = getattr(owner, "get_running_jobs", None)
    if not callable(getter):
        return []
    out = []
    for job in getter():
        state = getattr(getattr(job, "state", None), "value", None) or str(
            getattr(job, "state", "unknown")
        )
        item = {
            "name": str(getattr(job, "type_name", "")),
            "state": state,
            "started_at": _format_datetime(getattr(job, "start_time", None)),
        }
        out.append(item)
    return out


def _base_name(value: Any) -> str:
    return str(value or "").split("[", 1)[0]


def _is_processing(agent: Any) -> bool:
    task = getattr(agent, "_processing_task", None)
    return task is not None and not task.done()


def _format_timestamp(value: Any) -> str:
    if not isinstance(value, (int, float)):
        return ""
    return (
        datetime.fromtimestamp(value, timezone.utc).isoformat().replace("+00:00", "Z")
    )


def _format_datetime(value: Any) -> str:
    if not isinstance(value, datetime):
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
