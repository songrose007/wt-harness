"""Planner Agent 测试。"""

import tempfile
from pathlib import Path

import pytest

from wtah.agents import AgentInput, PlannerAgent
from wtah.session import SessionManager


@pytest.fixture
def session_mgr():
    d = tempfile.mkdtemp()
    yield SessionManager(Path(d))
    import shutil
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def planner():
    return PlannerAgent()


class TestPlannerAgent:
    def test_run_creates_checklist(self, planner, session_mgr):
        session_mgr.create("s1", "p1")
        input_data = AgentInput(
            session_id="s1", project_id="p1",
            data={
                "water_quality": {"COD": 3000, "BOD": 1200, "NH3-N": 200, "TN": 250, "TP": 10},
                "flow_rate": 200,
                "discharge_standard": "GB 18918 一级A",
            },
        )
        import asyncio
        result = asyncio.run(planner.run(input_data, session_mgr))
        assert result.status == "ok"
        assert result.agent == "planner"
        features = result.structured_data.get("features", [])
        assert len(features) >= 4  # 至少4个功能点

    def test_water_analysis_high_concentration(self, planner):
        analysis = planner._analyze_water_quality_extended({"COD": 5000, "BOD": 2000})
        assert analysis["type"] == "高浓度有机废水"
        assert analysis["difficulty"] == "高"

    def test_water_analysis_low_concentration(self, planner):
        analysis = planner._analyze_water_quality_extended({"COD": 150, "BOD": 60})
        assert analysis["type"] == "低浓度污水"
        assert analysis["difficulty"] == "低"

    def test_water_analysis_bad_biodegradability(self, planner):
        analysis = planner._analyze_water_quality_extended({"COD": 1000, "BOD": 150})
        assert analysis["biodegradability"] == "较差（需预处理提高可生化性）"

    def test_build_checklist(self, planner):
        routes = [{
            "name": "A²/O+MBR",
            "stages": ["格栅", "调节池", "A²/O", "MBR", "消毒"],
            "score": 88,
            "rationale": "COD浓度适中",
        }]
        features = planner._build_checklist(500, {"COD": 500}, routes)
        assert len(features) >= 4
        assert any(f.id == "step1-process-selection" for f in features)
        assert any(f.id == "step2-structure-calc" for f in features)
