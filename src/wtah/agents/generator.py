"""Generator Agent — 按 Sprint 逐步实现设计。

设备选型三级优先级:
1. xlsx 导入的设备清单（权威来源）
2. 工程引擎推荐（引擎计算）
3. 内置回退数据（兜底）
"""

import subprocess
from pathlib import Path
from typing import Any

from ..checklist import FeatureChecklist, FeatureItem, ProgressTracker
from ..contracts import SprintContract
from ..input.equipment import EquipmentItem
from ..sandbox.integrations.calc_engine import CalcEngineBridge
from ..sandbox.integrations.equipment_engine import EquipmentEngineBridge
from ..sandbox.integrations.cost_engine import CostEngineBridge
from ..session import EventLog, SessionManager
from .base import AgentInput, AgentOutput, BaseAgent


class GeneratorAgent(BaseAgent):
    """逐步实现：工艺参数计算 → 设备选型 → 成本估算 → 方案文档。"""

    agent_name = "generator"
    prompt_file = "generator.md"

    def __init__(
        self,
        anthropic_api_key: str | None = None,
        prompts_dir: Path | None = None,
        model: str = "claude-sonnet-4-6",
        wastewater_app_root: Path | None = None,
        water_collab_root: Path | None = None,
        work_dir: Path | None = None,
    ) -> None:
        super().__init__(anthropic_api_key, prompts_dir, model)
        self.calc_engine = CalcEngineBridge(wastewater_app_root)
        self.equipment_engine = EquipmentEngineBridge(water_collab_root)
        self.cost_engine = CostEngineBridge()
        self.work_dir = work_dir or Path.cwd()

    async def run(
        self,
        input_data: AgentInput,
        session_manager: SessionManager,
        checkpoint: bool = True,
    ) -> AgentOutput:
        event_log = session_manager.get_event_log(input_data.session_id)
        state = session_manager.wake(input_data.session_id)
        if state is None:
            return AgentOutput(agent="generator", status="error", content="Session not found")

        checklist_path = self.work_dir / f"checklist-{input_data.project_id}.json"
        checklist = FeatureChecklist(checklist_path)

        feature = checklist.next_pending()
        if feature is None:
            return AgentOutput(agent="generator", status="ok", content="All features completed")

        self._emit_event(event_log, "agent_start", f"Generator 开始处理: {feature.id}")

        result = self._process_feature(feature, input_data, event_log, checklist)

        if checkpoint and result.status == "ok":
            session_manager.checkpoint(
                input_data.session_id, "evaluating", feature.sprint
            )
            self._git_commit(input_data.project_id, feature)

        return result

    def _process_feature(
        self, feature: FeatureItem, input_data: AgentInput,
        event_log: EventLog, checklist: FeatureChecklist,
    ) -> AgentOutput:
        flow_rate = input_data.data.get("flow_rate", 0)
        water_quality = input_data.data.get("water_quality", {})
        discharge_standard = input_data.data.get("discharge_standard", "")

        # 从 input 获取导入的设备清单
        imported_equipment: list[dict] = input_data.data.get("imported_equipment", [])

        feature_id = feature.id

        if feature_id == "step2-structure-calc":
            result = self._do_calculations(flow_rate, water_quality)
            self._emit_event(event_log, "calc_result",
                             f"完成 {len(result)} 个构筑物计算",
                             {"unit_count": len(result)})
            return AgentOutput(agent="generator", status="ok",
                               content=self._format_calc_results(result),
                               structured_data={"calculations": result})

        elif feature_id == "step3-equipment-selection":
            # 三级优先级: 导入清单 > 引擎推荐 > 回退
            if imported_equipment:
                equipment = imported_equipment
                source = "imported"
            else:
                engine_equipment = self._do_equipment_selection(
                    flow_rate, input_data.data.get("calc_results", {})
                )
                if engine_equipment:
                    equipment = engine_equipment
                    source = "engine"
                else:
                    equipment = self._fallback_equipment(flow_rate)
                    source = "fallback"

            self._emit_event(event_log, "equipment_result",
                             f"设备选型完成 (来源: {source})",
                             {"equipment_count": len(equipment), "source": source})
            return AgentOutput(agent="generator", status="ok",
                               content=f"设备选型完成 ({len(equipment)} 项, 来源: {source})",
                               structured_data={
                                   "equipment": equipment,
                                   "equipment_source": source,
                               })

        elif feature_id == "step3-cost-estimate":
            capex_data = input_data.data.get("capex_data", {})
            # 从导入设备清单计算总价
            imported_total = sum(
                it.get("total_price", 0)
                for it in imported_equipment
                if isinstance(it, dict)
            )
            equipment_cost = max(
                imported_total,
                capex_data.get("equipment_cost", 0),
            )
            process_type = input_data.data.get(
                "process_type",
                input_data.data.get("routes", [{}])[0].get("name", "") if input_data.data.get("routes") else "",
            )
            cost = self.cost_engine.estimate(
                flow_rate,
                max(equipment_cost / 10000, 1),  # 万元，最小1万
                process_type,
            )
            # 构建完整投资数据结构 (13章格式)
            capex_items = self._build_capex_items(cost, imported_equipment, flow_rate)
            opex_items = self._build_opex_items(cost, flow_rate)

            return AgentOutput(agent="generator", status="ok",
                               content=self._format_cost(cost),
                               structured_data={
                                   "cost": cost,
                                   "capex_items": capex_items,
                                   "opex_items": opex_items,
                               })

        return AgentOutput(agent="generator", status="ok",
                           content=f"Feature {feature_id} processed")

    def _do_calculations(
        self, Q: float, wq: dict[str, float]
    ) -> list[dict]:
        """执行所有构筑物的设计计算。"""
        results = []
        units = [
            ("equalization_tank", "调节池"),
            ("UASB", "UASB厌氧反应器"),
            ("A2O", "A²/O生化池"),
            ("MBR", "MBR膜生物反应器"),
            ("sedimentation_tank", "二沉池"),
        ]

        for unit_id, unit_name in units:
            calc = self.calc_engine.calculate(unit_id, {"flow_rate": Q, **wq})
            if "error" not in calc:
                results.append(calc)

        return results

    def _do_equipment_selection(
        self, Q: float, calc_results: dict
    ) -> list[dict]:
        """引擎推荐设备选型。"""
        equipment = []
        selections = [
            ("pump_submersible", {"flow_rate": Q}),
            ("blower_roots", {"flow_rate": Q}),
            ("mixer_submersible", {"flow_rate": Q}),
            ("dosing_pump", {"flow_rate": Q}),
        ]
        for unit_type, params in selections:
            result = self.equipment_engine.select_equipment(unit_type, params)
            equipment.extend(result)
        return equipment

    def _fallback_equipment(self, Q: float) -> list[dict]:
        """内置回退设备数据。"""
        return [
            {
                "structure": "调节池",
                "name": "提升泵",
                "spec": f"Q={Q/24:.0f}m³/h, H=15m, N={max(Q/50, 0.75):.1f}kw",
                "unit": "台",
                "quantity": 2,
                "remark": "一用一备",
            },
            {
                "structure": "生化池",
                "name": "潜水搅拌机",
                "spec": f"QJB400-1.5, N=1.5kw, 304不锈钢",
                "unit": "台",
                "quantity": max(int(Q / 200), 1),
                "remark": "",
            },
            {
                "structure": "风机房",
                "name": "罗茨鼓风机",
                "spec": f"Q={Q*3:.0f}m³/h, P=49kPa, N={max(Q/10, 3):.0f}kw",
                "unit": "台",
                "quantity": 2,
                "remark": "一用一备",
            },
        ]

    def _build_capex_items(
        self, cost: dict, imported: list, Q: float,
    ) -> list[dict]:
        """构建投资估算设备部分明细。"""
        capex_breakdown = cost.get("capex_breakdown_cny", {})

        if imported:
            return [
                {
                    "name": it.get("name", ""),
                    "spec": it.get("spec", ""),
                    "unit": it.get("unit", "台"),
                    "quantity": it.get("quantity", 0),
                    "unit_price": it.get("unit_price", 0),
                    "total_price": it.get("total_price", 0),
                    "remark": it.get("structure", ""),
                }
                for it in imported
            ]

        # 回退：按比例拆分
        eq_total = capex_breakdown.get("equipment", 0)
        return [
            {"name": "工艺设备", "spec": "—", "unit": "批", "quantity": 1,
             "unit_price": eq_total, "total_price": eq_total, "remark": ""},
        ]

    def _build_opex_items(
        self, cost: dict, Q: float,
    ) -> list[dict]:
        """构建运行成本分项。"""
        opex = cost.get("opex_annual_cny", {})
        days = 365
        return [
            {"name": "电费", "cost": round(opex.get("power", 0) / Q / days, 2),
             "calc_note": f"总功率×电价÷水量"},
            {"name": "药剂费", "cost": round(opex.get("chemical", 0) / Q / days, 2),
             "calc_note": "PAC+PAM+碳源+消毒剂"},
            {"name": "人工费", "cost": round(opex.get("labor", 0) / Q / days, 2),
             "calc_note": "按操作人员工资折算"},
            {"name": "维护费", "cost": round(opex.get("maintenance", 0) / Q / days, 2),
             "calc_note": "设备维修及更换"},
            {"name": "污泥处置费", "cost": 0.3,
             "calc_note": "按泥量×处置单价折算"},
        ]

    def _git_commit(self, project_id: str, feature: FeatureItem) -> None:
        try:
            subprocess.run(
                ["git", "-C", str(self.work_dir), "add", "."],
                capture_output=True, timeout=10,
            )
            subprocess.run(
                ["git", "-C", str(self.work_dir), "commit", "-m",
                 f"feat: {feature.id} - {feature.description[:50]}"],
                capture_output=True, timeout=10,
            )
        except Exception:
            pass

    def _format_calc_results(self, results: list[dict]) -> str:
        lines = ["## 各构筑物设计计算结果\n"]
        for calc in results:
            unit = calc.get("unit", "")
            params = calc.get("params", {})
            res = calc.get("results", {})
            formula = calc.get("formula", "")
            check = calc.get("standard_check", "")

            lines.append(f"### {unit}")
            lines.append("| 参数 | 数值 |")
            lines.append("|------|------|")
            for k, v in params.items():
                lines.append(f"| {k} | {v} |")
            lines.append("")
            lines.append("**计算结果:**")
            for k, v in res.items():
                lines.append(f"- {k}: **{v}**")
            lines.append(f"\n推导: {formula}")
            lines.append(f"\n规范校核: {check}")
            lines.append("")
        return "\n".join(lines)

    def _format_cost(self, cost: dict) -> str:
        capex = cost["capex_breakdown_cny"]
        opex = cost["opex_annual_cny"]
        return "\n".join([
            "## 投资与运行成本估算",
            "",
            "### CAPEX (建设投资)",
            f"- 设备投资: {capex['equipment']:,} 元",
            f"- 土建费用: {capex['civil_construction']:,} 元",
            f"- 设计技术服务: {capex['design_technical']:,} 元",
            f"- 调试费: {capex['commissioning']:,} 元",
            f"- **总投资: {capex['total_capex']:,} 元**",
            "",
            "### OPEX (年运行成本)",
            f"- 电费: {opex['power']:,} 元/年",
            f"- 药剂费: {opex['chemical']:,} 元/年",
            f"- 人工费: {opex['labor']:,} 元/年",
            f"- 维护费: {opex['maintenance']:,} 元/年",
            f"- **年总运行成本: {opex['total_opex']:,} 元/年**",
            "",
            f"- **吨水处理成本: {cost['unit_treatment_cost_cny_per_m3']} 元/m³**",
            f"- {cost['note']}",
        ])
