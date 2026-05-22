"""工艺选择引擎集成 — 桥接 wastewater-app 工艺引擎。"""

from pathlib import Path
from typing import Any


class ProcessEngineBridge:
    """封装对 wastewater-app 工艺选择引擎的调用。

    默认尝试导入 wastewater-app 引擎，不可用时降级为内置简单评分。
    """

    def __init__(self, wastewater_app_root: Path | None = None) -> None:
        self.ww_root = Path(wastewater_app_root) if wastewater_app_root else None
        self._engine = None
        if self.ww_root and (self.ww_root / "app" / "engine").exists():
            self._init_real_engine()

    def _init_real_engine(self) -> None:
        import sys
        sys.path.insert(0, str(self.ww_root))
        try:
            from app.engine.process_selection import select_process
            self._engine = select_process
        except ImportError:
            pass
        finally:
            sys.path.pop(0)

    def recommend_routes(
        self,
        water_quality: dict[str, float],
        flow_rate: float,
        discharge_standard: str,
    ) -> list[dict[str, Any]]:
        """基于进水水质和排放标准推荐工艺路线。"""
        if self._engine:
            try:
                return self._engine(water_quality, flow_rate, discharge_standard)
            except Exception:
                pass
        return self._fallback_recommend(water_quality, discharge_standard)

    def _fallback_recommend(
        self, wq: dict[str, float], standard: str
    ) -> list[dict[str, Any]]:
        """内置工艺路线推荐（当外部引擎不可用时）。"""
        routes = []
        cod = wq.get("COD", 0)
        bod = wq.get("BOD", 0)
        ammonia = wq.get("NH3-N", 0)
        tn = wq.get("TN", 0)
        tp = wq.get("TP", 0)

        # 高浓度有机废水
        if cod > 2000:
            routes.append({
                "name": "预处理+生化+深度处理",
                "stages": ["格栅+调节池", "UASB/IC厌氧", "A²/O", "MBR/二沉池", "高级氧化"],
                "score": 85,
                "rationale": f"COD={cod}mg/L属高浓度有机废水，需厌氧+好氧组合工艺",
            })
            routes.append({
                "name": "预处理+两级AO+MBR",
                "stages": ["格栅+调节池", "水解酸化", "两级A/O", "MBR", "RO"],
                "score": 78,
                "rationale": "适用于出水要求高的垃圾渗滤液类废水",
            })

        # 中等浓度
        elif cod > 300:
            routes.append({
                "name": "预处理+A²/O+深度处理",
                "stages": ["细格栅+沉砂池", "A²/O生化池", "二沉池", "高效沉淀+过滤"],
                "score": 88,
                "rationale": f"COD={cod}mg/L，BOD={bod}mg/L，A²/O工艺成熟可靠",
            })
            routes.append({
                "name": "SBR/CAST工艺",
                "stages": ["格栅+沉砂池", "SBR池", "消毒"],
                "score": 75,
                "rationale": "占地小，适用于中小规模城镇污水",
            })

        # 低浓度
        else:
            routes.append({
                "name": "常规活性污泥法",
                "stages": ["格栅+沉砂池", "曝气池", "二沉池", "消毒"],
                "score": 90,
                "rationale": f"COD={cod}mg/L属低浓度污水，常规处理即可达标",
            })

        # 脱氮除磷需求
        if tn > 15 or ammonia > 10 or tp > 3:
            for route in routes:
                if "A²/O" not in str(route["stages"]):
                    route["stages"].insert(-1, "A²/O(强化脱氮除磷)")
                    route["rationale"] += "；TN/TP较高，增加强化脱氮除磷"

        return routes
