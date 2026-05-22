"""核心调度循环 — Agent Loop。

from Managed Agents: Harness 调用 Claude 并路由工具调用的循环。
Session 独立于 context window，harness 崩溃不丢失数据。
"""

import asyncio
from datetime import datetime
from typing import Any

from anthropic import Anthropic

from ..session import Event, EventLog, SessionManager, SessionState
from .context import ContextEngine
from .tool_router import ToolRouter


class AgentLoop:
    """Agent 调度循环。管理一个 Agent 的单次运行。"""

    def __init__(
        self,
        anthropic_api_key: str | None = None,
        max_turns: int = 50,
        model: str = "claude-sonnet-4-6",
    ) -> None:
        self.client = Anthropic(api_key=anthropic_api_key)
        self.max_turns = max_turns
        self.model = model
        self.context_engine = ContextEngine()
        self.tool_router = ToolRouter()

    async def run(
        self,
        session_manager: SessionManager,
        session_id: str,
        agent_name: str,
        system_prompt: str,
        tools: list[dict[str, Any]] | None = None,
    ) -> list[Event]:
        """运行一次 Agent 循环。

        Args:
            session_manager: 会话管理器
            session_id: 当前会话ID
            agent_name: Agent 名称 (planner/generator/evaluator/reviewer)
            system_prompt: 系统提示词
            tools: 可用工具定义列表

        Returns:
            本轮产生的所有事件
        """
        state = session_manager.wake(session_id)
        if state is None:
            raise ValueError(f"Session {session_id} not found")

        event_log = session_manager.get_event_log(session_id)
        produced_events: list[Event] = []

        # 发射 Agent 启动事件
        start_event = Event(
            id=f"agent-start-{agent_name}-{datetime.now().isoformat()}",
            type="agent_start",
            agent=agent_name,
            content=f"Agent {agent_name} started",
            metadata={"phase": state.current_phase, "sprint": state.current_sprint},
        )
        event_log.emit(start_event)
        produced_events.append(start_event)

        # 构建上下文
        context = self.context_engine.build(
            event_log=event_log,
            session_state=state,
            system_prompt=system_prompt,
        )

        turn = 0
        while turn < self.max_turns:
            turn += 1
            try:
                response = self.client.messages.create(
                    model=self.model,
                    system=system_prompt,
                    messages=context,
                    tools=tools or [],
                    max_tokens=4096,
                )
                # 需要自行循环工具调用
                # ... (由具体 Agent 子类处理)
                break
            except Exception as e:
                error_event = Event(
                    id=f"error-{agent_name}-{turn}",
                    type="error",
                    agent=agent_name,
                    content=str(e),
                    metadata={"turn": turn},
                )
                event_log.emit(error_event)
                produced_events.append(error_event)
                if turn >= 3:
                    break  # 连续3次错误则停止

        # 发射完成事件
        end_event = Event(
            id=f"agent-end-{agent_name}-{datetime.now().isoformat()}",
            type="agent_end",
            agent=agent_name,
            content=f"Agent {agent_name} completed ({turn} turns)",
            metadata={"turns": turn},
        )
        event_log.emit(end_event)
        produced_events.append(end_event)

        return produced_events
