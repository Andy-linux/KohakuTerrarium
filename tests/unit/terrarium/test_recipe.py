"""Unit tests for :mod:`kohakuterrarium.terrarium.recipe`.

Uses a stub ``creature_builder`` so we don't load real ``Agent``
instances — the engine layer only cares about ``Creature.agent``
shape, which our fake satisfies.
"""

from pathlib import Path

import pytest


from kohakuterrarium.errors import GraphManifestPersistenceError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium import recipe as recipe_mod
from kohakuterrarium.terrarium import graph_checkpoint
from kohakuterrarium.terrarium.config import (
    ChannelConfig,
    CreatureConfig,
    RootConfig,
    TerrariumConfig,
)
from kohakuterrarium.terrarium.creature_host import Creature
from kohakuterrarium.terrarium.engine import Terrarium
from kohakuterrarium.testing.terrarium import _FakeAgent


def _fake_builder(cfg, *, creature_id, pwd=None, **kw):
    return Creature(
        creature_id=creature_id,
        name=cfg.name,
        agent=_FakeAgent(name=cfg.name),
    )


def _creature_cfg(name, listen=None, send=None):
    return CreatureConfig(
        name=name,
        config_data={"name": name},
        base_dir=Path("."),
        listen_channels=list(listen or []),
        send_channels=list(send or []),
    )


def _recipe(creatures=None, channels=None, root=None):
    return TerrariumConfig(
        name="test",
        creatures=list(creatures or []),
        channels=list(channels or []),
        root=root,
    )


# ── _resolve_recipe ───────────────────────────────────────────


class TestResolveRecipe:
    def test_passes_through_config(self):
        r = _recipe()
        assert recipe_mod._resolve_recipe(r) is r


# ── apply_recipe ──────────────────────────────────────────────


