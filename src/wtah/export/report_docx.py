""".docx 方案文档生成器。

对标参考方案格式：Times New Roman 字体体系、
#1F4E79/#2E75B6 色系、Table Grid 表格、VISIO 风格流程图。
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn, nsdecls
from docx.shared import Cm, Emu, Inches, Pt, RGBColor
from lxml import etree

# ── 颜色常量 ─────────────────────────────────────
DARK_BLUE = RGBColor(0x1F, 0x4E, 0x79)   # 章标题、表标题
MEDIUM_BLUE = RGBColor(0x2E, 0x75, 0xB6)  # 节标题
LIGHT_BLUE = RGBColor(0xD6, 0xE4, 0xF0)   # 流程图填充
BLACK = RGBColor(0x00, 0x00, 0x00)

# 中文数字
_CN_NUM = {
    1: "一", 2: "二", 3: "三", 4: "四", 5: "五",
    6: "六", 7: "七", 8: "八", 9: "九", 10: "十",
    11: "十一", 12: "十二", 13: "十三",
}


class DocxReportGenerator:
    """生成 .docx 格式的 13 章设计方案文档，对标参考方案格式。"""

    def __init__(self) -> None:
        self.doc: Document | None = None

    # ── 主入口 ──────────────────────────────────

    def generate(
        self, *, project_name: str = "", flow_rate: float = 0,
        discharge_standard: str = "", water_quality: dict[str, Any] | None = None,
        water_analysis: list[str] | None = None,
        routes: list[dict] | None = None,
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
        electrical_loads: list[dict] | None = None,
        total_power_usage: float = 0,
        company: str = "",
        background: str = "",
        version: str = "V1.0",
    ) -> Document:
        """生成完整 .docx 方案文档。"""
        doc = Document()
        self.doc = doc
        self._setup_styles(doc)

        # ── 封面 ──
        self._add_cover_page(doc, project_name, company)

        # ── 目录 ──
        self._add_toc(doc)

        # ── 第一章 项目概况 ──
        self._add_chapter(doc, 1, "项目概况")
        self._add_section(doc, "1.1", "项目概况")
        self._add_body(doc, background or "（待补充）")
        self._add_section(doc, "1.2", "设计规模")
        self._add_body(doc, f"设计水量：{flow_rate} m³/d")
        self._add_body(doc, f"排放标准：{discharge_standard}")
        self._add_section(doc, "1.3", "设计范围")
        self._add_body(doc, "污水处理站界区内的工艺、土建、电气、自控设计。")

        # ── 第二章 设计规范、范围及原则 ──
        self._add_chapter(doc, 2, "设计规范、范围及原则")
        self._add_section(doc, "2.1", "设计依据")
        standards = [
            "《中华人民共和国环境保护法》",
            "《中华人民共和国水污染防治法》",
            f"《城镇污水处理厂污染物排放标准》{discharge_standard}",
            "《室外排水设计标准》GB 50014-2021",
            "《污水排入城镇下水道水质标准》GB/T 31962-2015",
            "《给水排水工程构筑物结构设计规范》GB 50069-2002",
            "《工业企业设计卫生标准》GBZ 1-2010",
            "《工业建筑防腐蚀设计标准》GB 50046-2018",
            "《供配电系统设计规范》GB 50052-2009",
            "《低压配电设计规范》GB 50054-2011",
            "建设单位提供的设计要求及基础资料",
        ]
        for i, s in enumerate(standards, 1):
            self._add_body(doc, f"（{i}）{s}")
        self._add_section(doc, "2.2", "设计原则")
        principles = [
            "执行国家及地方相关环保法规、标准和规范",
            "选用成熟可靠、运行稳定的处理工艺",
            "充分考虑项目的经济性，合理控制建设投资和运行成本",
            "设备选型考虑节能型产品，降低运行能耗",
            "自动化程度高，便于操作管理和维护",
            "总平面布置合理、紧凑，减少占地",
        ]
        for i, p in enumerate(principles, 1):
            self._add_body(doc, f"（{i}）{p}")

        # ── 第三章 设计参数条件 ──
        self._add_chapter(doc, 3, "设计参数条件")
        self._add_section(doc, "3.1", "进水水质")
        if water_quality:
            self._add_table_title(doc, "表3-1  设计进水水质")
            self._add_water_quality_table(doc, water_quality)
        if discharge_limits:
            self._add_section(doc, "3.2", "排放标准")
            self._add_table_title(doc, "表3-2  排放标准限值")
            self._add_discharge_table(doc, discharge_limits)
        if water_analysis:
            self._add_section(doc, "3.3", "水质特征分析")
            for item in water_analysis:
                self._add_body(doc, f"- {item}")

        # ── 第四章 污水处理方案 ──
        self._add_chapter(doc, 4, "污水处理方案")
        self._add_section(doc, "4.1", "工艺选择原则")
        for i, p in enumerate([
            "根据进水水质特征和排放标准要求选择处理工艺",
            "优先选用技术成熟、运行稳定的工艺路线",
            "考虑运行维护的简便性和经济性",
            "兼顾远期提标升级的可能性",
        ], 1):
            self._add_body(doc, f"（{i}）{p}")

        if routes:
            self._add_section(doc, "4.2", "处理工艺比选")
            for route in routes:
                name = route.get("name", "")
                score = route.get("score", 0)
                stages = route.get("stages", [])
                rationale = route.get("rationale", "")
                self._add_para_bold(doc, f"{name}（评分：{score}/100）")
                self._add_body(doc, f"工艺流程：{' → '.join(stages)}")
                self._add_body(doc, f"选择依据：{rationale}")

            # 流程图
            stages = routes[0].get("stages", [])
            if stages:
                self._add_section(doc, "4.3", "工艺流程")
                self._add_table_title(doc, "图4-1  污水处理工艺流程图")
                self._add_flow_chart(doc, stages)

        if treatment_effects:
            self._add_section(doc, "4.4", "各工段设计处理效果")
            self._add_table_title(doc, "表4-2  逐级处理效果表")
            self._add_treatment_effect_table(
                doc, treatment_effects, effect_indicators or [], discharge_values or []
            )

        # ── 第五章 主要构筑物及设备 ──
        self._add_chapter(doc, 5, "主要构筑物及设备")
        if structures:
            self._add_section(doc, "5.1", "主要构筑物")
            self._add_table_title(doc, "表5-1  构筑物一览表")
            self._add_structures_table(doc, structures)
        if equipment:
            self._add_section(doc, "5.2", "主要设备")
            self._add_table_title(doc, "表5-2  设备一览表")
            self._add_equipment_table(doc, equipment)

        # ── 第六章 投资估算及运行费用 ──
        self._add_chapter(doc, 6, "投资估算及运行费用")
        self._add_section(doc, "6.1", "估算依据")
        for i, s in enumerate([
            "《江苏省建设工程工程量清单计价指引》",
            "《江苏省建筑与装饰工程计价表》",
            "《江苏省安装工程计价表》",
            "主要设备按厂商报价或市场询价",
        ], 1):
            self._add_body(doc, f"（{i}）{s}")

        self._add_section(doc, "6.2", "投资估算")
        if capex_equipment:
            self._add_table_title(doc, "表6-1  设备投资估算表")
            self._add_capex_table(doc, capex_equipment, capex_subtotal, capex_other or [], total_capex)

        if opex_items:
            self._add_section(doc, "6.3", "运行成本")
            self._add_table_title(doc, "表6-2  运行成本分析表")
            self._add_opex_table(doc, opex_items, opex_unit_total)

        # ── 第七章 工程进度表 ──
        self._add_chapter(doc, 7, "工程进度表")
        self._add_body(doc, "总工期：210天（图纸设计→土建施工→设备采购→安装→调试）。")
        self._add_schedule_table(doc)

        # ── 第八章 电气设计 ──
        self._add_chapter(doc, 8, "电气设计")
        self._add_section(doc, "8.1", "设计范围")
        self._add_body(doc, "污水处理站界区内的动力配电、照明、防雷接地系统设计。")
        self._add_section(doc, "8.2", "用电负荷")
        if electrical_loads:
            self._add_table_title(doc, "表8-1  用电负荷一览表")
            self._add_electrical_table(doc, electrical_loads, total_power_usage)
        else:
            self._add_body(doc, "本工程用电负荷按三级负荷设计，采用单电源供电。")

        # ── 第九章 自控系统设计 ──
        self._add_chapter(doc, 9, "自控系统设计")
        self._add_body(doc, "采用PLC自动控制系统，对调节池液位、生化池溶解氧、加药系统等进行自动控制。")
        self._add_body(doc, "主要仪表：液位计、流量计、DO仪、pH计、在线COD监测仪等。")

        # ── 第十章 安全卫生及节能 ──
        self._add_chapter(doc, 10, "安全卫生及节能")
        self._add_section(doc, "10.1", "安全卫生")
        self._add_body(doc, "各构筑物设置安全护栏和警示标识；操作人员配备劳动防护用品。")
        self._add_section(doc, "10.2", "节能")
        self._add_body(doc, "选用高效节能型水泵和风机；变频调节优化运行参数；优化水力流程减少提升能耗。")

        # ── 第十一章 防腐防火设计 ──
        self._add_chapter(doc, 11, "防腐防火设计")
        self._add_body(doc, "碳钢设备：环氧富锌底漆+环氧云铁中间漆+聚氨酯面漆。")
        self._add_body(doc, "水池内壁：五层防腐处理（环氧树脂玻璃钢）。")
        self._add_body(doc, "电气控制柜室配置灭火器，主要通道设置应急照明。")

        # ── 第十二章 人员培训 ──
        self._add_chapter(doc, 12, "人员培训")
        self._add_body(doc, "培训内容：污水处理工艺流程、各单元操作注意事项、设备日常维护保养、水质检测方法。")
        self._add_body(doc, "培训目标：操作人员能够独立完成污水处理站的日常运行操作和基本维护。")

        # ── 第十三章 售后服务 ──
        self._add_chapter(doc, 13, "售后服务")
        for i, s in enumerate([
            "设备质保期1年，自竣工验收合格之日起计算",
            "质保期内免费提供技术咨询和故障排除指导",
            "接到用户通知后24小时内响应，48小时内到达现场",
            "质保期内非人为损坏免费维修或更换",
            "提供易损件和备品备件清单及采购渠道",
        ], 1):
            self._add_body(doc, f"（{i}）{s}")

        return doc

    # ── 样式与基础方法 ──────────────────────────

    def _setup_styles(self, doc: Document) -> None:
        """设置文档样式：Times New Roman 10.5pt, 1.5倍行距。"""
        style = doc.styles["Normal"]
        style.font.name = "Times New Roman"
        style.font.size = Pt(10.5)
        style.font.color.rgb = BLACK
        pf = style.paragraph_format
        pf.space_after = Pt(6)
        pf.line_spacing = 1.5
        # 东亚字体回退
        style.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")

    def _add_cover_page(self, doc: Document, name: str, company: str) -> None:
        """封面：项目名称 26pt + '设计方案' 20pt。"""
        for _ in range(5):
            p = doc.add_paragraph("")
            p.paragraph_format.line_spacing = 1.5

        # 主标题
        title = doc.add_paragraph(name)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in title.runs:
            run.font.name = "Times New Roman"
            run.font.size = Pt(26)
            run.font.bold = True
            run.font.color.rgb = DARK_BLUE

        doc.add_paragraph("")

        # 副标题
        sub = doc.add_paragraph("设计方案")
        sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in sub.runs:
            run.font.name = "Times New Roman"
            run.font.size = Pt(20)
            run.font.bold = True
            run.font.color.rgb = MEDIUM_BLUE

        for _ in range(4):
            doc.add_paragraph("")

        # 编制单位 + 日期
        info = doc.add_paragraph(
            f"{company}\n{datetime.now(timezone.utc).strftime('%Y年%m月')}"
        )
        info.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in info.runs:
            run.font.name = "Times New Roman"
            run.font.size = Pt(14)
            run.font.color.rgb = DARK_BLUE

        doc.add_page_break()

    def _add_toc(self, doc: Document) -> None:
        """目录页。"""
        toc_title = doc.add_paragraph("目    录")
        toc_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in toc_title.runs:
            run.font.name = "Times New Roman"
            run.font.size = Pt(16)
            run.font.bold = True
            run.font.color.rgb = DARK_BLUE

        doc.add_paragraph("")
        chapters = [
            "第一章  项目概况",
            "第二章  设计规范、范围及原则",
            "第三章  设计参数条件",
            "第四章  污水处理方案",
            "第五章  主要构筑物及设备",
            "第六章  投资估算及运行费用",
            "第七章  工程进度表",
            "第八章  电气设计",
            "第九章  自控系统设计",
            "第十章  安全卫生及节能",
            "第十一章  防腐防火设计",
            "第十二章  人员培训",
            "第十三章  售后服务",
        ]
        for ch in chapters:
            p = doc.add_paragraph(ch)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in p.runs:
                run.font.name = "Times New Roman"
                run.font.size = Pt(16)
                run.font.bold = True
                run.font.color.rgb = DARK_BLUE

        doc.add_page_break()

    def _add_chapter(self, doc: Document, num: int, title: str) -> None:
        """章标题：居中 16pt Bold #1F4E79。"""
        cn = _CN_NUM.get(num, str(num))
        p = doc.add_paragraph(f"第{cn}章  {title}")
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in p.runs:
            run.font.name = "Times New Roman"
            run.font.size = Pt(16)
            run.font.bold = True
            run.font.color.rgb = DARK_BLUE

    def _add_section(self, doc: Document, num: str, title: str) -> None:
        """节标题：左对齐 13pt Bold #2E75B6。"""
        p = doc.add_paragraph(f"{num}  {title}")
        for run in p.runs:
            run.font.name = "Times New Roman"
            run.font.size = Pt(13)
            run.font.bold = True
            run.font.color.rgb = MEDIUM_BLUE

    def _add_body(self, doc: Document, text: str) -> None:
        """正文段落：10.5pt。"""
        p = doc.add_paragraph(text)
        for run in p.runs:
            run.font.name = "Times New Roman"
            run.font.size = Pt(10.5)
            run.font.color.rgb = BLACK

    def _add_para_bold(self, doc: Document, text: str) -> None:
        """加粗正文。"""
        p = doc.add_paragraph(text)
        for run in p.runs:
            run.font.name = "Times New Roman"
            run.font.size = Pt(10.5)
            run.font.bold = True
            run.font.color.rgb = BLACK

    def _add_table_title(self, doc: Document, text: str) -> None:
        """表格标题：居中 10pt Bold #1F4E79。"""
        p = doc.add_paragraph(text)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in p.runs:
            run.font.name = "Times New Roman"
            run.font.size = Pt(10)
            run.font.bold = True
            run.font.color.rgb = DARK_BLUE

    # ── 表格构建 ────────────────────────────────

    def _make_table(
        self, doc: Document, headers: list[str], rows: list[list[str]],
        col_widths: list[float] | None = None,
    ) -> Any:
        """创建 Table Grid 表格，表头 9pt Bold，内容 9pt。"""
        table = doc.add_table(rows=1 + len(rows), cols=len(headers))
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER

        # 表头
        for i, h in enumerate(headers):
            cell = table.rows[0].cells[i]
            cell.text = ""
            cp = cell.paragraphs[0]
            cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cr = cp.add_run(h)
            cr.font.name = "Times New Roman"
            cr.font.size = Pt(9)
            cr.font.bold = True
            # 表头背景色（浅灰）
            shading = OxmlElement("w:shd")
            shading.set(qn("w:fill"), "D9E2F3")
            shading.set(qn("w:val"), "clear")
            cell._element.get_or_add_tcPr().append(shading)

        # 数据行
        for r, row in enumerate(rows):
            for c, val in enumerate(row):
                cell = table.rows[r + 1].cells[c]
                cell.text = ""
                cp = cell.paragraphs[0]
                cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cr = cp.add_run(str(val))
                cr.font.name = "Times New Roman"
                cr.font.size = Pt(9)

        if col_widths:
            for i, w in enumerate(col_widths):
                for row_obj in table.rows:
                    row_obj.cells[i].width = Cm(w)

        doc.add_paragraph("")
        return table

    # ── 6类核心表格 ──────────────────────────────

    def _add_water_quality_table(self, doc: Document, wq: dict[str, Any]) -> None:
        headers = ["序号", "控制项目", "进水浓度", "备注"]
        rows = []
        for i, (key, value) in enumerate(wq.items(), 1):
            unit = "无量纲" if key in ("pH",) else "倍" if key in ("色度",) else "mg/L"
            rows.append([str(i), key, f"{value} {unit}", ""])
        self._make_table(doc, headers, rows, [1.5, 3.5, 3.5, 3.5])

    def _add_discharge_table(self, doc: Document, limits: dict[str, str]) -> None:
        headers = ["序号", "控制项目", "排放限值", "依据标准"]
        rows = []
        for i, (key, value) in enumerate(limits.items(), 1):
            rows.append([str(i), key, f"≤ {value}" if value else "—", "GB 18918"])
        self._make_table(doc, headers, rows, [1.5, 3.5, 3.5, 3.5])

    def _add_treatment_effect_table(
        self, doc: Document, effects: list[dict], indicators: list[str],
        discharge: list[str],
    ) -> None:
        headers = ["处理单元"] + indicators
        rows = []
        for unit in effects:
            rows.append([f"【{unit.get('name', '')}】"] + ["" for _ in indicators])
            rows.append(["进水"] + [str(v) for v in unit.get("influent", [])])
            rows.append(["出水"] + [str(v) for v in unit.get("effluent", [])])
            rows.append(["去除率"] + [f"{v}%" for v in unit.get("removal_rate", [])])
        rows.append(["排放要求"] + [f"≤{v}" for v in discharge])
        self._make_table(doc, headers, rows)

    def _add_structures_table(self, doc: Document, structures: list[dict]) -> None:
        headers = ["序号", "构筑物名称", "规格尺寸", "数量", "备注"]
        rows = []
        for i, s in enumerate(structures, 1):
            rows.append([
                str(i), s.get("name", ""), s.get("dimensions", "—"),
                f"{s.get('quantity', 1)}{s.get('qty_unit', '座')}",
                s.get("remark", s.get("structure_type", "")),
            ])
        self._make_table(doc, headers, rows, [1.5, 3.5, 4.5, 1.5, 4])

    def _add_equipment_table(self, doc: Document, equipment: list[dict]) -> None:
        headers = ["序号", "设备名称", "规格型号", "数量", "备注"]
        rows = []
        for i, eq in enumerate(equipment, 1):
            rows.append([
                str(i), eq.get("name", ""), eq.get("spec", "—"),
                f"{eq.get('quantity', 0)}{eq.get('unit', '台')}",
                eq.get("remark", eq.get("structure", "")),
            ])
        self._make_table(doc, headers, rows, [1.5, 3, 5, 1.5, 4])

    def _add_capex_table(
        self, doc: Document, items: list[dict], subtotal: float,
        other: list[dict], total: float,
    ) -> None:
        headers = ["序号", "名称", "规格型号", "数量", "单价(万元)", "总价(万元)", "备注"]
        rows = []
        for i, item in enumerate(items, 1):
            up = item.get("unit_price", 0)
            tp = item.get("total_price", 0)
            rows.append([
                str(i), item.get("name", ""), item.get("spec", "—"),
                str(item.get("quantity", 0)),
                f"{up/10000:.2f}" if up > 0 else "—",
                f"{tp/10000:.2f}" if tp > 0 else "—",
                item.get("remark", ""),
            ])
        rows.append(["", "设备小计", "", "", "", f"{subtotal/10000:.2f}", ""])
        self._make_table(doc, headers, rows, [1, 2.5, 3.5, 1, 1.5, 1.5, 2])

        if other:
            doc.add_paragraph("")
            self._add_table_title(doc, "表6-1（续）  其他费用")
            headers2 = ["序号", "费用类别", "金额(万元)", "备注"]
            rows2 = []
            for i, o in enumerate(other, 1):
                rows2.append([
                    str(i), o.get("name", ""),
                    f"{o.get('amount', 0)/10000:.2f}",
                    o.get("remark", ""),
                ])
            rows2.append(["", "合  计", f"{total/10000:.2f}", ""])
            self._make_table(doc, headers2, rows2, [1.5, 4, 4, 5])

    def _add_opex_table(self, doc: Document, items: list[dict], total: float) -> None:
        headers = ["序号", "成本项目", "单位成本(元/吨水)", "计算说明"]
        rows = []
        for i, item in enumerate(items, 1):
            rows.append([
                str(i), item.get("name", ""),
                f"{item.get('cost', 0):.2f}",
                item.get("calc_note", ""),
            ])
        rows.append(["", "合  计", f"{total:.2f}", ""])
        self._make_table(doc, headers, rows, [1.5, 4, 4, 5])

    def _add_electrical_table(self, doc: Document, loads: list[dict], total: float) -> None:
        headers = ["序号", "设备名称", "装机功率(kw)", "常用(台)", "备用(台)", "工作时间(h/d)", "使用功率(kw)"]
        rows = []
        for i, load in enumerate(loads, 1):
            rows.append([
                str(i), load.get("name", ""), str(load.get("installed_power", "")),
                str(load.get("duty", "")), str(load.get("standby", "")),
                str(load.get("hours_per_day", "")), str(load.get("used_power", "")),
            ])
        rows.append(["", "小  计", "", "", "", "", str(total)])
        self._make_table(doc, headers, rows, [1, 3, 2, 1.5, 1.5, 2, 2])

    def _add_schedule_table(self, doc: Document) -> None:
        """工程进度表（甘特图形式）。"""
        headers = ["阶段", "工期(天)", "时间安排"]
        rows = [
            ["图纸设计", "15", "第 1-15 天"],
            ["土建施工", "45", "第 16-60 天"],
            ["设备采购", "30", "第 31-60 天（与土建并行）"],
            ["设备安装", "45", "第 61-105 天"],
            ["调试验收", "15", "第 106-120 天"],
            ["总工期", "120", ""],
        ]
        self._make_table(doc, headers, rows, [3, 2, 5])

    # ── VISIO 风格流程图 ─────────────────────────

    def _add_flow_chart(self, doc: Document, stages: list[str]) -> None:
        """使用格式化表格创建 VISIO 风格工艺流程图。

        每个工段一个带颜色填充的单元格，工段间用 ↓ 箭头连接。
        """
        if not stages:
            return

        n = len(stages)
        # 每列：工段名(上行) + 箭头(下行)
        table = doc.add_table(rows=3, cols=n)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER

        # 设置列宽
        col_width_cm = max(2.5, min(4.0, 15.0 / n))
        for i in range(n):
            for row_obj in table.rows:
                row_obj.cells[i].width = Cm(col_width_cm)

        # Row 0: 工段名称（圆角矩形效果用底纹模拟）
        for i, stage in enumerate(stages):
            cell = table.rows[0].cells[i]
            cell.text = ""
            cp = cell.paragraphs[0]
            cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cr = cp.add_run(stage)
            cr.font.name = "Times New Roman"
            cr.font.size = Pt(10)
            cr.font.bold = True
            cr.font.color.rgb = DARK_BLUE
            # 蓝色填充
            shading = OxmlElement("w:shd")
            shading.set(qn("w:fill"), "D6E4F0")
            shading.set(qn("w:val"), "clear")
            cell._element.get_or_add_tcPr().append(shading)
            # 上下边框加粗模拟圆角矩形
            tc_pr = cell._element.get_or_add_tcPr()
            borders = OxmlElement("w:tcBorders")
            for edge, sz in [("top", "12"), ("bottom", "12"), ("left", "6"), ("right", "6")]:
                border = OxmlElement(f"w:{edge}")
                border.set(qn("w:val"), "single")
                border.set(qn("w:sz"), sz)
                border.set(qn("w:color"), "1F4E79")
                borders.append(border)
            tc_pr.append(borders)

        # Row 1: 箭头 (↓)
        for i in range(n - 1):
            cell = table.rows[1].cells[i]
            cell.text = ""
            cp = cell.paragraphs[0]
            cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cr = cp.add_run("↓")
            cr.font.name = "Times New Roman"
            cr.font.size = Pt(12)
            cr.font.bold = True
            cr.font.color.rgb = DARK_BLUE
        # 最后一列空
        table.rows[1].cells[n - 1].text = ""

        # Row 2: 空行（间距）
        for i in range(n):
            table.rows[2].cells[i].text = ""

        doc.add_paragraph("")

    # ── 保存 ────────────────────────────────────

    def save(self, doc: Document, path: Path) -> Path:
        """保存 .docx 文档。"""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(path))
        return path
