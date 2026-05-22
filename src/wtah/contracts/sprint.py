"""Sprint Contract — Harness Design 协商机制。

from Harness Design: Generator 和 Evaluator 在每次 sprint 前
协商"冲刺合约"，明确该轮工作的"完成"定义。
"""

from datetime import datetime, timezone

from pydantic import BaseModel, Field


class SprintContract(BaseModel):
    """一轮 Sprint 的工作协定。"""

    sprint_number: int
    feature_id: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    # Generator 提出
    proposed_by: str = "generator"
    what_to_build: str = ""  # 要构建什么
    how_to_verify: list[str] = Field(default_factory=list)  # 如何验证

    # Evaluator 审查
    reviewed_by: str = ""
    review_passed: bool = False
    review_comments: str = ""

    # 执行结果
    build_completed: bool = False
    validation_passed: bool = False
    validation_details: str = ""

    def propose(self, feature_id: str, what: str, verify: list[str]) -> None:
        self.feature_id = feature_id
        self.what_to_build = what
        self.how_to_verify = verify

    def review(self, evaluator_name: str, passed: bool, comments: str) -> None:
        self.reviewed_by = evaluator_name
        self.review_passed = passed
        self.review_comments = comments

    def complete(self, validation_passed: bool, details: str) -> None:
        self.build_completed = True
        self.validation_passed = validation_passed
        self.validation_details = details

    def is_ready(self) -> bool:
        """合约是否已协商完成，可以开始构建。"""
        return bool(self.what_to_build and self.review_passed)

    def is_done(self) -> bool:
        """构建和验证是否都已完成。"""
        return self.build_completed and self.validation_passed
