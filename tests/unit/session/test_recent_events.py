"""Bounded recent-event reads for observer-style consumers."""

import pytest

from kohakuterrarium.session.store import SessionStore


def _store(tmp_path):
    store = SessionStore(str(tmp_path / "recent.kohakutr"))
    store.init_meta("recent", "agent", "/config", "/work", ["alice"])
    return store


class TestGetRecentEvents:
    def test_tail_read_is_chronological_without_full_history_scan(self, tmp_path):
        store = _store(tmp_path)
        try:
            for index in range(5):
                store.append_event("alice", "marker", {"content": str(index)})
            store.get_events = lambda agent: (_ for _ in ()).throw(
                AssertionError("full history scan is forbidden")
            )

            events = store.get_recent_events("alice", limit=2)

            assert [event["content"] for event in events] == ["3", "4"]
        finally:
            store.close()

    def test_cursor_pages_forward_from_first_unseen_event(self, tmp_path):
        store = _store(tmp_path)
        try:
            ids = [
                store.append_event("alice", "marker", {"content": str(index)})[1]
                for index in range(5)
            ]

            page = store.get_recent_events("alice", limit=2, after_event_id=ids[0])

            assert [event["event_id"] for event in page] == ids[1:3]
        finally:
            store.close()

    @pytest.mark.parametrize("limit", [0, -1, 101])
    def test_limit_is_hard_bounded(self, tmp_path, limit):
        store = _store(tmp_path)
        try:
            with pytest.raises(ValueError, match="between 1 and 100"):
                store.get_recent_events("alice", limit=limit)
        finally:
            store.close()
