"""AgentLoop 调度循环测试。"""

import tempfile
from pathlib import Path

import pytest

from wtah.harness.loop import AgentLoop
from wtah.session import SessionManager, SessionState


@pytest.fixture
def loop_instance():
    return AgentLoop(anthropic_api_key="test-key", max_turns=5, model="claude-sonnet-4-6")


@pytest.fixture
def session_mgr():
    d = tempfile.mkdtemp()
    yield SessionManager(Path(d))
    import shutil
    shutil.rmtree(d, ignore_errors=True)


class TestAgentLoop:
    def test_init(self, loop_instance):
        assert loop_instance.max_turns == 5
        assert loop_instance.model == "claude-sonnet-4-6"
        assert loop_instance.context_engine is not None

    def test_run_raises_on_missing_session(self, loop_instance, session_mgr):
        with pytest.raises(ValueError, match="not found"):
            # loop.run calls session_manager.wake internally; mock it
            import asyncio
            asyncio.run(loop_instance.run(session_mgr, "missing-s", "agent", "system"))

    def test_run_emits_events(self, loop_instance, session_mgr):
        session_mgr.create("s1", "p1")
        import asyncio
        events = asyncio.run(loop_instance.run(
            session_mgr, "s1", "planner", "You are the planner."
        ))
        assert len(events) >= 2  # start + end
        types = [e.type for e in events]
        assert "agent_start" in types
        assert "agent_end" in types

    def test_run_stores_error_state_on_failure(self, loop_instance, session_mgr):
        session_mgr.create("s1", "p1")
        class MockClient:
            class Messages:
                @staticmethod
                def create(*a, **kw):
                    raise Exception("API error")
            messages = Messages()
        loop_instance.client = MockClient()
        import asyncio
        events = asyncio.run(loop_instance.run(session_mgr, "s1", "generator", "gen system"))
        assert any(e.type == "error" for e in events)

    def test_run_generates_start_event(self, loop_instance, session_mgr):
        session_mgr.create("s1", "p1")
        import asyncio

        class MockClient:
            class Messages:
                @staticmethod
                def create(*a, **kw):
                    raise StopIteration("done")
            messages = Messages()

        loop_instance.client = MockClient()
        events = asyncio.run(loop_instance.run(session_mgr, "s1", "evaluator", "eval"))
        start = [e for e in events if e.type == "agent_start"]
        assert len(start) == 1
        assert start[0].agent == "evaluator"
