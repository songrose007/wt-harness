"""设备选型引擎集成 — 桥接 water_collab 设备选型。"""

from pathlib import Path
from typing import Any


class EquipmentEngineBridge:
    """封装对 water_collab 设备选型引擎的调用。"""

    def __init__(self, water_collab_root: Path | None = None) -> None:
        self.wc_root = Path(water_collab_root) if water_collab_root else None
        self._matcher = None
        if self.wc_root and (self.wc_root / "src" / "water_collab").exists():
            self._init_engine()

    def _init_engine(self) -> None:
        import sys
        sys.path.insert(0, str(self.wc_root / "src"))
        try:
            from water_collab.equipment import EquipmentMatcher
            self._matcher = EquipmentMatcher()
        except ImportError:
            pass
        finally:
            sys.path.pop(0)

    def select_equipment(
        self, unit_type: str, design_params: dict[str, float]
    ) -> list[dict[str, Any]]:
        """根据设计参数选择设备型号。"""
        if self._matcher:
            try:
                return self._matcher.match(unit_type, design_params)
            except Exception:
                pass
        return self._fallback_select(unit_type, design_params)

    def _fallback_select(
        self, unit_type: str, params: dict[str, float]
    ) -> list[dict[str, Any]]:
        Q = params.get("flow_rate", 0)
        equipment_db = {
            "pump_submersible": [
                {"model": "WQ50-10-3", "flow_m3_h": 50, "head_m": 10, "power_kw": 3, "price_cny": 4500},
                {"model": "WQ100-15-7.5", "flow_m3_h": 100, "head_m": 15, "power_kw": 7.5, "price_cny": 8500},
                {"model": "WQ200-20-18.5", "flow_m3_h": 200, "head_m": 20, "power_kw": 18.5, "price_cny": 18000},
            ],
            "blower_roots": [
                {"model": "SR50", "flow_m3_min": 5, "pressure_kPa": 49, "power_kw": 7.5, "price_cny": 12000},
                {"model": "SR80", "flow_m3_min": 8, "pressure_kPa": 49, "power_kw": 11, "price_cny": 18000},
                {"model": "SR125", "flow_m3_min": 12, "pressure_kPa": 58.8, "power_kw": 18.5, "price_cny": 28000},
            ],
            "mixer_submersible": [
                {"model": "QJB1.5/6-260/3-980", "power_kw": 1.5, "impeller_mm": 260, "price_cny": 5500},
                {"model": "QJB4/6-320/3-960", "power_kw": 4, "impeller_mm": 320, "price_cny": 9500},
            ],
            "dosing_pump": [
                {"model": "GM0240", "flow_L_h": 240, "pressure_bar": 12, "power_kw": 0.25, "price_cny": 3500},
                {"model": "GM0500", "flow_L_h": 500, "pressure_bar": 10, "power_kw": 0.37, "price_cny": 4800},
            ],
        }

        items = equipment_db.get(unit_type, [])
        if not items:
            return [{"warning": f"No equipment found for type: {unit_type}"}]
        return [{"unit_type": unit_type, "recommended": items[0], "alternatives": items[1:]}]

    def estimate_cost(
        self, equipment_list: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """汇总设备投资估算。"""
        total_equipment = 0
        details = []
        for item in equipment_list:
            rec = item.get("recommended")
            if isinstance(rec, dict):
                price = rec.get("price_cny", 0)
                total_equipment += price
                details.append({
                    "type": item.get("unit_type", ""),
                    "model": rec.get("model", ""),
                    "price_cny": price,
                })

        # 安装费、管道阀门等系数
        install_factor = 0.15
        pipe_valve_factor = 0.25
        electrical_factor = 0.10

        return {
            "equipment_cost_cny": round(total_equipment),
            "installation_cost_cny": round(total_equipment * install_factor),
            "pipe_valve_cost_cny": round(total_equipment * pipe_valve_factor),
            "electrical_cost_cny": round(total_equipment * electrical_factor),
            "total_capex_estimate_cny": round(total_equipment * (1 + install_factor + pipe_valve_factor + electrical_factor)),
            "details": details,
        }
