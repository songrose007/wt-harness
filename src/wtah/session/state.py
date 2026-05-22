"""会话状态管理 — 恢复/回退机制。

实现 Managed Agents 的 wake() 恢复能力：
- 从上次 checkpoint 恢复
- 回退到任意事件点
- Session 独立于 context window
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from .event_log import Event, EventLog


class SessionState(BaseModel):
    session_id: str
    project_id: str
    created_at: str
    last_active: str
    current_phase: str = "idle"  # planning, generating, evaluating, reviewing, done
    current_sprint: int = 0
    total_sprints: int = 0
    checkpoints: list[str] = Field(default_factory=list)  # checkpoint timestamps


class SessionManager:
    """管理会话生命周期：创建、恢复、回退、结束。"""

    def __init__(self, projects_dir: Path) -> None:
        self.projects_dir = Path(projects_dir)
        self.projects_dir.mkdir(parents=True, exist_ok=True)

    def _session_path(self, session_id: str) -> Path:
        return self.projects_dir / session_id

    def _state_path(self, session_id: str) -> Path:
        return self._session_path(session_id) / "state.json"

    def create(self, session_id: str, project_id: str) -> SessionState:
        """创建新会话。"""
        state = SessionState(
            session_id=session_id,
            project_id=project_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            last_active=datetime.now(timezone.utc).isoformat(),
        )
        self._session_path(session_id).mkdir(parents=True, exist_ok=True)
        self._save_state(state)
        return state

    def wake(self, session_id: str) -> SessionState | None:
        """恢复已有会话。返回 None 表示会话不存在。"""
        path = self._state_path(session_id)
        if not path.exists():
            return None
        state = SessionState.model_validate_json(path.read_text())
        state.last_active = datetime.now(timezone.utc).isoformat()
        self._save_state(state)
        return state

    def checkpoint(self, session_id: str, phase: str, sprint: int) -> str:
        """创建检查点，返回时间戳。"""
        state = self.wake(session_id)
        if not state:
            raise ValueError(f"Session {session_id} not found")
        ts = datetime.now(timezone.utc).isoformat()
        state.checkpoints.append(ts)
        state.current_phase = phase
        state.current_sprint = sprint
        state.last_active = ts
        self._save_state(state)

        event_log = EventLog(self._session_path(session_id))
        event_log.emit(Event(
            id=f"checkpoint-{ts}",
            timestamp=ts,
            type="checkpoint",
            agent="harness",
            content=f"Checkpoint: phase={phase}, sprint={sprint}",
            metadata={"phase": phase, "sprint": sprint},
        ))
        return ts

    def rollback(self, session_id: str, to_checkpoint: str) -> SessionState:
        """回退到指定检查点的状态。"""
        state = self.wake(session_id)
        if not state:
            raise ValueError(f"Session {session_id} not found")
        if to_checkpoint not in state.checkpoints:
            raise ValueError(f"Checkpoint {to_checkpoint} not found in session {session_id}")

        idx = state.checkpoints.index(to_checkpoint)
        state.checkpoints = state.checkpoints[: idx + 1]

        # 从事件日志恢复检查点时的 phase 和 sprint
        event_log = self.get_event_log(session_id)
        for event in reversed(event_log.get_events()):
            if event.timestamp == to_checkpoint and event.type == "checkpoint":
                state.current_phase = event.metadata.get("phase", state.current_phase)
                state.current_sprint = event.metadata.get("sprint", state.current_sprint)
                break

        state.last_active = datetime.now(timezone.utc).isoformat()
        self._save_state(state)
        return state

    def get_event_log(self, session_id: str) -> EventLog:
        return EventLog(self._session_path(session_id))

    def _save_state(self, state: SessionState) -> None:
        self._state_path(state.session_id).write_text(state.model_dump_json(indent=2))
