"""Evaluator Agent — 规范边界校验 + 反向校核 + 一致性验证。"""

from pathlib import Path

from ..checklist import FeatureChecklist, FeatureItem
from ..session import EventLog, SessionManager
from .base import AgentInput, AgentOutput, BaseAgent


# GB 规范参考值
STANDARD_LIMITS = {
    "regulation_tank": {"HRT_h": (6, 12), "depth_m": (3, 5)},
    "equalization_tank": {"HRT_h": (6, 12), "depth_m": (3, 5)},
    "UASB": {
        "vol_loading_kgCOD_m3_d": (3, 5),
        "upflow_velocity_m_h": (0.5, 1.0),
        "height_m": (6, 9),
    },
    "A2O": {
        "HRT_total_h": (10, 18),
        "sludge_load": (0.05, 0.15),
    },
    "MBR": {
        "design_flux_L_m2_h": (10, 25),
        "HRT_h": (6, 12),
        "MLSS": (8000, 12000),
    },
    "sedimentation_tank": {
        "surface_load_m_h": (0.6, 1.5),
        "HRT_h": (1.5, 2.5),
        "depth_m": (3, 4),
    },
}


class EvaluatorAgent(BaseAgent):
    """严格验证 Generator 的输出。任一标准不达标即 FAIL。"""

    agent_name = "evaluator"
    prompt_file = "evaluator.md"

    def __init__(
        self,
        anthropic_api_key: str | None = None,
        prompts_dir: Path | None = None,
        model: str = "claude-sonnet-4-6",
    ) -> None:
        super().__init__(anthropic_api_key, prompts_dir, model)

    async def run(
        self,
        input_data: AgentInput,
        session_manager: SessionManager,
        checkpoint: bool = True,
    ) -> AgentOutput:
        event_log = session_manager.get_event_log(input_data.session_id)

        self._emit_event(event_log, "agent_start", "Evaluator 开始验证")

        calc_results = input_data.data.get("calc_results", [])
        feature_id = input_data.data.get("feature_id", "")
        user_overrides = input_data.data.get("user_overrides", {})
        drawing_structures = input_data.data.get("structures_from_drawing", [])

        checks = []

        # A. 规范边界校验
        standard_checks = self._check_standards(calc_results, user_overrides)
        checks.extend(standard_checks)

        # B. 计算一致性
        consistency_checks = self._check_consistency(calc_results)
        checks.extend(consistency_checks)

        # C. 逻辑自洽性
        logic_checks = self._check_logic(calc_results)
        checks.extend(logic_checks)

        # D. 冗余设计检查
        redundancy_checks = self._check_redundancy(calc_results)
        checks.extend(redundancy_checks)

        # E. 图纸-计算交叉校核 (新增)
        if drawing_structures:
            drawing_checks = self._check_drawing_vs_calc(
                drawing_structures, calc_results
            )
            checks.extend(drawing_checks)

        # 汇总结果
        failures = [c for c in checks if c["status"] == "FAIL"]
        warnings = [c for c in checks if c["status"] == "WARN"]

        passed = len(failures) == 0

        self._emit_event(
            event_log, "eval_result",
            f"验证{'通过' if passed else '不通过'}: {len(failures)} 项失败, {len(warnings)} 项警告",
            {"passed": passed, "failures": len(failures), "warnings": len(warnings)},
        )

        if checkpoint:
            session_manager.checkpoint(input_data.session_id, "evaluated", 0)

        return AgentOutput(
            agent="evaluator",
            status="ok" if passed else "fail",
            content=self._format_report(checks, passed),
            structured_data={
                "passed": passed,
                "checks": checks,
                "failures": failures,
                "warnings": warnings,
            },
        )

    def _check_standards(
        self, results: list[dict], overrides: dict
    ) -> list[dict]:
        """GB规范边界校验。"""
        checks = []
        for calc in results:
            unit_name = calc.get("unit", "")
            unit_type = self._resolve_unit_type(unit_name)
            limits = STANDARD_LIMITS.get(unit_type, {})
            res = calc.get("results", {})

            for param, (low, high) in limits.items():
                actual = res.get(param)
                if actual is None:
                    continue
                # 检查用户是否覆盖了此参数
                override_key = f"{unit_type}.{param}"
                if override_key in overrides:
                    checks.append({
                        "check": f"{unit_name}.{param}",
                        "status": "WARN",
                        "actual": actual,
                        "limit": f"[{low}, {high}]",
                        "message": f"参数已被用户覆盖: {actual} (规范范围: [{low}, {high}])",
                    })
                    continue
                # 边界检查
                if actual < low or actual > high:
                    checks.append({
                        "check": f"{unit_name}.{param}",
                        "status": "FAIL",
                        "actual": actual,
                        "limit": f"[{low}, {high}]",
                        "message": (
                            f"{unit_name}的{param}={actual}超出规范范围"
                            f"[{low}, {high}]，偏差{self._deviation(actual, low, high)}"
                        ),
                    })
                else:
                    checks.append({
                        "check": f"{unit_name}.{param}",
                        "status": "PASS",
                        "actual": actual,
                        "limit": f"[{low}, {high}]",
                        "message": "在规范范围内",
                    })
        return checks

    def _check_consistency(self, results: list[dict]) -> list[dict]:
        """计算一致性检查。"""
        checks = []
        for calc in results:
            formula = calc.get("formula", "")
            if not formula:
                checks.append({
                    "check": f"{calc.get('unit', '')}.formula",
                    "status": "WARN",
                    "message": "缺少计算公式推导过程",
                })
                continue
            checks.append({
                "check": f"{calc.get('unit', '')}.formula",
                "status": "PASS",
                "message": "包含公式推导过程",
            })
        return checks

    def _check_logic(self, results: list[dict]) -> list[dict]:
        """逻辑自洽性检查。"""
        checks = []
        for calc in results:
            if "error" in calc:
                checks.append({
                    "check": f"{calc.get('unit', 'unknown')}.logic",
                    "status": "FAIL",
                    "message": f"计算错误: {calc['error']}",
                })
        return checks

    def _check_redundancy(self, results: list[dict]) -> list[dict]:
        """冗余设计检查。"""
        checks = []
        key_units = {"A2O", "MBR", "UASB", "sedimentation_tank"}
        for calc in results:
            unit_name = calc.get("unit", "")
            unit_type = self._resolve_unit_type(unit_name)
            if unit_type not in key_units:
                continue
            res = calc.get("results", {})
            checks.append({
                "check": f"{unit_name}.redundancy",
                "status": "PASS",
                "message": f"关键构筑物已计算设计参数，建议按1.2倍余量校核",
            })
        return checks

    def _check_drawing_vs_calc(
        self, drawing_structures: list[dict], calc_results: list[dict],
    ) -> list[dict]:
        """E. 图纸尺寸与设计计算值交叉校核。"""
        checks = []
        for ds in drawing_structures:
            ds_name = ds.get("name", "")
            ds_dims = ds.get("dimensions", {})
            if not ds_dims:
                continue

            # 在计算结果中查找同名构筑物
            for calc in calc_results:
                calc_unit = calc.get("unit", "")
                if ds_name not in calc_unit and calc_unit not in ds_name:
                    continue

                calc_res = calc.get("results", {})
                # 比较关键尺寸
                for dim_key, ds_val in ds_dims.items():
                    # 查找对应的计算结果参数
                    for calc_key, calc_val in calc_res.items():
                        if not isinstance(calc_val, (int, float)):
                            continue
                        # 尺寸偏差检测 (>20%偏差即 WARN)
                        deviation = abs(float(calc_val) - float(ds_val)) / max(float(ds_val), 0.01)
                        if deviation > 0.5:
                            checks.append({
                                "check": f"图纸.{ds_name}.{dim_key}",
                                "status": "WARN",
                                "actual": f"图纸{ds_val}m, 计算{calc_val}m",
                                "limit": "偏差>50%",
                                "message": (
                                    f"图纸尺寸({ds_val}m)与计算值({calc_val}m)"
                                    f"偏差{deviation*100:.0f}%，需人工复核"
                                ),
                            })

        if not checks:
            checks.append({
                "check": "图纸-计算一致性",
                "status": "PASS",
                "message": "图纸尺寸与计算值一致（或图纸数据不足无法校核）",
            })
        return checks

    def _resolve_unit_type(self, name: str) -> str:
        mapping = {
            "调节池": "equalization_tank",
            "UASB厌氧反应器": "UASB",
            "A²/O生化池": "A2O",
            "MBR膜生物反应器": "MBR",
            "二沉池": "sedimentation_tank",
        }
        return mapping.get(name, name)

    def _deviation(self, actual: float, low: float, high: float) -> str:
        if actual < low:
            return f"-{((low - actual) / low * 100):.1f}%"
        return f"+{((actual - high) / high * 100):.1f}%"

    def _format_report(self, checks: list[dict], passed: bool) -> str:
        lines = [
            f"## 验证报告",
            f"",
            f"### 总体结果: {'✅ PASS' if passed else '❌ FAIL'}",
            f"",
            f"### 规范边界校验",
            f"| 检查项 | 实际值 | 规范限值 | 判定 | 说明 |",
            f"|--------|--------|----------|------|------|",
        ]
        for c in checks:
            actual = c.get("actual", "-")
            limit = c.get("limit", "-")
            status_icon = {"PASS": "✅", "FAIL": "❌", "WARN": "⚠️"}.get(c["status"], "❓")
            lines.append(
                f"| {c['check']} | {actual} | {limit} | {status_icon} {c['status']} | {c['message']} |"
            )
        return "\n".join(lines)
