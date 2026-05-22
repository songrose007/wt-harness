"""Session 状态管理测试。"""

import tempfile
from pathlib import Path

import pytest

from wtah.session import Event, EventLog, SessionManager, SessionState


@pytest.fixture
def session_mgr():
    d = tempfile.mkdtemp()
    yield SessionManager(Path(d))
    import shutil
    shutil.rmtree(d, ignore_errors=True)


class TestSessionManager:
    def test_create_session(self, session_mgr):
        state = session_mgr.create("s1", "p1")
        assert state.session_id == "s1"
        assert state.project_id == "p1"
        assert state.current_phase == "idle"

    def test_wake_existing(self, session_mgr):
        session_mgr.create("s1", "p1")
        state = session_mgr.wake("s1")
        assert state is not None
        assert state.project_id == "p1"

    def test_wake_nonexistent(self, session_mgr):
        assert session_mgr.wake("nonexistent") is None

    def test_checkpoint(self, session_mgr):
        session_mgr.create("s1", "p1")
        session_mgr.checkpoint("s1", "generating", 1)
        state = session_mgr.wake("s1")
        assert state is not None
        assert state.current_phase == "generating"
        assert state.current_sprint == 1
        assert len(state.checkpoints) == 1

    def test_multiple_checkpoints(self, session_mgr):
        session_mgr.create("s1", "p1")
        session_mgr.checkpoint("s1", "generating", 1)
        session_mgr.checkpoint("s1", "evaluating", 1)
        session_mgr.checkpoint("s1", "generating", 2)
        state = session_mgr.wake("s1")
        assert state is not None
        assert len(state.checkpoints) == 3
        assert state.current_sprint == 2

    def test_rollback(self, session_mgr):
        session_mgr.create("s1", "p1")
        cp1 = session_mgr.checkpoint("s1", "generating", 1)
        session_mgr.checkpoint("s1", "evaluating", 1)
        session_mgr.checkpoint("s1", "generating", 2)

        state = session_mgr.rollback("s1", cp1)
        assert state.current_sprint == 1
        assert state.current_phase == "generating"
        assert len(state.checkpoints) == 1

    def test_rollback_bad_checkpoint(self, session_mgr):
        session_mgr.create("s1", "p1")
        with pytest.raises(ValueError):
            session_mgr.rollback("s1", "bad-checkpoint")

    def test_get_event_log(self, session_mgr):
        session_mgr.create("s1", "p1")
        log = session_mgr.get_event_log("s1")
        assert isinstance(log, EventLog)
