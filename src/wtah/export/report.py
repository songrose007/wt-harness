"""13章设计方案文档生成器。

使用 Jinja2 模板渲染完整的工艺设计方案文档，
输出格式匹配用户历史方案文档标准。
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape


_TEMPLATE_DIR = Path(__file__).parent / "templates"


def _chinese_number(n: int) -> str:
    """数字转中文序号（用于表格），支持 1-20。"""
    digits = "一二三四五六七八九十"
    if 1 <= n <= 10:
        return digits[n - 1]
    if 11 <= n <= 19:
        return f"十{digits[n - 11]}"
    if n == 20:
        return "二十"
    return str(n)


class ReportGenerator:
    """生成 13 章标准化工艺设计方案文档。

    模板: templates/design_report.j2
    输出: Markdown 格式 (.md)
    """

    def __init__(self) -> None:
        self._env = Environment(
            loader=FileSystemLoader(str(_TEMPLATE_DIR)),
            autoescape=select_autoescape(),
        )
        self._env.filters["to_chinese"] = _chinese_number

    def generate(
        self,
        *,
        project_name: str = "",
        flow_rate: float = 0,
        discharge_standard: str = "",
        water_quality: dict[str, Any] | None = None,
        water_analysis: list[str] | None = None,
        routes: list[dict] | None = None,
        process_features: list[str] | None = None,
        flow_diagram: str = "",
        treatment_effects: list[dict] | None = None,
        effect_indicators: list[str] | None = None,
        discharge_values: list[str] | None = None,
        discharge_limits: dict[str, str] | None = None,
        structures: list[dict] | None = None,
        equipment: list[dict] | None = None,
        capex_equipment: list[dict] | None = None,
        capex_subtotal: float = 0,
        capex_other: list[dict] | None = None,
        total_capex: float = 0,
        opex_items: list[dict] | None = None,
        opex_unit_total: float = 0,
        schedule_days: list[int] | None = None,
        schedule_phases: list[dict] | None = None,
        total_duration: int = 0,
        electrical_loads: list[dict] | None = None,
        total_power_usage: float = 0,
        electrical_notes: list[str] | None = None,
        instruments: list[dict] | None = None,
        design_docs: list[str] | None = None,
        references: list[dict] | None = None,
        company: str = "",
        background: str = "",
        project_scope: str = "",
        version: str = "V1.0",
    ) -> str:
        """生成完整 13 章方案文档（Markdown 格式）。"""

        template = self._env.get_template("design_report.j2")

        return template.render(
            project_name=project_name,
            flow_rate=flow_rate,
            discharge_standard=discharge_standard,
            water_quality=water_quality or {},
            water_analysis=water_analysis or [],
            routes=routes or [],
            process_features=process_features or [],
            flow_diagram=flow_diagram,
            treatment_effects=treatment_effects or [],
            effect_indicators=effect_indicators or ["COD", "BOD5", "SS", "NH3-N", "TN", "TP"],
            discharge_values=discharge_values or [],
            discharge_limits=discharge_limits or {},
            structures=structures or [],
            equipment=equipment or [],
            capex_equipment=capex_equipment or [],
            capex_subtotal=capex_subtotal,
            capex_other=capex_other or [],
            total_capex=total_capex,
            total_capex_chinese=self._number_to_chinese(total_capex / 10000),
            opex_items=opex_items or [],
            opex_unit_total=opex_unit_total,
            schedule_days=schedule_days or [15, 30, 45, 75, 105, 135, 165, 195, 210],
            schedule_phases=schedule_phases or [],
            total_duration=total_duration or 210,
            electrical_loads=electrical_loads or [],
            total_power_usage=total_power_usage,
            electrical_notes=electrical_notes or [],
            instruments=instruments or [],
            design_docs=design_docs or [
                "《室外排水设计标准》GB 50014-2021",
                "《城镇污水处理厂污染物排放标准》GB 18918",
                "《污水排入城镇下水道水质标准》GB/T 31962-2015",
            ],
            references=references or [],
            company=company or "（编制单位）",
            background=background,
            project_scope=project_scope,
            date=datetime.now(timezone.utc).strftime("%Y年%m月%d日"),
            version=version,
        )

    def save(self, content: str, path: Path) -> Path:
        """保存文档到文件。"""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    @staticmethod
    def _number_to_chinese(amount: float) -> str:
        """金额转中文大写（万元）。"""
        digits = "零壹贰叁肆伍陆柒捌玖"
        units = ["", "拾", "佰", "仟", "万"]
        integer_part = int(amount * 100)  # 精确到分（万元 × 100 = 元精度）
        if integer_part == 0:
            return "零元整"
        result = ""
        s = str(integer_part)
        n = len(s)
        for i, ch in enumerate(s):
            d = int(ch)
            pos = n - i - 1
            if d != 0:
                result += digits[d] + units[pos % 4]
                if pos % 4 == 0:
                    result += "万" if pos >= 4 else ""
            elif i < n - 1 and s[i + 1] != "0":
                result += "零"
        return f"{result}万元整"
