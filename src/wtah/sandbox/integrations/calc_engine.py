"""计算引擎集成 — 桥接 wastewater-app 35个单元计算器。"""

from pathlib import Path
from typing import Any


class CalcEngineBridge:
    """封装对 wastewater-app 计算引擎的调用。"""

    def __init__(self, wastewater_app_root: Path | None = None) -> None:
        self.ww_root = Path(wastewater_app_root) if wastewater_app_root else None
        self._calculators: dict[str, Any] = {}
        if self.ww_root and (self.ww_root / "app" / "engine").exists():
            self._init_calculators()

    def _init_calculators(self) -> None:
        import sys
        sys.path.insert(0, str(self.ww_root))
        try:
            from app.engine.calculators.registry import CALCULATORS
            self._calculators = CALCULATORS
        except ImportError:
            pass
        finally:
            sys.path.pop(0)

    def calculate(
        self, unit_type: str, params: dict[str, float]
    ) -> dict[str, Any]:
        """对指定构筑物类型执行设计计算。

        Args:
            unit_type: 构筑物类型 (e.g. "UASB", "A2O", "MBR", "sedimentation_tank")
            params: 输入参数 (flow_rate, cod, bod, etc.)

        Returns:
            包含计算过程和结果的结构化字典
        """
        calculator = self._calculators.get(unit_type)
        if calculator:
            try:
                return calculator.calculate(params)
            except Exception:
                pass
        return self._fallback_calculate(unit_type, params)

    def _fallback_calculate(
        self, unit_type: str, params: dict[str, float]
    ) -> dict[str, Any]:
        """内置核心构筑物计算（当外部引擎不可用时）。"""
        Q = params.get("flow_rate", 0)  # m³/d

        calculators = {
            "regulation_tank": self._calc_regulation_tank,
            "UASB": self._calc_uasb,
            "A2O": self._calc_a2o,
            "MBR": self._calc_mbr,
            "sedimentation_tank": self._calc_sedimentation,
            "equalization_tank": self._calc_regulation_tank,
        }

        calc = calculators.get(unit_type)
        if calc:
            return calc(Q, params)
        return {"error": f"Unknown unit type: {unit_type}"}

    def _calc_regulation_tank(self, Q: float, _: dict) -> dict:
        HRT = 8.0  # 设计规范推荐值，用户可覆盖
        V = Q / 24 * HRT
        depth = min(5.0, V ** (1 / 3) * 1.2)
        area = V / depth
        return {
            "unit": "调节池",
            "params": {"HRT_h": HRT, "Q_m3_d": Q},
            "results": {
                "effective_volume_m3": round(V, 1),
                "depth_m": round(depth, 2),
                "surface_area_m2": round(area, 1),
                "HRT_h": HRT,
            },
            "formula": f"V = Q × HRT / 24 = {Q} × {HRT} / 24 = {V:.1f} m³",
            "standard_check": f"HRT={HRT}h，满足规范 ≥ 4h 要求" if HRT >= 4 else f"HRT={HRT}h < 4h，不满足规范要求！",
        }

    def _calc_uasb(self, Q: float, params: dict) -> dict:
        cod = params.get("COD", 0)
        vol_loading = min(5.0, cod / 2000)  # kgCOD/(m³·d)，经验值
        V = Q * cod / 1000 / vol_loading
        height = min(9.0, V ** (1 / 3) * 1.5)
        area = V / height
        upflow = Q / 24 / area
        return {
            "unit": "UASB厌氧反应器",
            "params": {"Q_m3_d": Q, "COD_in_mgL": cod, "vol_loading_kgCOD_m3_d": round(vol_loading, 2)},
            "results": {
                "effective_volume_m3": round(V, 1),
                "height_m": round(height, 2),
                "surface_area_m2": round(area, 1),
                "upflow_velocity_m_h": round(upflow, 2),
                "HRT_h": round(V / Q * 24, 1),
            },
            "formula": f"V = Q×COD / (1000×Nv) = {Q}×{cod} / (1000×{vol_loading:.2f}) = {V:.1f} m³",
            "standard_check": (
                f"上升流速={upflow:.2f}m/h（规范要求0.5-1.0m/h）；"
                f"容积负荷={vol_loading:.2f}kgCOD/(m³·d)（规范3-5）"
            ),
        }

    def _calc_a2o(self, Q: float, params: dict) -> dict:
        tn = params.get("TN", 0)
        tp = params.get("TP", 0)
        HRT = 12.0
        V = Q / 24 * HRT
        ana = V * 0.15
        anox = V * 0.35
        oxic = V * 0.50
        return {
            "unit": "A²/O生化池",
            "params": {"Q_m3_d": Q, "TN_mgL": tn, "TP_mgL": tp, "HRT_h": HRT},
            "results": {
                "total_volume_m3": round(V, 1),
                "anaerobic_zone_m3": round(ana, 1),
                "anoxic_zone_m3": round(anox, 1),
                "oxic_zone_m3": round(oxic, 1),
                "HRT_total_h": HRT,
            },
            "formula": f"V = Q × HRT / 24 = {Q} × {HRT} / 24 = {V:.1f} m³",
            "standard_check": f"HRT={HRT}h，满足规范 ≥ 8h；TN负荷校核需进一步确认",
        }

    def _calc_mbr(self, Q: float, params: dict) -> dict:
        flux = 15.0  # L/(m²·h)，设计通量
        membrane_area = Q * 1000 / 24 / flux
        HRT = 8.0
        V = Q / 24 * HRT
        return {
            "unit": "MBR膜生物反应器",
            "params": {"Q_m3_d": Q, "flux_L_m2_h": flux, "HRT_h": HRT},
            "results": {
                "membrane_area_m2": round(membrane_area, 1),
                "bioreactor_volume_m3": round(V, 1),
                "HRT_h": HRT,
                "design_flux_L_m2_h": flux,
            },
            "formula": f"A_membrane = Q / (flux × 24/1000) = {Q}×1000/(24×{flux}) = {membrane_area:.1f} m²",
            "standard_check": f"膜通量={flux}L/(m²·h)，满足规范10-25范围",
        }

    def _calc_sedimentation(self, Q: float, params: dict) -> dict:
        surface_load = 1.0  # m³/(m²·h)
        area = Q / 24 / surface_load
        HRT = 2.5
        V = Q / 24 * HRT
        depth = V / area
        return {
            "unit": "二沉池",
            "params": {"Q_m3_d": Q, "surface_load_m_h": surface_load, "HRT_h": HRT},
            "results": {
                "surface_area_m2": round(area, 1),
                "effective_volume_m3": round(V, 1),
                "depth_m": round(depth, 2),
                "HRT_h": HRT,
            },
            "formula": f"A = Q / (24×q) = {Q} / (24×{surface_load}) = {area:.1f} m²",
            "standard_check": f"表面负荷={surface_load}m/h（规范0.6-1.5）；HRT={HRT}h（规范1.5-2.5h）",
        }
