"""Reviewer Agent 测试。"""

import tempfile
from pathlib import Path

import pytest

from wtah.agents import AgentInput, ReviewerAgent
from wtah.session import SessionManager


@pytest.fixture
def session_mgr():
    d = tempfile.mkdtemp()
    yield SessionManager(Path(d))
    import shutil
    shutil.rmtree(d, ignore_errors=True)


class TestReviewerAgent:
    def test_run_with_complete_data(self, session_mgr):
        session_mgr.create("rs1", "rp1")
        reviewer = ReviewerAgent()
        input_data = AgentInput(
            session_id="rs1", project_id="rp1",
            data={
                "routes": [{"name": "A²/O+MBR", "stages": ["A²/O", "MBR"], "score": 88}],
                "calc_results": [{"unit": "UASB", "results": {"volume": 500}}],
                "equipment": [{"unit_type": "pump", "recommended": {"model": "WQ50"}}],
                "cost": {"unit_treatment_cost_cny_per_m3": 5.0},
            },
        )
        import asyncio
        result = asyncio.run(reviewer.run(input_data, session_mgr))
        assert result.status in ("ok", "needs_revision")

    def test_run_with_incomplete_data(self, session_mgr):
        session_mgr.create("rs2", "rp2")
        reviewer = ReviewerAgent()
        input_data = AgentInput(session_id="rs2", project_id="rp2", data={})
        import asyncio
        result = asyncio.run(reviewer.run(input_data, session_mgr))
        assert result.status == "needs_revision"

    def test_review_process(self):
        reviewer = ReviewerAgent()
        result = reviewer._review_process({"routes": []})
        assert result["score"] == 70

    def test_review_cost(self):
        reviewer = ReviewerAgent()
        cost_data = {"unit_treatment_cost_cny_per_m3": 10.0}
        result = reviewer._review_cost({"cost": cost_data})
        assert result["score"] == 80
        assert len(result["recommendations"]) > 0

    def test_review_completeness_pass(self):
        reviewer = ReviewerAgent()
        data = {
            "calc_results": [{"unit": "UASB", "results": {"volume": 500}}],
            "equipment": [{"unit_type": "pump"}],
            "cost": {"unit_treatment_cost_cny_per_m3": 5.0},
        }
        result = reviewer._review_completeness(data)
        assert result["score"] == 100
        assert result["priority"] == "LOW"

    def test_review_completeness_fail(self):
        reviewer = ReviewerAgent()
        result = reviewer._review_completeness({})
        assert result["score"] == 40
        assert result["priority"] == "HIGH"

    def test_format_review_report(self):
        reviewer = ReviewerAgent()
        reviews = [
            {"category": "工艺合理性", "score": 85, "priority": "LOW",
             "findings": ["合格"], "recommendations": []},
            {"category": "方案完整性", "score": 40, "priority": "HIGH",
             "findings": ["缺少设备清单"], "recommendations": ["补充"]},
        ]
        result = reviewer._format_review_report(reviews, 70.0, False)
        assert "有条件通过" in result
        assert "70/100" in result
