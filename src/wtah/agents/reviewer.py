"""Reviewer Agent — 全部 Sprint 完成后的整体方案审查。"""

from pathlib import Path

from ..session import EventLog, SessionManager
from .base import AgentInput, AgentOutput, BaseAgent


class ReviewerAgent(BaseAgent):
    """资深工程师视角的最终方案审查。"""

    agent_name = "reviewer"
    prompt_file = "reviewer.md"

    def __init__(
        self,
        anthropic_api_key: str | None = None,
        prompts_dir: Path | None = None,
        model: str = "claude-opus-4-7",
    ) -> None:
        super().__init__(anthropic_api_key, prompts_dir, model)

    async def run(
        self,
        input_data: AgentInput,
        session_manager: SessionManager,
        checkpoint: bool = True,
    ) -> AgentOutput:
        event_log = session_manager.get_event_log(input_data.session_id)

        self._emit_event(event_log, "agent_start", "Reviewer 开始最终方案审查")

        results = input_data.data
        review_items = []

        # 1. 工艺合理性
        process_review = self._review_process(results)
        review_items.append(process_review)

        # 2. 经济性
        cost_review = self._review_cost(results)
        review_items.append(cost_review)

        # 3. 可施工性
        constructability = self._review_constructability(results)
        review_items.append(constructability)

        # 4. 运营维护
        operability = self._review_operability(results)
        review_items.append(operability)

        # 5. 方案完整性
        completeness = self._review_completeness(results)
        review_items.append(completeness)

        # 计算总分
        scores = [item["score"] for item in review_items if "score" in item]
        total_score = sum(scores) / len(scores) if scores else 70

        high_priority = [item for item in review_items if item.get("priority") == "HIGH"]
        passed = len(high_priority) == 0

        self._emit_event(
            event_log, "review_result",
            f"审查完成: 总分{total_score:.0f}/100, {'通过' if passed else '有条件通过'}",
            {"score": total_score, "passed": passed},
        )

        if checkpoint:
            session_manager.checkpoint(input_data.session_id, "done", 0)

        return AgentOutput(
            agent="reviewer",
            status="ok" if passed else "needs_revision",
            content=self._format_review_report(review_items, total_score, passed),
            structured_data={
                "total_score": total_score,
                "passed": passed,
                "reviews": review_items,
            },
        )

    def _review_process(self, results: dict) -> dict:
        routes = results.get("routes", [])
        return {
            "category": "工艺合理性",
            "score": 85 if len(routes) >= 2 else 70,
            "findings": [
                "工艺路线选择有依据" if routes else "需要补充工艺路线比选",
            ],
            "recommendations": [],
            "priority": "LOW",
        }

    def _review_cost(self, results: dict) -> dict:
        cost = results.get("cost", {})
        has_cost = bool(cost)
        unit_cost = (
            cost.get("unit_treatment_cost_cny_per_m3", 0)
            if isinstance(cost, dict) else 0
        )
        return {
            "category": "经济性",
            "score": 80 if has_cost else 60,
            "findings": [
                f"吨水处理成本: {unit_cost} 元/m³" if unit_cost else "需补充成本估算",
            ],
            "recommendations": [
                "建议对比设备国产替代方案以降低成本" if unit_cost > 5 else "",
            ],
            "priority": "MEDIUM",
        }

    def _review_constructability(self, results: dict) -> dict:
        return {
            "category": "可施工性",
            "score": 75,
            "findings": ["需进一步确认场地条件和地质情况"],
            "recommendations": ["建议补充高程布置简图"],
            "priority": "MEDIUM",
        }

    def _review_operability(self, results: dict) -> dict:
        return {
            "category": "运营维护",
            "score": 80,
            "findings": ["主要设备选型合理"],
            "recommendations": [
                "关键设备（风机、水泵）应考虑备用",
                "建议明确冬季低温运行方案",
            ],
            "priority": "MEDIUM",
        }

    def _review_completeness(self, results: dict) -> dict:
        missing = []
        if "calc_results" not in results or not results.get("calc_results"):
            missing.append("设计计算")
        if "equipment" not in results or not results.get("equipment"):
            missing.append("设备清单")
        if "cost" not in results or not results.get("cost"):
            missing.append("投资估算")
        return {
            "category": "方案完整性",
            "score": 100 - len(missing) * 20,
            "findings": (
                ["方案内容完整"] if not missing
                else [f"缺少: {', '.join(missing)}"]
            ),
            "recommendations": [],
            "priority": "HIGH" if missing else "LOW",
        }

    def _format_review_report(
        self, reviews: list[dict], total_score: float, passed: bool
    ) -> str:
        status = "✅ 方案通过，可交付" if passed else "⚠️ 方案有条件通过，需修改后交付"
        lines = [
            "## 最终审查报告",
            "",
            f"### 总体评分: {total_score:.0f}/100",
            f"### 结论: {status}",
            "",
        ]
        for item in reviews:
            priority_icon = {"HIGH": "🔴", "MEDIUM": "🟡", "LOW": "🟢"}.get(
                item.get("priority", "LOW"), "⚪"
            )
            lines.append(f"### {priority_icon} {item['category']} — {item['score']}/100")
            for finding in item.get("findings", []):
                if finding:
                    lines.append(f"- {finding}")
            if item.get("recommendations"):
                lines.append("**建议:**")
                for rec in item["recommendations"]:
                    if rec:
                        lines.append(f"  - {rec}")
            lines.append("")
        return "\n".join(lines)
