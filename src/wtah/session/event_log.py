"""仅追加事件日志 — Managed Agents Session 模式。

每个事件是不可变的、带时间戳的记录。
持久化为 JSONL 格式，支持按位置切片查询。
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class Event(BaseModel):
    id: str
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    type: str  # agent_start, tool_call, tool_result, checkpoint, error, agent_end
    agent: str  # planner, generator, evaluator, reviewer
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class EventLog:
    """仅追加事件日志。写入 JSONL 文件，支持切片读取。"""

    def __init__(self, session_dir: Path) -> None:
        self.session_dir = session_dir
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = session_dir / "events.jsonl"

    def emit(self, event: Event) -> None:
        with open(self.log_path, "a") as f:
            f.write(event.model_dump_json() + "\n")

    def get_events(self, since: str | None = None, agent: str | None = None) -> list[Event]:
        if not self.log_path.exists():
            return []
        events: list[Event] = []
        with open(self.log_path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                event = Event.model_validate_json(line)
                if since and event.timestamp <= since:
                    continue
                if agent and event.agent != agent:
                    continue
                events.append(event)
        return events

    def last_checkpoint(self) -> str | None:
        if not self.log_path.exists():
            return None
        with open(self.log_path) as f:
            for line in reversed(list(f)):
                line = line.strip()
                if not line:
                    continue
                event = Event.model_validate_json(line)
                if event.type == "checkpoint":
                    return event.timestamp
        return None

    def get_range(self, start: int = 0, count: int = 50) -> list[Event]:
        if not self.log_path.exists():
            return []
        events: list[Event] = []
        with open(self.log_path) as f:
            for i, line in enumerate(f):
                if i < start:
                    continue
                if i >= start + count:
                    break
                line = line.strip()
                if not line:
                    continue
                events.append(Event.model_validate_json(line))
        return events

    def clear(self) -> None:
        self.log_path.write_text("")
