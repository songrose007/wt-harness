"""Planner Agent — 三输入驱动的设计规格书生成。

输入: 项目概况(YAML) + 图纸数据(DrawingData) + 设备清单(list[EquipmentSheet])
输出: 工艺路线推荐 + 污水类型分析 + 参数清单 + JSON功能清单
"""

from pathlib import Path

from ..checklist import FeatureChecklist, FeatureItem, ProgressTracker
from ..contracts import SprintContract
from ..input.drawing import DrawingData
from ..input.equipment import EquipmentItem, EquipmentSheet
from ..sandbox.integrations.process_engine import ProcessEngineBridge
from ..session import EventLog, SessionManager
from .base import AgentInput, AgentOutput, BaseAgent


class PlannerAgent(BaseAgent):
    """需求分析 → 工艺推荐 → 规格书 → 功能清单。

    扩展支持:
    - 图纸数据（构筑物尺寸/布局来自 PDF 提取）
    - 设备清单（来自 xlsx，推断已有工艺方案）
    - 多特征指标水质（锑/苯胺/色度/TDS/石油类等）
    """

    agent_name = "planner"
    prompt_file = "planner.md"

    # GB 18918 一级A 标准限值
    GB18918_1A: dict[str, str] = {
        "COD": "50", "BOD5": "10", "SS": "10",
        "NH3-N": "5(8)", "TN": "15", "TP": "0.5",
        "pH": "6~9", "色度": "30", "粪大肠菌群": "10³个/L",
    }

    def __init__(
        self,
        anthropic_api_key: str | None = None,
        prompts_dir: Path | None = None,
        model: str = "claude-sonnet-4-6",
        wastewater_app_root: Path | None = None,
    ) -> None:
        super().__init__(anthropic_api_key, prompts_dir, model)
        self.process_engine = ProcessEngineBridge(wastewater_app_root)

    async def run(
        self,
        input_data: AgentInput,
        session_manager: SessionManager,
        checkpoint: bool = True,
    ) -> AgentOutput:
        event_log = session_manager.get_event_log(input_data.session_id)

        self._emit_event(event_log, "agent_start", "Planner 开始分析项目需求")

        water_quality = input_data.data.get("water_quality", {})
        flow_rate = input_data.data.get("flow_rate", 0)
        discharge_standard = input_data.data.get(
            "discharge_standard", "GB 18918 一级A"
        )
        drawing_data: DrawingData | None = input_data.data.get("drawing_data")
        equipment_items: list[EquipmentItem] = input_data.data.get(
            "equipment_items", []
        )

        # 1. 分析水质特征（扩展多特征指标）
        analysis = self._analyze_water_quality_extended(water_quality)

        # 2. 从图纸中提取构筑物信息
        structures_from_drawing = self._extract_structures_from_drawing(drawing_data)

        # 3. 从设备清单推断工艺路线
        inferred_process = self._infer_process_from_equipment(equipment_items)

        # 4. 推荐工艺路线（综合三来源信息）
        routes = self.process_engine.recommend_routes(
            water_quality, flow_rate, discharge_standard
        )
        if inferred_process and not any(
            r.get("name", "") == inferred_process for r in routes
        ):
            routes.insert(0, {
                "name": inferred_process,
                "score": 90,
                "stages": inferred_process.split("+"),
                "rationale": "根据设备清单推断的已有工艺方案",
            })

        # 5. 生成排放限值表
        discharge_limits = self._get_discharge_limits(discharge_standard, water_quality)

        # 6. 生成JSON功能清单
        checklist = self._build_checklist(flow_rate, water_quality, routes, equipment_items)

        self._emit_event(
            event_log, "planner_output",
            f"推荐 {len(routes)} 条工艺路线，功能清单 {len(checklist)} 项",
            {"routes_count": len(routes), "features_count": len(checklist)},
        )

        if checkpoint:
            session_manager.checkpoint(input_data.session_id, "generating", 0)

        return AgentOutput(
            agent="planner",
            status="ok",
            content=self._format_output(analysis, routes, checklist, structures_from_drawing),
            structured_data={
                "water_analysis": analysis,
                "routes": routes,
                "features": [f.model_dump() for f in checklist],
                "flow_rate": flow_rate,
                "discharge_standard": discharge_standard,
                "discharge_limits": discharge_limits,
                "structures_from_drawing": [
                    {"name": s.name, "dimensions": dict(s.dimensions)}
                    if hasattr(s, "name") else s
                    for s in (structures_from_drawing or [])
                ],
            },
        )

    def _analyze_water_quality_extended(self, wq: dict) -> dict:
        """扩展水质特征分析，支持工业特征指标。"""
        cod = float(wq.get("COD", 0))
        bod = float(wq.get("BOD", 0) or wq.get("BOD5", 0))
        bod_cod_ratio = bod / cod if cod > 0 else 0
        ammonia = float(wq.get("NH3-N", 0) or wq.get("氨氮", 0))
        tn = float(wq.get("TN", 0) or wq.get("总氮", 0))
        tp = float(wq.get("TP", 0) or wq.get("总磷", 0))
        ss = float(wq.get("SS", 0) or wq.get("悬浮物", 0))

        # 类型判断
        if cod > 2000:
            ww_type, difficulty = "高浓度有机废水", "高"
        elif cod > 500:
            ww_type, difficulty = "中等浓度有机废水", "中"
        elif cod > 100:
            ww_type, difficulty = "低浓度污水", "低"
        else:
            ww_type, difficulty = "微污染水", "低"

        # 可生化性
        if bod_cod_ratio > 0.4:
            biodegradability = "优良"
        elif bod_cod_ratio > 0.3:
            biodegradability = "良好"
        elif bod_cod_ratio > 0.2:
            biodegradability = "一般"
        else:
            biodegradability = "较差（需预处理提高可生化性）"

        # 特征指标
        special_indicators = {}
        for key in ("锑", "苯胺", "甲苯", "石油类", "TDS", "电导率", "Cr6+",
                     "总铜", "总镍", "总锌", "总铬", "硫化物", "LAS", "色度"):
            if key in wq and wq[key]:
                special_indicators[key] = wq[key]

        return {
            "type": ww_type,
            "difficulty": difficulty,
            "BOD_COD_ratio": round(bod_cod_ratio, 3),
            "biodegradability": biodegradability,
            "key_concerns": self._identify_concerns_extended(wq, bod_cod_ratio, special_indicators),
            "special_indicators": special_indicators,
        }

    def _identify_concerns_extended(
        self, wq: dict, bod_cod: float, special: dict,
    ) -> list[str]:
        concerns = []
        if bod_cod < 0.3:
            concerns.append("可生化性差，需考虑厌氧预处理或水解酸化")
        if float(wq.get("NH3-N", 0)) > 30 or float(wq.get("TN", 0)) > 40:
            concerns.append("氮负荷高，需强化硝化反硝化脱氮")
        if float(wq.get("TP", 0)) > 3:
            concerns.append("总磷超标风险，需生物+化学协同除磷")
        if float(wq.get("SS", 0)) > 200:
            concerns.append("悬浮物浓度高，需强化混凝沉淀")
        if "锑" in special:
            concerns.append("含锑废水，需专项除锑工艺")
        if "苯胺" in special:
            concerns.append("含苯胺类难降解有机物，需强化氧化处理")
        if "总铜" in special or "总镍" in special:
            concerns.append("含重金属，需化学沉淀预处理")
        if not concerns:
            concerns.append("水质参数在常规处理范围内")
        return concerns

    def _extract_structures_from_drawing(
        self, drawing: DrawingData | None,
    ) -> list:
        """从图纸数据中提取构筑物列表。"""
        if drawing is None:
            return []
        structures = []
        for s in drawing.structures:
            structures.append({
                "name": s.name,
                "dimensions": {
                    k: v for k, v in s.dimensions.items()
                },
                "area": s.area,
                "notes": s.notes,
            })
        return structures

    def _infer_process_from_equipment(
        self, items: list,
    ) -> str | None:
        """从设备清单推断工艺路线名称。"""
        if not items:
            return None

        names = " ".join(it.name for it in items if hasattr(it, "name"))
        structures = " ".join(it.structure for it in items if hasattr(it, "structure"))

        combined = names + " " + structures

        # 按关键词匹配工艺类型
        process_kw = {
            "A²O": "A²/O",
            "A2O": "A²/O",
            "MBR": "MBR",
            "UASB": "UASB+好氧",
            "SBR": "SBR",
            "反渗透": "RO反渗透",
            "RO": "RO反渗透",
            "芬顿": "芬顿氧化",
            "水解酸化": "水解酸化+好氧",
            "电催化": "电催化氧化",
        }
        matched = []
        for kw, process in process_kw.items():
            if kw.lower() in combined.lower():
                matched.append(process)

        if len(matched) >= 2:
            return "+".join(matched[:3])
        if matched:
            return matched[0]
        return None

    def _get_discharge_limits(
        self, standard: str, wq: dict,
    ) -> dict[str, str]:
        """获取排放标准限值表。"""
        if "GB 18918" in standard:
            limits = dict(self.GB18918_1A)
            if "一级B" in standard:
                limits.update({
                    "COD": "60", "BOD5": "20", "SS": "20",
                    "NH3-N": "8(15)", "TN": "20", "TP": "1",
                })
        else:
            limits = {}
        # 只保留进水水质中有的指标
        result = {}
        for key in wq:
            for std_key, val in limits.items():
                if key.upper() in std_key.upper() or std_key in key:
                    result[std_key] = val
                    break
        if not result:
            result = limits
        return result

    def _build_checklist(
        self, flow_rate: float, wq: dict, routes: list,
        equipment_items: list | None = None,
    ) -> list[FeatureItem]:
        """生成功能清单。有设备清单时调整验证标准。"""
        features = []
        sprint = 1

        # Step 1: 工艺选择
        has_equipment = bool(equipment_items)
        features.append(FeatureItem(
            id="step1-process-selection",
            description="基于进水水质、排放标准和已有设备清单确定工艺路线",
            sprint=sprint,
            validation_criteria=[
                "至少推荐2条可行工艺路线",
                "每条路线有评分和选择依据",
                "工艺路线与设备清单一致" if has_equipment else "工艺路线各阶段逻辑自洽",
            ],
        ))

        # Step 2: 构筑物计算
        sprint = 2
        features.append(FeatureItem(
            id="step2-structure-calc",
            description=f"完成各构筑物设计参数计算（设计水量{flow_rate}m³/d）",
            sprint=sprint,
            validation_criteria=[
                "每个构筑物含完整公式推导过程",
                "关键参数在规范范围内或用户已覆盖",
                "构筑物间水质衔接合理",
                "图纸尺寸优先于计算值" if equipment_items else "标注设计余量(1.1~1.3倍)",
            ],
        ))

        # Step 3: 设备选型
        sprint = 3
        features.append(FeatureItem(
            id="step3-equipment-selection",
            description="完成主要设备选型（优先使用导入的设备清单）",
            sprint=sprint,
            validation_criteria=[
                "设备选型与工艺参数匹配",
                "已导入设备直接采用" if has_equipment else "每种设备有型号和规格参数",
                "标注价格基准年份和±浮动范围",
            ],
        ))

        features.append(FeatureItem(
            id="step3-cost-estimate",
            description="完成CAPEX和OPEX估算",
            sprint=sprint,
            validation_criteria=[
                "投资估算分类合理（设备/土建/设计/调试/税金）",
                "运行成本含电费/药剂/人工/维护/污泥处置",
                "吨水处理成本在合理范围",
            ],
        ))

        # Step 4: 报告
        sprint = 4
        features.append(FeatureItem(
            id="step4-report",
            description="生成13章规范化工艺设计方案文档",
            sprint=sprint,
            validation_criteria=[
                "包含完整的13章目录结构",
                "6类核心表格格式正确",
                "逐级处理效果表数据自洽",
                "投资估算表完整（设备部分+其他部分+总计大写）",
            ],
        ))
        return features

    def _format_output(
        self, analysis: dict, routes: list, features: list,
        structures_from_drawing: list,
    ) -> str:
        lines = [
            "## 项目分析",
            f"- 废水类型: {analysis['type']}",
            f"- 处理难度: {analysis['difficulty']}",
            f"- 可生化性: BOD/COD={analysis['BOD_COD_ratio']} ({analysis['biodegradability']})",
            f"- 关键关注点: {'; '.join(analysis['key_concerns'])}",
        ]
        if analysis.get("special_indicators"):
            lines.append("- 特征指标:")
            for k, v in analysis["special_indicators"].items():
                lines.append(f"  - {k}: {v}")

        lines.append("")
        lines.append("## 推荐工艺路线")
        for i, route in enumerate(routes, 1):
            lines.append(f"### 路线{i}: {route['name']}")
            lines.append(f"- 评分: {route['score']}/100")
            lines.append(f"- 工艺: {' → '.join(route['stages'])}")
            lines.append(f"- 依据: {route['rationale']}")
            lines.append("")

        if structures_from_drawing:
            lines.append("## 图纸中识别的构筑物")
            for s in structures_from_drawing:
                name = s.get("name", "") if isinstance(s, dict) else getattr(s, "name", "")
                dims_dict = s.get("dimensions", {}) if isinstance(s, dict) else getattr(s, "dimensions", {})
                dims = ", ".join(f"{k}={v}m" for k, v in dims_dict.items())
                lines.append(f"- {name}: {dims}")

        lines.append(f"## 功能清单 ({len(features)}项)")
        for f in features:
            lines.append(f"- [{f.id}] {f.description}")
        return "\n".join(lines)
