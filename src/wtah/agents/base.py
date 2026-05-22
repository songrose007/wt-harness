"""智能体基类。统一接口，所有 Agent 继承此类。"""

from pathlib import Path
from typing import Any

from anthropic import Anthropic
from pydantic import BaseModel, Field

from ..session import Event, EventLog, SessionManager


class AgentInput(BaseModel):
    """Agent 的标准化输入。"""
    session_id: str
    project_id: str
    data: dict[str, Any] = Field(default_factory=dict)  # 项目水质、水量等


class AgentOutput(BaseModel):
    """Agent 的标准化输出。"""
    agent: str
    status: str  # "ok", "error", "needs_human"
    content: str
    structured_data: dict[str, Any] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)


class BaseAgent:
    """智能体基类。

    每个 Agent 有：
    - 系统提示词（从 prompts/ 目录加载）
    - 工具集
    - 运行方法
    """

    agent_name: str = "base"
    prompt_file: str = ""

    def __init__(
        self,
        anthropic_api_key: str | None = None,
        prompts_dir: Path | None = None,
        model: str = "claude-sonnet-4-6",
    ) -> None:
        self.client = Anthropic(api_key=anthropic_api_key)
        self.model = model
        self._prompts_dir = prompts_dir or Path(__file__).parent / "prompts"
        self._system_prompt: str | None = None

    @property
    def system_prompt(self) -> str:
        if self._system_prompt is None:
            prompt_path = self._prompts_dir / self.prompt_file
            if prompt_path.exists():
                self._system_prompt = prompt_path.read_text(encoding="utf-8")
            else:
                self._system_prompt = f"You are the {self.agent_name} agent."
        return self._system_prompt

    async def run(
        self,
        input_data: AgentInput,
        session_manager: SessionManager,
        checkpoint: bool = True,
    ) -> AgentOutput:
        """子类实现具体的 Agent 逻辑。"""
        raise NotImplementedError

    def _emit_event(
        self,
        event_log: EventLog,
        event_type: str,
        content: str,
        metadata: dict | None = None,
    ) -> Event:
        event = Event(
            id=f"{self.agent_name}-{event_type}-{len(content)}",
            type=event_type,
            agent=self.agent_name,
            content=content,
            metadata=metadata or {},
        )
        event_log.emit(event)
        return event
