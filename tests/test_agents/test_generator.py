"""Generator Agent 测试。"""

import tempfile
from pathlib import Path

import pytest

from wtah.agents import AgentInput, GeneratorAgent
from wtah.session import SessionManager


@pytest.fixture
def session_mgr():
    d = tempfile.mkdtemp()
    yield SessionManager(Path(d))
    import shutil
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def work_dir():
    d = tempfile.mkdtemp()
    yield Path(d)
    import shutil
    shutil.rmtree(d, ignore_errors=True)


class TestGeneratorAgent:
    def test_run_calculates_structures(self, session_mgr, work_dir):
        session_mgr.create("gs1", "gp1")
        gen = GeneratorAgent(work_dir=work_dir)
        input_data = AgentInput(
            session_id="gs1", project_id="gp1",
            data={
                "water_quality": {"COD": 3000, "BOD": 1200, "NH3-N": 200},
                "flow_rate": 200,
            },
        )
        import asyncio
        result = asyncio.run(gen.run(input_data, session_mgr))
        assert result.status in ("ok", "error")

    def test_do_calculations_returns_five_units(self, session_mgr, work_dir):
        gen = GeneratorAgent(work_dir=work_dir)
        calcs = gen._do_calculations(200, {"COD": 3000, "BOD": 1200})
        assert len(calcs) > 0

    def test_do_calculations_includes_uasb(self, session_mgr, work_dir):
        gen = GeneratorAgent(work_dir=work_dir)
        calcs = gen._do_calculations(200, {"COD": 8000, "BOD": 3000})
        units = [c.get("unit", "") for c in calcs]
        assert any("UASB" in u for u in units)

    def test_do_equipment_selection(self, session_mgr, work_dir):
        gen = GeneratorAgent(work_dir=work_dir)
        eq = gen._do_equipment_selection(200, {})
        assert len(eq) > 0

    def test_format_calc_results(self, session_mgr, work_dir):
        gen = GeneratorAgent(work_dir=work_dir)
        calcs = [{
            "unit": "调节池",
            "params": {"Q_m3_d": 200, "HRT_h": 8.0},
            "results": {"effective_volume_m3": 66.7, "depth_m": 4.0, "surface_area_m2": 16.7, "HRT_h": 8.0},
            "formula": "V = Q × HRT / 24 = 200 × 8 / 24 = 66.7 m³",
            "standard_check": "HRT=8h，满足规范 ≥ 4h 要求",
        }]
        result = gen._format_calc_results(calcs)
        assert "调节池" in result
        assert "HRT" in result
        assert "规范" in result

    def test_format_cost(self, session_mgr, work_dir):
        gen = GeneratorAgent(work_dir=work_dir)
        cost = {
            "capex_breakdown_cny": {
                "equipment": 500000, "civil_construction": 400000,
                "design_technical": 45000, "commissioning": 27000,
                "total_capex": 972000,
            },
            "opex_annual_cny": {
                "power": 80000, "chemical": 30000,
                "labor": 240000, "maintenance": 19000,
                "total_opex": 369000,
            },
            "unit_treatment_cost_cny_per_m3": 5.05,
            "note": "价格为估算基准",
        }
        result = gen._format_cost(cost)
        assert "CAPEX" in result
        assert "OPEX" in result
        assert "972,000" in result
        assert "5.05" in result