class TestApplyRecipe:
    async def test_empty_recipe(self):
        engine = Terrarium()
        try:
            r = _recipe()
            graph = await recipe_mod.apply_recipe(
                engine, r, creature_builder=_fake_builder
            )
            assert graph.graph_id  # got a graph id
            assert graph.creature_ids == set()
        finally:
            await engine.shutdown()

    async def test_creates_per_creature_direct_channel(self):
        engine = Terrarium()
        try:
            r = _recipe(creatures=[_creature_cfg("alice")])
            graph = await recipe_mod.apply_recipe(
                engine, r, creature_builder=_fake_builder
            )
            # Per-creature direct channel auto-added.
            assert "alice" in graph.channels
            # Auto-listen on own channel.
            alice = engine.get_creature("alice")
            assert "alice" in alice.listen_channels
        finally:
            await engine.shutdown()

    async def test_declared_channels(self):
        engine = Terrarium()
        try:
            r = _recipe(
                creatures=[
                    _creature_cfg("alice", listen=["chat"], send=["chat"]),
                    _creature_cfg("bob", listen=["chat"]),
                ],
                channels=[ChannelConfig(name="chat")],
            )
            graph = await recipe_mod.apply_recipe(
                engine, r, creature_builder=_fake_builder
            )
            assert "chat" in graph.channels
            alice = engine.get_creature("alice")
            assert "chat" in alice.send_channels
        finally:
            await engine.shutdown()

    async def test_skip_undeclared_listen_channel(self):
        engine = Terrarium()
        try:
            # Listen channel "ghost" not declared — should be silently
            # skipped without raising.
            r = _recipe(
                creatures=[_creature_cfg("alice", listen=["ghost"])],
            )
            await recipe_mod.apply_recipe(engine, r, creature_builder=_fake_builder)
            alice = engine.get_creature("alice")
            assert "ghost" not in alice.listen_channels
        finally:
            await engine.shutdown()

    async def test_recipe_with_root(self):
        engine = Terrarium()
        try:
            r = _recipe(
                creatures=[_creature_cfg("bob")],
                root=RootConfig(config_data={"name": "root"}, base_dir=Path(".")),
            )
            graph = await recipe_mod.apply_recipe(
                engine, r, creature_builder=_fake_builder
            )
            # report_to_root auto-added.
            assert "report_to_root" in graph.channels
            assert "root" in graph.creature_ids
            root = engine.get_creature("root")
            assert root.is_privileged is True
            # bob got send edge on report_to_root.
            bob = engine.get_creature("bob")
            assert "report_to_root" in bob.send_channels
        finally:
            await engine.shutdown()

    async def test_two_rooted_recipes_get_graph_scoped_root_ids(self):
        engine = Terrarium()
        try:
            rooted = _recipe(
                creatures=[_creature_cfg("worker")],
                root=RootConfig(config_data={"name": "root"}, base_dir=Path(".")),
            )

            first = await engine.apply_recipe(
                rooted, creature_builder=_fake_builder, session=False
            )
            second = await engine.apply_recipe(
                rooted, creature_builder=_fake_builder, session=False
            )

            assert first.graph_id != second.graph_id
            assert first.creature_ids == {"root", "worker"}
            assert second.creature_ids == {"root_2", "worker_2"}
            assert engine.get_creature("root").is_privileged is True
            assert engine.get_creature("root_2").is_privileged is True
            assert engine.get_creature("root").graph_id == first.graph_id
            assert engine.get_creature("root_2").graph_id == second.graph_id
        finally:
            await engine.shutdown()

    async def test_fresh_recipe_failure_rolls_back_only_new_graph(self):
        engine = Terrarium()
        try:
            existing = await engine.apply_recipe(
                _recipe(creatures=[_creature_cfg("existing")]),
                creature_builder=_fake_builder,
                session=False,
            )
            graphs_before = set(engine._topology.graphs)

            def fail_on_root(cfg, *, creature_id, pwd=None, **kw):
                if cfg.name == "root":
                    raise RuntimeError("root build failed")
                return _fake_builder(cfg, creature_id=creature_id, pwd=pwd, **kw)

            rooted = _recipe(
                creatures=[_creature_cfg("worker")],
                root=RootConfig(config_data={"name": "root"}, base_dir=Path(".")),
            )
            with pytest.raises(RuntimeError, match="root build failed"):
                await engine.apply_recipe(
                    rooted, creature_builder=fail_on_root, session=False
                )

            assert set(engine._topology.graphs) == graphs_before
            assert engine.get_graph(existing.graph_id).creature_ids == {"existing"}
            assert engine.get_creature("existing").graph_id == existing.graph_id
            with pytest.raises(KeyError):
                engine.get_creature("worker")
        finally:
            await engine.shutdown()

    async def test_checkpoint_failure_rolls_back_graph_and_closes_store(
        self, monkeypatch, tmp_path
    ):
        engine = Terrarium()
        session_path = tmp_path / "checkpoint-failure.kohakutr"

        def fail_checkpoint(*args, **kwargs):
            raise RuntimeError("checkpoint write failed")

        monkeypatch.setattr(
            graph_checkpoint._manifest,
            "checkpoint_graph",
            fail_checkpoint,
        )
        try:
            with pytest.raises(
                GraphManifestPersistenceError,
                match="checkpoint write failed",
            ):
                await engine.apply_recipe(
                    _recipe(creatures=[_creature_cfg("worker")]),
                    creature_builder=_fake_builder,
                    session=session_path,
                )

            assert engine.list_graphs() == []
            assert engine.list_creatures() == []
            assert engine._session_stores == {}
            assert engine._owned_sessions == set()

            reopened = SessionStore(str(session_path))
            reopened.close(update_status=False)
        finally:
            await engine.shutdown()

    async def test_reuses_existing_graph(self):
        engine = Terrarium()
        try:
            r1 = _recipe(creatures=[_creature_cfg("alice")])
            g1 = await recipe_mod.apply_recipe(
                engine, r1, creature_builder=_fake_builder
            )
            r2 = _recipe(creatures=[_creature_cfg("bob")])
            g2 = await recipe_mod.apply_recipe(
                engine,
                r2,
                graph=g1.graph_id,
                creature_builder=_fake_builder,
            )
            assert g1.graph_id == g2.graph_id
            assert "alice" in g2.creature_ids
            assert "bob" in g2.creature_ids
        finally:
            await engine.shutdown()


# ── _build_recipe_creature ────────────────────────────────────


class TestBuildRecipeCreature:
    def test_use_default_builder_passes_kwargs(self):
        called = {}

        def default(cfg, *, creature_id, pwd, llm, environment, strict=True):
            called.update(
                {
                    "creature_id": creature_id,
                    "pwd": pwd,
                    "llm": llm,
                    "environment": environment,
                }
            )
            return Creature(
                creature_id=creature_id,
                name=cfg.name,
                agent=_FakeAgent(name=cfg.name),
            )

        cfg = _creature_cfg("x")
        env = object()
        recipe_mod._build_recipe_creature(
            default,
            cfg,
            creature_id="cid",
            pwd="/wd",
            llm="model",
            env=env,
            use_default_builder=True,
        )
        assert called == {
            "creature_id": "cid",
            "pwd": "/wd",
            "llm": "model",
            "environment": env,
        }

    def test_stub_builder_injects_env(self):
        cfg = _creature_cfg("x")
        env = object()
        out = recipe_mod._build_recipe_creature(
            _fake_builder,
            cfg,
            creature_id="cid",
            pwd=None,
            llm=None,
            env=env,
            use_default_builder=False,
        )
        assert out.agent.environment is env
