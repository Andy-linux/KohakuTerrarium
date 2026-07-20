"""Engine-facing recipe apply lifecycle and precise rollback."""

from __future__ import annotations

from typing import Any

import kohakuterrarium.terrarium.autosession as _autosession
import kohakuterrarium.terrarium.graph_checkpoint as _checkpoint
import kohakuterrarium.terrarium.recipe as _recipe
import kohakuterrarium.terrarium.wiring as _wiring
from kohakuterrarium.utils.logging import get_logger

_logger = get_logger(__name__)


async def apply(
    engine,
    recipe,
    *,
    graph=None,
    pwd: str | None = None,
    llm: Any = None,
    strict: bool = True,
    start: bool = True,
    session=None,
    creature_builder=None,
    created_ids: list[str] | None = None,
):
    """Apply one recipe and roll back only objects created by this call."""
    recipe_created_ids: list[str] = []
    recipe_created_graph_ids: list[str] = []
    kwargs = {
        "graph": graph,
        "pwd": pwd if pwd is not None else engine._pwd,
        "strict": strict,
        "start": start,
        "creature_builder": creature_builder,
        "created_ids": recipe_created_ids,
        "created_graph_ids": recipe_created_graph_ids,
    }
    if llm is not None:
        kwargs["llm"] = llm

    topology = None
    try:
        with _checkpoint.suppress(engine):
            topology = await _recipe.apply_recipe(engine, recipe, **kwargs)
            if topology is not None:
                await _autosession.attach_for_recipe(
                    engine,
                    topology.graph_id,
                    recipe=recipe,
                    session=session,
                )
        if topology is not None:
            await _checkpoint.checkpoint(engine, topology.graph_id)
    except BaseException:
        if created_ids is not None:
            created_ids.extend(recipe_created_ids)
        await rollback(engine, recipe_created_ids, recipe_created_graph_ids)
        raise

    if created_ids is not None:
        created_ids.extend(recipe_created_ids)
    return topology


async def rollback(
    engine,
    creature_ids: list[str],
    graph_ids: list[str],
) -> None:
    """Best-effort rollback using exact IDs recorded during recipe creation."""
    for graph_id in graph_ids:
        store = engine._session_stores.pop(graph_id, None)
        owned = graph_id in engine._owned_sessions
        engine._owned_sessions.discard(graph_id)
        if engine._drive_runtime is not None:
            try:
                await engine._drive_runtime.detach_graph(graph_id)
            except Exception:
                _logger.warning(
                    "recipe rollback: detach graph store failed",
                    graph_id=graph_id,
                    exc_info=True,
                )
        if owned and store is not None:
            try:
                store.close(update_status=False)
            except Exception:
                _logger.warning(
                    "recipe rollback: close session store failed",
                    graph_id=graph_id,
                    exc_info=True,
                )

    for creature_id in reversed(creature_ids):
        if creature_id not in engine._creatures:
            continue
        try:
            await engine.remove_creature(creature_id)
        except Exception:
            _logger.warning(
                "recipe rollback: remove_creature failed",
                creature_id=creature_id,
                exc_info=True,
            )

    for graph_id in graph_ids:
        graph_state = engine._topology.graphs.get(graph_id)
        if graph_state is not None and graph_state.creature_ids:
            continue
        engine._topology.graphs.pop(graph_id, None)
        engine._environments.pop(graph_id, None)
        _checkpoint.discard(engine, graph_id)
        if engine._drive_runtime is not None:
            engine._drive_runtime.registry.drop_graph(graph_id)
    _wiring.install_output_wiring_resolver(engine)
