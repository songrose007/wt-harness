"""反向校核模块 — 从图纸尺寸反推工艺参数。

from water_collab_copilot: 提取图纸尺寸 → 反算有效容积 →
与工艺计算参数比对 → 发现"画图尺寸满足不了工艺要求"时报警。
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class DrawingDimension:
    """从图纸中提取的构筑物尺寸。"""
    unit_name: str
    length_m: float
    width_m: float
    height_m: float
    confidence: str = "medium"  # high / medium / low


@dataclass
class ReverseCheckResult:
    unit_name: str
    drawing_volume_m3: float
    design_volume_m3: float
    volume_match: bool
    hr_check: str  # 能否满足工艺HRT
    warning_level: str = "OK"  # OK / WARN / RED
    message: str = ""


@dataclass
class ReverseChecker:
    """图纸→工艺反向校核。"""

    drawing_data: list[DrawingDimension] = field(default_factory=list)
    min_confidence: str = "medium"  # 低置信度数据挂起待人工确认

    def check_against_calculation(
        self, calc_results: list[dict]
    ) -> list[ReverseCheckResult]:
        """将图纸尺寸与工艺计算结果逐一比对。"""
        results = []

        for dim in self.drawing_data:
            if dim.confidence == "low" and self.min_confidence != "low":
                results.append(ReverseCheckResult(
                    unit_name=dim.unit_name,
                    drawing_volume_m3=0, design_volume_m3=0,
                    volume_match=False, hr_check="无法判定",
                    warning_level="WARN",
                    message=f"{dim.unit_name}: 图纸标注置信度低，需人工补充确认后重新校核",
                ))
                continue

            drawing_volume = dim.length_m * dim.width_m * dim.height_m

            # 在计算结果中查找对应构筑物
            calc_match = self._find_calc(calc_results, dim.unit_name)
            if calc_match is None:
                results.append(ReverseCheckResult(
                    unit_name=dim.unit_name,
                    drawing_volume_m3=drawing_volume,
                    design_volume_m3=0,
                    volume_match=False, hr_check="无对应工艺计算",
                    warning_level="WARN",
                    message=f"{dim.unit_name}: 图纸中有此构筑物但工艺计算中未找到对应项",
                ))
                continue

            calc_volume = calc_match.get("results", {}).get("effective_volume_m3", 0)
            match = drawing_volume >= calc_volume * 0.9  # 允许10%误差

            if match:
                hr_result = "满足"
                warning = "OK"
            elif drawing_volume >= calc_volume * 0.8:
                hr_result = "基本满足(>80%)"
                warning = "WARN"
            else:
                hr_result = "不满足"
                warning = "RED"

            results.append(ReverseCheckResult(
                unit_name=dim.unit_name,
                drawing_volume_m3=round(drawing_volume, 1),
                design_volume_m3=round(calc_volume, 1),
                volume_match=match,
                hr_check=hr_result,
                warning_level=warning,
                message=(
                    f"{dim.unit_name}: 图纸容积={drawing_volume:.1f}m³，"
                    f"设计需求={calc_volume:.1f}m³，{hr_result}"
                    + (f"，差{(1 - drawing_volume/calc_volume)*100:.0f}%"
                       if not match else "")
                ),
            ))

        return results

    def _find_calc(self, calcs: list[dict], unit_name: str) -> dict | None:
        keywords = {
            "调节池": ["调节池", "regulation", "equalization"],
            "UASB": ["UASB", "厌氧"],
            "A2O": ["A²/O", "A2O", "A²O", "生化池"],
            "MBR": ["MBR", "膜生物"],
            "二沉池": ["二沉池", "沉淀池", "sedimentation"],
        }
        for calc in calcs:
            calc_unit = calc.get("unit", "")
            for keyword in keywords.get(unit_name, [unit_name]):
                if keyword in calc_unit:
                    return calc
        return None
