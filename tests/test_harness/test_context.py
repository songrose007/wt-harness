"""上下文引擎测试。"""

import tempfile
from pathlib import Path

import pytest

from wtah.harness import ContextEngine
from wtah.session import Event, EventLog, SessionState


@pytest.fixture
def event_log():
    d = tempfile.mkdtemp()
    log = EventLog(Path(d))
    log.emit(Event(id="1", type="agent_start", agent="planner", content="Started"))
    log.emit(Event(id="2", type="checkpoint", agent="harness", content="CP1"))
    log.emit(Event(id="3", type="agent_end", agent="planner", content="Done"))
    yield log
    import shutil
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def session_state():
    return SessionState(
        session_id="test-session",
        project_id="test-project",
        created_at="2025-01-01T00:00:00",
        last_active="2025-01-01T00:00:00",
        current_phase="generating",
        current_sprint=1,
        total_sprints=4,
    )


class TestContextEngine:
    def test_build_compaction(self, event_log, session_state):
        engine = ContextEngine(strategy="compaction")
        result = engine.build(event_log, session_state, "System prompt", include_recent=2)
        assert len(result) == 1
        assert "Started" not in result[0]["content"]  # only last 2

    def test_build_reset(self, event_log, session_state):
        engine = ContextEngine(strategy="reset")
        result = engine.build(event_log, session_state, "System prompt")
        assert len(result) == 1
        assert "test-session" in result[0]["content"]
        assert "generating" in result[0]["content"]

    def test_build_hybrid(self, event_log, session_state):
        engine = ContextEngine(strategy="hybrid")
        result = engine.build(event_log, session_state, "System prompt")
        assert len(result) == 1
        # 应包含 checkpoint 之后的事件
        assert "CP1" in result[0]["content"] or "Done" in result[0]["content"]
