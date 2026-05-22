"""成本估算引擎集成 — CAPEX + OPEX。"""

from typing import Any


class CostEngineBridge:
    """成本估算。结合设备投资和运行费用。"""

    def estimate(
        self,
        flow_rate: float,  # m³/d
        equipment_capex: float,
        process_type: str = "",
    ) -> dict[str, Any]:
        """估算项目总投资和运行成本。

        Args:
            flow_rate: 设计水量 (m³/d)
            equipment_capex: 设备投资 (万元)
            process_type: 工艺类型
        """
        # 土建费估算（按池容和结构复杂度）
        civil_factor = self._civil_factor(process_type)
        civil_cost = equipment_capex * civil_factor

        # 设计及技术服务费
        design_rate = 0.05
        design_cost = (equipment_capex + civil_cost) * design_rate

        # 调试费
        commissioning_rate = 0.03
        commissioning_cost = (equipment_capex + civil_cost) * commissioning_rate

        # 总投资 (CAPEX)
        total_capex = equipment_capex + civil_cost + design_cost + commissioning_cost

        # 运行成本 (OPEX)
        power_cost = self._estimate_power_cost(flow_rate, process_type)
        chemical_cost = flow_rate * 0.15 * 365  # 药剂费约0.15元/m³
        labor_cost = 80000 * 3  # 3人 × 8万/年
        maintenance = total_capex * 0.02  # 年维护费=总投资的2%

        annual_opex = power_cost + chemical_cost + labor_cost + maintenance
        unit_opex = annual_opex / (flow_rate * 365)  # 元/m³

        return {
            "capex_breakdown_cny": {
                "equipment": round(equipment_capex),
                "civil_construction": round(civil_cost),
                "design_technical": round(design_cost),
                "commissioning": round(commissioning_cost),
                "total_capex": round(total_capex),
            },
            "opex_annual_cny": {
                "power": round(power_cost),
                "chemical": round(chemical_cost),
                "labor": round(labor_cost),
                "maintenance": round(maintenance),
                "total_opex": round(annual_opex),
            },
            "unit_treatment_cost_cny_per_m3": round(unit_opex, 2),
            "note": "价格为估算基准，±15%浮动范围。实际价格以采购时报价为准。",
        }

    def _civil_factor(self, process_type: str) -> float:
        factors = {
            "UASB": 0.8,
            "A2O": 1.2,
            "MBR": 0.7,
            "SBR": 0.9,
            "default": 1.0,
        }
        return factors.get(process_type, factors["default"])

    def _estimate_power_cost(self, Q: float, process_type: str) -> float:
        # 吨水电耗估算 (kWh/m³)
        power_per_m3 = {
            "MBR": 0.8,
            "A2O": 0.4,
            "UASB": 0.3,
            "SBR": 0.5,
            "default": 0.5,
        }
        unit_power = power_per_m3.get(process_type, power_per_m3["default"])
        electricity_price = 0.8  # 元/kWh
        return Q * unit_power * 365 * electricity_price
