"""Configuration contract for selective Terrarium tool auto-injection."""

from kohakuterrarium.core.config import load_agent_config


def test_disable_engine_tools_key_is_parsed_onto_config(tmp_path):
    (tmp_path / "config.yaml").write_text(
        "name: observer\ndisable_engine_tools:\n  - group_send\n  - send_channel\n",
        encoding="utf-8",
    )

    config = load_agent_config(tmp_path)

    assert config.disable_engine_tools == ["group_send", "send_channel"]


def test_disable_engine_plugins_key_is_parsed_onto_config(tmp_path):
    (tmp_path / "config.yaml").write_text(
        "name: observer\ndisable_engine_plugins:\n  - goal\n",
        encoding="utf-8",
    )

    config = load_agent_config(tmp_path)

    assert config.disable_engine_plugins == ["goal"]
