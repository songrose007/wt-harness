"""Evaluator Agent 测试。"""

import tempfile
from pathlib import Path

import pytest

from wtah.agents import AgentInput, EvaluatorAgent
from wtah.session import SessionManager


@pytest.fixture
def session_mgr():
    d = tempfile.mkdtemp()
    yield SessionManager(Path(d))
    import shutil
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def evaluator():
    return EvaluatorAgent()


class TestEvaluatorAgent:
    def test_run_with_valid_calcs(self, evaluator, session_mgr):
        session_mgr.create("s1", "p1")
        calc_results = [{
            "unit": "调节池",
            "params": {"flow_rate": 200, "HRT_h": 8.0},
            "results": {"HRT_h": 8.0, "depth_m": 4.0, "effective_volume_m3": 66.7, "surface_area_m2": 16.7},
            "formula": "V = Q × HRT / 24",
            "standard_check": "HRT=8h，满足规范",
        }]
        input_data = AgentInput(
            session_id="s1", project_id="p1",
            data={"calc_results": calc_results, "feature_id": "step2"},
        )
        import asyncio
        result = asyncio.run(evaluator.run(input_data, session_mgr))
        assert result.status in ("ok", "fail")

    def test_standard_check_pass(self, evaluator):
        results = evaluator._check_standards(
            [{"unit": "调节池", "results": {"HRT_h": 8.0, "depth_m": 4.0}}],
            {},
        )
        assert all(c["status"] == "PASS" for c in results)

    def test_standard_check_fail(self, evaluator):
        results = evaluator._check_standards(
            [{"unit": "调节池", "results": {"HRT_h": 2.0, "depth_m": 4.0}}],
            {},
        )
        assert any(c["status"] == "FAIL" and "HRT" in c["check"] for c in results)

    def test_user_override_no_fail(self, evaluator):
        results = evaluator._check_standards(
            [{"unit": "调节池", "results": {"HRT_h": 2.0}}],
            {"equalization_tank.HRT_h": True},
        )
        hr_check = [c for c in results if "HRT" in c["check"]]
        assert hr_check[0]["status"] == "WARN"

    def test_consistency_check_missing_formula(self, evaluator):
        results = evaluator._check_consistency([
            {"unit": "某池", "formula": ""},
        ])
        assert any(c["status"] == "WARN" for c in results)

    def test_format_report(self, evaluator):
        checks = [
            {"check": "test", "actual": 5, "limit": "[1,10]", "status": "PASS",
             "message": "ok"},
        ]
        report = evaluator._format_report(checks, True)
        assert "PASS" in report
        assert "test" in report
