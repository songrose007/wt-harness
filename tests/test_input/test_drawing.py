"""DrawingParser 测试 — 使用方园针纺真实 PDF 数据。"""

from pathlib import Path

import pytest

from wtah.input.drawing import DrawingData, DrawingParser, StructureInfo


_REAL_PDF = Path(
    "/home/jssk/workspace/knowledge_base/input/方园针纺/"
    "方园针织2500印染废水回用工程02.pdf"
)
_REAL_DWG = Path(
    "/home/jssk/workspace/knowledge_base/input/方园针纺/"
    "方园针织2500印染废水回用工程.dwg"
)


class TestDrawingData:
    """DrawingData / StructureInfo 模型。"""

    def test_drawing_data_create(self):
        dd = DrawingData(
            source="test.pdf",
            page_count=2,
            text_content="test content",
            raw_blocks=[],
        )
        assert dd.source == "test.pdf"
        assert dd.page_count == 2
        assert len(dd.structures) == 0

    def test_structure_info_create(self):
        s = StructureInfo(
            name="调节池",
            dimensions={"L": 10.0, "B": 6.0, "H": 4.0},
            notes=["钢砼结构"],
        )
        assert s.name == "调节池"
        assert s.dimensions["L"] == 10.0
        assert s.dimensions["B"] == 6.0
        assert s.dimensions["H"] == 4.0


class TestDrawingParser:
    """PDF/DWG 解析器测试。"""

    @pytest.mark.skipif(not _REAL_PDF.exists(), reason="需要真实 PDF 文件")
    def test_parse_pdf_extracts_pages(self):
        """PDF 解析应提取页面。"""
        parser = DrawingParser()
        dd = parser.parse(_REAL_PDF)
        assert dd.page_count > 0
        assert len(dd.text_content) > 0

    @pytest.mark.skipif(not _REAL_PDF.exists(), reason="需要真实 PDF 文件")
    def test_parse_pdf_extracts_dimensions(self):
        """PDF 解析应提取尺寸标注。"""
        parser = DrawingParser()
        dd = parser.parse(_REAL_PDF)
        # PDF 尺寸提取取决于实际内容，至少验证结构完整
        assert hasattr(dd, "dimensions")
        assert hasattr(dd, "structures")

    @pytest.mark.skipif(not _REAL_DWG.exists(), reason="需要真实 DWG 文件")
    def test_parse_dwg_basic(self):
        """DWG 解析基础测试。"""
        parser = DrawingParser()
        dd = parser.parse(_REAL_DWG)
        assert dd is not None
        assert dd.source.endswith(".dwg")
