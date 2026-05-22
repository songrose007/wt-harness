"""Session EventLog 测试。"""

import tempfile
from pathlib import Path

import pytest

from wtah.session import Event, EventLog


@pytest.fixture
def event_log():
    d = tempfile.mkdtemp()
    yield EventLog(Path(d))
    import shutil
    shutil.rmtree(d, ignore_errors=True)


class TestEvent:
    def test_create_event(self):
        e = Event(id="test-1", type="agent_start", agent="planner", content="test")
        assert e.id == "test-1"
        assert e.type == "agent_start"
        assert e.agent == "planner"
        assert e.content == "test"
        assert e.timestamp is not None

    def test_event_serialization(self):
        e = Event(id="test-1", type="test", agent="planner", content="hello",
                  metadata={"key": "value"})
        data = e.model_dump_json()
        restored = Event.model_validate_json(data)
        assert restored.id == e.id
        assert restored.metadata == {"key": "value"}


class TestEventLog:
    def test_emit_and_get(self, event_log):
        e = Event(id="1", type="test", agent="planner", content="hello")
        event_log.emit(e)
        events = event_log.get_events()
        assert len(events) == 1
        assert events[0].id == "1"

    def test_get_events_since(self, event_log):
        e1 = Event(id="1", type="test", agent="planner", content="first",
                   timestamp="2025-01-01T00:00:00")
        e2 = Event(id="2", type="test", agent="planner", content="second",
                   timestamp="2025-01-02T00:00:00")
        event_log.emit(e1)
        event_log.emit(e2)

        events = event_log.get_events(since="2025-01-01T12:00:00")
        assert len(events) == 1
        assert events[0].id == "2"

    def test_filter_by_agent(self, event_log):
        event_log.emit(Event(id="1", type="test", agent="planner", content="p"))
        event_log.emit(Event(id="2", type="test", agent="generator", content="g"))
        events = event_log.get_events(agent="planner")
        assert len(events) == 1
        assert events[0].agent == "planner"

    def test_last_checkpoint(self, event_log):
        event_log.emit(Event(id="1", type="agent_start", agent="planner", content=""))
        assert event_log.last_checkpoint() is None
        event_log.emit(Event(id="2", type="checkpoint", agent="harness", content="cp1"))
        assert event_log.last_checkpoint() is not None

    def test_get_range(self, event_log):
        for i in range(10):
            event_log.emit(Event(id=str(i), type="test", agent="test", content=f"msg{i}"))
        events = event_log.get_range(start=5, count=3)
        assert len(events) == 3
        assert events[0].id == "5"

    def test_empty_log(self, event_log):
        assert event_log.get_events() == []
        assert event_log.get_range() == []
        assert event_log.last_checkpoint() is None

    def test_clear(self, event_log):
        event_log.emit(Event(id="1", type="test", agent="test", content=""))
        event_log.clear()
        assert event_log.get_events() == []
