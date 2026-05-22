"""上下文工程 — Compaction vs Reset 策略。

from Harness Design: Opus 4.6+ 用自动 compaction，早期模型需 context reset。
策略可配置，默认使用 SDK compaction。
"""

from typing import Any

from ..session import EventLog, SessionState


class ContextEngine:
    """构建和管理 Agent 上下文窗口内容。"""

    def __init__(
        self,
        strategy: str = "compaction",  # "compaction" | "reset" | "hybrid"
        max_context_events: int = 200,
    ) -> None:
        self.strategy = strategy
        self.max_context_events = max_context_events

    def build(
        self,
        event_log: EventLog,
        session_state: SessionState,
        system_prompt: str,
        include_recent: int = 50,
    ) -> list[dict[str, Any]]:
        """构建发送给 Claude 的消息列表。

        策略:
        - compaction: 依赖 SDK 自动压缩，只发送最近 N 个事件
        - reset: 只发送系统提示词 + 会话状态摘要，完全重置上下文
        - hybrid: 保留最近的 checkpoint 事件 + 新事件
        """
        events = event_log.get_events()

        if self.strategy == "compaction":
            recent = events[-include_recent:] if len(events) > include_recent else events
            return [{"role": "user", "content": self._format_events(recent)}]

        if self.strategy == "reset":
            return [{"role": "user", "content": self._build_reset_message(session_state)}]

        # hybrid: 保留 checkpoint 边界
        checkpoint_events = [e for e in events if e.type == "checkpoint"]
        if checkpoint_events:
            last_cp = checkpoint_events[-1]
            recent = [e for e in events if e.timestamp >= last_cp.timestamp]
        else:
            recent = events[-include_recent:]
        return [{"role": "user", "content": self._format_events(recent)}]

    def _format_events(self, events: list) -> str:
        lines = []
        for e in events:
            lines.append(f"[{e.agent}/{e.type}] {e.content[:500]}")
        return "\n".join(lines)

    def _build_reset_message(self, state: SessionState) -> str:
        return (
            f"Session {state.session_id} resumed.\n"
            f"Phase: {state.current_phase}\n"
            f"Sprint: {state.current_sprint}/{state.total_sprints}\n"
            f"Checkpoints: {len(state.checkpoints)}\n"
            f"Continue from the last checkpoint."
        )
