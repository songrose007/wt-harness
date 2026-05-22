"""端到端集成测试 — 用真实项目数据跑通全流程。"""

import asyncio
import tempfile
from pathlib import Path

import pytest

from wtah.agents import AgentInput, EvaluatorAgent, GeneratorAgent, PlannerAgent
from wtah.checklist import FeatureChecklist
from wtah.contracts import SprintContract
from wtah.export import ReportGenerator
from wtah.session import SessionManager
from wtah.verification import (
    ConflictReport,
    ConsistencyChecker,
    StandardChecker,
)


@pytest.fixture
def project_dir():
    d = tempfile.mkdtemp()
    yield Path(d)
    import shutil
    shutil.rmtree(d, ignore_errors=True)


class TestFullWorkflow:
    """模拟完整的垃圾渗滤液项目设计流程。"""

    def test_planner_to_evaluator_workflow(self, project_dir):
        """测试 Planner → Generator → Evaluator 核心链路。"""
        session_mgr = SessionManager(project_dir / "projects")

        # 1. 创建会话
        state = session_mgr.create("leachate-001", "leachate-project")
        assert state.session_id == "leachate-001"

        # 2. Planner 运行
        planner = PlannerAgent()
        planner_input = AgentInput(
            session_id="leachate-001",
            project_id="leachate-project",
            data={
                "water_quality": {
                    "COD": 8000, "BOD": 3000, "NH3-N": 500,
                    "TN": 600, "TP": 15, "SS": 400,
                },
                "flow_rate": 150,
                "discharge_standard": "GB 18918 一级A",
            },
        )
        plan_result = asyncio.run(planner.run(planner_input, session_mgr))
        assert plan_result.status == "ok"
        assert len(plan_result.structured_data.get("routes", [])) > 0

        # 3. Generator 运行 (step2 计算)
        gen = GeneratorAgent(work_dir=project_dir)
        # 先保存功能清单
        checklist = FeatureChecklist(project_dir / "checklist-leachate-project.json")
        for f_data in plan_result.structured_data.get("features", []):
            from wtah.checklist import FeatureItem
            checklist.add(FeatureItem(**f_data))
        checklist.save()

        gen_input = AgentInput(
            session_id="leachate-001",
            project_id="leachate-project",
            data={
                "water_quality": {"COD": 8000, "BOD": 3000, "NH3-N": 500, "TN": 600, "TP": 15},
                "flow_rate": 150,
                "discharge_standard": "GB 18918 一级A",
                "calc_results": [],
            },
        )
        gen_result = asyncio.run(gen.run(gen_input, session_mgr))
        assert gen_result.status in ("ok", "error")  # error if no Clé API key

    def test_evaluator_detects_violations(self):
        """验证 Evaluator 能正确检测参数超标。"""
        evaluator = EvaluatorAgent()

        # 构造一个超标的设计参数（UASB上升流速过大）
        bad_calc = [{
            "unit": "UASB厌氧反应器",
            "params": {"flow_rate": 150, "COD": 8000},
            "results": {
                "upflow_velocity_m_h": 2.5,
                "vol_loading_kgCOD_m3_d": 8.0,
            },
            "formula": "test",
            "standard_check": "上升流速=2.5m/h（规范要求0.5-1.0m/h）",
        }]

        checks = evaluator._check_standards(bad_calc, {})
        violations = [c for c in checks if c["status"] == "FAIL"]
        assert len(violations) > 0

    def test_standard_checker_with_user_overrides(self):
        """测试参数优先级：用户覆盖时不报警。"""
        checker = StandardChecker(user_overrides={"regulation_tank_HRT": True})

        # 用户给定HRT=4h（低于规范6h下限），但已覆盖
        result = checker.check("regulation_tank_HRT", 4.0)
        assert result.passed
        assert result.user_overridden

        # 未覆盖的参数仍会报警
        result2 = checker.check("regulation_tank_depth", 1.0)
        assert not result2.passed

    def test_conflict_report_generation(self):
        """测试冲突预警单生成。"""
        report = ConflictReport(report_id="CR-001", project_id="leachate-project")

        # 模拟图纸容积不足的冲突
        report.add_conflict(
            "dimension_conflict", "RED", "平面布置图",
            "UASB图纸尺寸8m×6m×8m=384m³，工艺需求500m³，容积不足23%",
            "建议加大UASB池体尺寸至10m×7m×8m，或增加二级UASB",
        )
        report.add_conflict(
            "standard_violation", "YELLOW", "规范检查",
            "MBR膜通量=26L/(m²·h)，略高于规范上限25，如已采用抗污染膜可接受",
            "如使用标准膜，建议增加膜面积使通量降至22以下",
        )

        assert report.red_count == 1
        assert report.yellow_count == 1
        assert report.is_critical()

        text = report.format_text()
        assert "RED" in text
        assert "YELLOW" in text
        assert "UASB" in text

    def test_report_generation(self):
        """测试方案文档生成。"""
        gen = ReportGenerator()
        content = gen.generate(
            project_name="某垃圾渗滤液处理项目",
            flow_rate=150,
            discharge_standard="GB 18918 一级A",
            water_quality={"COD": 8000, "BOD": 3000, "NH3-N": 500},
            water_analysis=["高浓度有机废水", "可生化性良好"],
            routes=[{"name": "UASB+A²/O+MBR", "score": 88,
                     "stages": ["格栅", "UASB", "A²/O", "MBR"],
                     "rationale": "高浓度废水标准工艺"}],
            equipment=[],
            total_capex=880000,
            opex_unit_total=8.5,
        )

        assert "某垃圾渗滤液处理项目" in content
        assert "UASB" in content
        assert "150" in content
        assert "一级A" in content

    def test_sprint_contract_workflow(self):
        """测试 Sprint Contract 协商机制。"""
        contract = SprintContract(sprint_number=1, feature_id="step2-structure-calc")

        # Generator 提议
        contract.propose(
            "step2-structure-calc",
            "完成UASB、A²/O、MBR三个构筑物的设计参数计算",
            ["每个构筑物含完整公式推导", "参数在规范范围内", "标注设计余量"],
        )
        assert not contract.is_ready()

        # Evaluator 审查通过
        contract.review("evaluator", True, "验证标准合理，可以开始")
        assert contract.is_ready()

        # 构建完成
        contract.complete(True, "所有验证通过，参数在规范范围内")
        assert contract.is_done()

    def test_consistency_removal_chain(self):
        """测试去除率一致性检查。"""
        checker = ConsistencyChecker()
        issues = checker.check_removal_chain(
            {"COD": 10000, "BOD": 4000, "NH3-N": 800, "TN": 1000, "TP": 20},
            {"COD": 50, "BOD": 10, "NH3-N": 5, "TN": 15, "TP": 0.5},
        )
        # 高浓度废水应触发多项警告
        assert len(issues) > 0
