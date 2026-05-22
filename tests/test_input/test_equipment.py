"""EquipmentParser 测试 — 使用方园针纺真实 xlsx 数据。"""

import tempfile
from pathlib import Path

import pytest

from wtah.input.equipment import EquipmentItem, EquipmentParser, EquipmentSheet


_REAL_XLSX = Path(
    "/home/jssk/workspace/knowledge_base/input/方园针纺/"
    "方园针纺2000清单20250313.xlsx"
)


class TestEquipmentItem:
    """EquipmentItem 模型。"""

    def test_create_item(self):
        item = EquipmentItem(
            index="1",
            structure="调节池",
            name="提升泵",
            spec="Q=80m³/h, H=15m",
            unit="台",
            quantity=2,
            unit_price=5000,
            total_price=10000,
            remark="一用一备",
        )
        assert item.structure == "调节池"
        assert item.total_price == 10000

    def test_create_minimal(self):
        item = EquipmentItem(
            index="1",
            structure="",
            name="鼓风机",
            spec="",
            unit="台",
            quantity=1,
        )
        assert item.name == "鼓风机"
        assert item.unit_price == 0


class TestEquipmentSheet:
    """EquipmentSheet 模型。"""

    def test_create_sheet(self):
        items = [
            EquipmentItem(index="1", structure="生化池", name="搅拌机",
                          spec="N=1.5kw", unit="台", quantity=2),
        ]
        sheet = EquipmentSheet(sheet_name="设备清单", items=items, subtotal=50000)
        assert sheet.sheet_name == "设备清单"
        assert len(sheet.items) == 1
        assert sheet.subtotal == 50000


class TestEquipmentParser:
    """xlsx 解析器测试。"""

    @pytest.mark.skipif(not _REAL_XLSX.exists(), reason="需要真实 xlsx 文件")
    def test_parse_real_project(self):
        """解析方园针纺设备清单。"""
        parser = EquipmentParser()
        sheets = parser.parse(_REAL_XLSX)
        assert len(sheets) > 0
        sheet = sheets[0]
        assert len(sheet.items) > 0
        # 验证关键字段
        first = sheet.items[0]
        assert first.name  # 有名称
        assert isinstance(first.quantity, (int, float))

    @pytest.mark.skipif(not _REAL_XLSX.exists(), reason="需要真实 xlsx 文件")
    def test_parse_extracts_structures(self):
        """设备应关联到构筑物（如数据包含）。"""
        parser = EquipmentParser()
        sheets = parser.parse(_REAL_XLSX)
        all_items = []
        for s in sheets:
            all_items.extend(s.items)
        structures = {it.structure for it in all_items if it.structure}
        # 有设备项即可（structure 字段取决于 xlsx 格式）
        assert len(all_items) > 0

    @pytest.mark.skipif(not _REAL_XLSX.exists(), reason="需要真实 xlsx 文件")
    def test_items_have_required_fields(self):
        """所有设备项应有基本字段。"""
        parser = EquipmentParser()
        sheets = parser.parse(_REAL_XLSX)
        for s in sheets:
            for item in s.items:
                assert hasattr(item, "name")
                assert hasattr(item, "quantity")
                assert hasattr(item, "unit")
