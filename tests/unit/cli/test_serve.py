"""Regression coverage for daemon runtime-file placement."""

import importlib
import os

import kohakuterrarium.cli.serve as serve


def test_daemon_runtime_files_follow_kt_config_dir(tmp_path) -> None:
    """PID, state, and log files stay under the configured deployment home."""
    previous = os.environ.get("KT_CONFIG_DIR")
    config_home = tmp_path / "kohaku-home"
    try:
        os.environ["KT_CONFIG_DIR"] = str(config_home)
        reloaded = importlib.reload(serve)

        assert reloaded.RUN_DIR == config_home / "run"
        assert reloaded.PID_PATH == config_home / "run" / "web.pid"
        assert reloaded.STATE_PATH == config_home / "run" / "web.json"
        assert reloaded.LOG_PATH == config_home / "run" / "web.log"
    finally:
        if previous is None:
            os.environ.pop("KT_CONFIG_DIR", None)
        else:
            os.environ["KT_CONFIG_DIR"] = previous
        importlib.reload(serve)
