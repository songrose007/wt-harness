"""工程引擎集成测试。"""

from wtah.sandbox.integrations.process_engine import ProcessEngineBridge
from wtah.sandbox.integrations.calc_engine import CalcEngineBridge
from wtah.sandbox.integrations.equipment_engine import EquipmentEngineBridge
from wtah.sandbox.integrations.cost_engine import CostEngineBridge


class TestProcessEngineBridge:
    def test_recommend_high_cod(self):
        bridge = ProcessEngineBridge()
        routes = bridge.recommend_routes(
            {"COD": 8000, "BOD": 3000, "NH3-N": 500, "TN": 600, "TP": 15},
            150, "GB 18918 一级A",
        )
        assert len(routes) >= 2

    def test_recommend_medium_cod(self):
        bridge = ProcessEngineBridge()
        routes = bridge.recommend_routes(
            {"COD": 500, "BOD": 200, "NH3-N": 30, "TN": 40, "TP": 4},
            500, "GB 18918 一级A",
        )
        assert len(routes) > 0

    def test_recommend_low_cod(self):
        bridge = ProcessEngineBridge()
        routes = bridge.recommend_routes(
            {"COD": 150, "BOD": 60}, 200, "GB 18918 一级B",
        )
        assert len(routes) > 0
        assert any("活性污泥" in r.get("name", "") for r in routes)


class TestCalcEngineBridge:
    def test_regulation_tank(self):
        bridge = CalcEngineBridge()
        result = bridge.calculate("equalization_tank", {"flow_rate": 200})
        assert "error" not in result
        assert result["results"]["HRT_h"] == 8.0
        assert "V = Q" in result["formula"]

    def test_uasb(self):
        bridge = CalcEngineBridge()
        result = bridge.calculate("UASB", {"flow_rate": 200, "COD": 5000})
        assert "error" not in result
        assert "UASB" in result["unit"]
        assert result["results"]["upflow_velocity_m_h"] > 0

    def test_a2o(self):
        bridge = CalcEngineBridge()
        result = bridge.calculate("A2O", {"flow_rate": 200, "TN": 40, "TP": 4})
        assert "error" not in result
        assert "A²/O" in result["unit"]
        assert result["results"]["total_volume_m3"] > 0

    def test_mbr(self):
        bridge = CalcEngineBridge()
        result = bridge.calculate("MBR", {"flow_rate": 200})
        assert "error" not in result
        assert result["results"]["membrane_area_m2"] > 0

    def test_sedimentation(self):
        bridge = CalcEngineBridge()
        result = bridge.calculate("sedimentation_tank", {"flow_rate": 200})
        assert "error" not in result
        assert result["results"]["surface_area_m2"] > 0

    def test_unknown_unit(self):
        bridge = CalcEngineBridge()
        result = bridge.calculate("unknown_unit", {"flow_rate": 200})
        assert "error" in result


class TestEquipmentEngineBridge:
    def test_select_pump(self):
        bridge = EquipmentEngineBridge()
        result = bridge.select_equipment("pump_submersible", {"flow_rate": 200})
        assert len(result) > 0

    def test_select_unknown(self):
        bridge = EquipmentEngineBridge()
        result = bridge.select_equipment("nonexistent", {})
        assert len(result) > 0  # returns warning object

    def test_estimate_cost(self):
        bridge = EquipmentEngineBridge()
        equipment = bridge.select_equipment("pump_submersible", {"flow_rate": 200})
        cost = bridge.estimate_cost(equipment)
        assert "total_capex_estimate_cny" in cost
        assert cost["total_capex_estimate_cny"] > 0


class TestCostEngineBridge:
    def test_estimate_full(self):
        bridge = CostEngineBridge()
        result = bridge.estimate(200, 500000, "A2O")
        assert "capex_breakdown_cny" in result
        assert "opex_annual_cny" in result
        assert result["unit_treatment_cost_cny_per_m3"] > 0

    def test_civil_factor_uasb(self):
        bridge = CostEngineBridge()
        assert bridge._civil_factor("UASB") == 0.8

    def test_civil_factor_default(self):
        bridge = CostEngineBridge()
        assert bridge._civil_factor("unknown") == 1.0

    def test_power_cost(self):
        bridge = CostEngineBridge()
        cost = bridge._estimate_power_cost(200, "MBR")
        assert cost > 0
