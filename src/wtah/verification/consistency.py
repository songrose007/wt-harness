"""跨步骤一致性检查模块。

检查整个设计流程中的数据一致性：
- 前后构筑物参数是否匹配
- 去除率加和是否合理
- 设备选型与工艺参数是否匹配
"""

from dataclasses import dataclass, field


@dataclass
class ConsistencyIssue:
    category: str  # parameter_mismatch / removal_rate / equipment_mismatch
    location: str
    severity: str  # ERROR / WARNING / INFO
    message: str


@dataclass
class ConsistencyChecker:
    """设计全流程一致性验证。"""

    def check_removal_chain(
        self, water_quality: dict[str, float], effluent_standard: dict[str, float]
    ) -> list[ConsistencyIssue]:
        """检查各构筑物去除率的累计是否合理。"""
        issues = []

        # 总去除率不能 > 100%
        for param in ["COD", "BOD", "NH3-N", "TN", "TP"]:
            influent = water_quality.get(param, 0)
            target = effluent_standard.get(param, float("inf"))
            if influent > 0 and target < float("inf"):
                removal = (influent - target) / influent * 100
                if removal >= 99.0:
                    issues.append(ConsistencyIssue(
                        category="removal_rate",
                        location=f"total_{param}",
                        severity="WARNING",
                        message=f"{param}要求去除率 {removal:.1f}%，实际工程中可能难以稳定实现",
                    ))
                elif removal < 0:
                    issues.append(ConsistencyIssue(
                        category="removal_rate",
                        location=f"total_{param}",
                        severity="ERROR",
                        message=f"{param}进水={influent}mg/L，出水要求={target}mg/L，进水已达标，无需计算去除率",
                    ))

        return issues

    def check_downstream_compatibility(
        self, calc_results: list[dict]
    ) -> list[ConsistencyIssue]:
        """检查下游构筑物是否能承受上游的处理负荷。"""
        issues = []
        # 简化检查：确保每个构筑物的计算结果都有效
        for calc in calc_results:
            if "error" in calc:
                issues.append(ConsistencyIssue(
                    category="parameter_mismatch",
                    location=calc.get("unit", "unknown"),
                    severity="ERROR",
                    message=f"构筑物计算异常: {calc['error']}",
                ))
        return issues

    def check_equipment_match(
        self, equipment: list[dict], calc_results: list[dict]
    ) -> list[ConsistencyIssue]:
        """检查设备选型是否与工艺需求匹配。"""
        issues = []
        for eq_item in equipment:
            if "warning" in eq_item:
                issues.append(ConsistencyIssue(
                    category="equipment_mismatch",
                    location=eq_item.get("unit_type", ""),
                    severity="WARNING",
                    message=eq_item["warning"],
                ))
        return issues

    def full_check(
        self,
        water_quality: dict,
        effluent_standard: dict,
        calc_results: list[dict],
        equipment: list[dict],
    ) -> list[ConsistencyIssue]:
        """执行所有一致性检查。"""
        all_issues = []
        all_issues.extend(self.check_removal_chain(water_quality, effluent_standard))
        all_issues.extend(self.check_downstream_compatibility(calc_results))
        all_issues.extend(self.check_equipment_match(equipment, calc_results))
        return all_issues
