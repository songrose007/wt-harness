"""13章输出模块测试。"""

import tempfile
from pathlib import Path

import pytest

from wtah.export import DocxReportGenerator, ReportGenerator


class TestReportGenerator:
    """Markdown 方案文档生成。"""

    def test_generate_minimal(self):
        gen = ReportGenerator()
        content = gen.generate(
            project_name="测试项目",
            flow_rate=1000,
            discharge_standard="GB 18918 一级A",
            company="测试公司",
        )
        assert "测试项目" in content
        assert "1000" in content
        assert "GB 18918 一级A" in content
        # 应包含13章
        assert "项目概况" in content
        assert "设计规范" in content
        assert "设计参数条件" in content

    def test_generate_full_13_chapters(self):
        gen = ReportGenerator()
        content = gen.generate(
            project_name="完整测试项目",
            flow_rate=2000,
            discharge_standard="GB 18918 一级A",
            water_quality={"COD": 500, "BOD": 200, "SS": 300},
            water_analysis=["中等浓度有机废水", "可生化性良好"],
            routes=[{
                "name": "A²/O+MBR",
                "score": 88,
                "stages": ["格栅", "A²/O", "MBR", "消毒"],
                "rationale": "标准工艺",
            }],
            structures=[
                {"name": "调节池", "dimensions": "10×6×4m",
                 "quantity": 1, "structure_type": "钢砼"},
            ],
            equipment=[
                {"structure": "调节池", "name": "提升泵",
                 "spec": "Q=80m³/h", "unit": "台", "quantity": 2},
            ],
            total_capex=500000,
            opex_unit_total=2.5,
            background="测试背景",
        )
        # 所有13章标题
        chapters = [
            "项目概况", "设计规范", "设计参数条件",
            "污水处理方案", "主要构筑物及设备",
            "投资估算及运行费用", "工程进度表",
            "电气设计", "自控系统设计",
            "安全卫生及节能", "防腐防火设计",
            "人员培训", "售后服务",
        ]
        for ch in chapters:
            assert ch in content, f"缺少章节: {ch}"

    def test_save_creates_file(self):
        gen = ReportGenerator()
        content = gen.generate(project_name="test")
        d = tempfile.mkdtemp()
        p = Path(d) / "output.md"
        gen.save(content, p)
        assert p.exists()
        saved = p.read_text()
        assert "test" in saved

    def test_number_to_chinese(self):
        from wtah.export.report import ReportGenerator
        result = ReportGenerator._number_to_chinese(123.45)
        assert "壹" in result


class TestDocxReportGenerator:
    """Docx 方案文档生成。"""

    def test_generate_creates_document(self):
        gen = DocxReportGenerator()
        doc = gen.generate(
            project_name="测试项目",
            flow_rate=1000,
            discharge_standard="GB 18918 一级A",
            company="测试公司",
        )
        assert doc is not None

    def test_save_creates_file(self):
        gen = DocxReportGenerator()
        doc = gen.generate(
            project_name="测试项目",
            flow_rate=500,
            water_quality={"COD": 300, "BOD": 100},
        )
        d = tempfile.mkdtemp()
        p = Path(d) / "output.docx"
        gen.save(doc, p)
        assert p.exists()
        assert p.stat().st_size > 0

    def test_generate_with_equipment(self):
        gen = DocxReportGenerator()
        doc = gen.generate(
            project_name="含设备项目",
            flow_rate=2000,
            equipment=[
                {"structure": "调节池", "name": "提升泵",
                 "spec": "Q=80m³/h, H=15m", "unit": "台",
                 "quantity": 2, "remark": "一用一备"},
                {"structure": "生化池", "name": "潜水搅拌机",
                 "spec": "QJB400-1.5", "unit": "台",
                 "quantity": 4, "remark": ""},
            ],
        )
        assert doc is not None

    def test_generate_with_cost(self):
        gen = DocxReportGenerator()
        doc = gen.generate(
            project_name="含成本项目",
            flow_rate=1000,
            capex_equipment=[
                {"name": "提升泵", "spec": "Q=40m³/h", "unit": "台",
                 "quantity": 2, "unit_price": 15000, "total_price": 30000,
                 "remark": ""},
            ],
            capex_subtotal=30000,
            capex_other=[
                {"name": "管道阀门", "amount": 3000, "remark": ""},
                {"name": "电气自控", "amount": 5000, "remark": ""},
            ],
            total_capex=50000,
            opex_items=[
                {"name": "电费", "cost": 0.5, "calc_note": "测试"},
                {"name": "药剂费", "cost": 0.2, "calc_note": "测试"},
            ],
            opex_unit_total=0.7,
            background="投资估算测试",
        )
        assert doc is not None
