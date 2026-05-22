"""设备清单解析器 — 从 xlsx/xls 文件提取设备数据，按构筑物分组。"""

from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from pydantic import BaseModel, Field


class EquipmentItem(BaseModel):
    """单个设备条目。"""
    index: str = "0"
    structure: str = ""       # 所属构筑物
    name: str = ""            # 设备名称
    spec: str = ""            # 规格型号（Q/H/N/材质等）
    unit: str = "台"          # 单位
    quantity: int | str = 0   # 数量
    unit_price: float = 0.0   # 单价（元）
    total_price: float = 0.0  # 总价（元）
    remark: str = ""          # 备注
    raw: dict[int, Any] = Field(default_factory=dict)  # 原始行数据 (列索引 → 值)


class EquipmentSheet(BaseModel):
    """一个设备清单表（一个 Sheet）。"""
    sheet_name: str = ""
    title: str = ""
    items: list[EquipmentItem] = Field(default_factory=list)
    subtotal: float = 0.0
    supplementary: dict[str, float] = Field(default_factory=dict)  # 辅材费用


class EquipmentParser:
    """解析 xlsx 设备清单。

    自动检测列结构：
    - 构筑物列（通常第2列或标题为"构筑物"/"名称"/"工段"）
    - 设备名称列
    - 规格型号列（含 Q/H/N 参数）
    - 数量列
    - 单价/总价列
    """

    # 列名候选词
    _STRUCTURE_COLS = {"构筑物", "名称(构筑物区域)", "工段", "区域", "建构筑物", "池体"}
    _NAME_COLS = {"设备名称", "名称", "设备", "材料名称"}
    _SPEC_COLS = {"规格参数", "规格型号", "主要参数", "型号规格", "规格"}
    _UNIT_COLS = {"单位"}
    _QTY_COLS = {"数量"}
    _PRICE_COLS = {"单价", "单价（元）", "单价(元)"}
    _TOTAL_COLS = {"总价", "合价", "总价（元）", "合价（元）", "金额"}
    _REMARK_COLS = {"备注", "说明"}

    def parse(self, path: str | Path) -> list[EquipmentSheet]:
        """解析 xlsx 文件，返回所有 Sheet 的设备数据。

        Args:
            path: xlsx 文件路径。

        Returns:
            按 Sheet 分组的设备清单列表。
        """
        path = Path(path)
        wb = load_workbook(path, data_only=True)
        sheets: list[EquipmentSheet] = []

        for ws in wb.worksheets:
            sheet = self._parse_sheet(ws)
            if sheet.items:
                sheets.append(sheet)

        wb.close()
        return sheets

    def _parse_sheet(self, ws) -> EquipmentSheet:
        sheet = EquipmentSheet(sheet_name=ws.title)

        rows = list(ws.iter_rows(values_only=False))
        if not rows:
            return sheet

        # 找表头行
        header_row_idx = self._find_header_row(rows)
        if header_row_idx is None:
            return sheet

        headers = [cell.value or "" for cell in rows[header_row_idx]]
        col_map = self._map_columns(headers)

        # 提取数据行
        current_structure = ""
        for row in rows[header_row_idx + 1 :]:
            vals = [cell.value for cell in row]
            if all(v is None for v in vals):
                continue

            # 检测分组标题行（构筑物名称单独一行）
            structure_candidate = self._detect_structure_row(vals, col_map)
            if structure_candidate:
                current_structure = structure_candidate
                continue

            # 跳过表头/汇总等辅助行
            if self._is_skip_row(vals):
                # 检测合计行
                subtotal = self._detect_subtotal(vals, col_map)
                if subtotal > 0:
                    sheet.subtotal = subtotal
                continue

            item = self._row_to_item(vals, col_map, current_structure)
            if item.name:
                sheet.items.append(item)
            else:
                # 可能是辅材费用（管道阀门、电气等）
                supp = self._detect_supplementary(vals, col_map)
                if supp:
                    sheet.supplementary.update(supp)

        return sheet

    def _find_header_row(self, rows) -> int | None:
        """找到表头行（包含"序号"或"名称"等关键列名）。"""
        for i, row in enumerate(rows):
            vals = [str(cell.value or "").strip() for cell in row]
            joined = " ".join(vals)
            if "序号" in joined and ("名称" in joined or "设备" in joined):
                return i
            if "设备名称" in joined:
                return i
        # 回退：找第一个非空且看起来像表头的行
        for i, row in enumerate(rows):
            vals = [str(cell.value or "").strip() if cell.value else "" for cell in row]
            if sum(1 for v in vals if v) >= 3:
                return i
        return 0 if rows else None

    def _map_columns(self, headers: list) -> dict[str, int]:
        """将列名映射到标准字段。"""
        mapping: dict[str, int] = {}
        for i, h in enumerate(headers):
            h_str = str(h).strip()
            if not h_str:
                continue
            if h_str in self._STRUCTURE_COLS:
                mapping["structure"] = i
            elif h_str in self._NAME_COLS or h_str.endswith("名称"):
                if "structure" not in mapping:
                    mapping["structure"] = i
                else:
                    mapping["name"] = i
            elif h_str in self._SPEC_COLS or "参数" in h_str or "型号" in h_str:
                mapping["spec"] = i
            elif h_str in self._UNIT_COLS:
                mapping["unit"] = i
            elif h_str in self._QTY_COLS:
                mapping["quantity"] = i
            elif h_str in self._PRICE_COLS:
                mapping["unit_price"] = i
            elif h_str in self._TOTAL_COLS or "合" in h_str or "金额" in h_str:
                mapping["total_price"] = i
            elif h_str in self._REMARK_COLS:
                mapping["remark"] = i
            elif "序号" in h_str:
                mapping["index"] = i

        # 如果没有独立的设备名称列，structure 列可能是名称
        if "name" not in mapping and "structure" in mapping:
            if len(headers) > mapping["structure"] + 1:
                # structure 列后面一列可能是设备名称
                pass  # 用启发式：取中间列
        return mapping

    def _detect_structure_row(self, vals: list, col_map: dict) -> str | None:
        """检测是否为构筑物分组标题行。"""
        # 单列有值、包含"池"/"系统"/"单元"等关键词
        non_none = [(i, v) for i, v in enumerate(vals) if v is not None]
        if 1 <= len(non_none) <= 2:
            for _, v in non_none:
                s = str(v).strip()
                if any(kw in s for kw in ("池", "系统", "单元", "工段", "车间", "泵房", "机房", "加药", "污泥", "预处理", "调节", "生化")):
                    return s
        return None

    def _is_skip_row(self, vals: list) -> bool:
        """判断是否应跳过的辅助行。"""
        non_none = [v for v in vals if v is not None]
        if len(non_none) == 0:
            return True
        text = " ".join(str(v) for v in non_none)
        skip_kw = ("合计", "小计", "总计", "注：", "说明：", "附注")
        return any(kw in text for kw in skip_kw)

    def _detect_subtotal(self, vals: list, col_map: dict) -> float:
        """检测合计行金额。"""
        if "total_price" not in col_map:
            return 0.0
        ti = col_map["total_price"]
        if ti < len(vals) and vals[ti] is not None:
            try:
                return float(vals[ti])
            except (ValueError, TypeError):
                pass
        return 0.0

    def _detect_supplementary(self, vals: list, col_map: dict) -> dict[str, float]:
        """检测辅材费用行（管道阀门、电气等）。"""
        if "name" not in col_map:
            return {}
        ni = col_map["name"]
        if ni >= len(vals) or vals[ni] is None:
            return {}
        name = str(vals[ni]).strip()
        supp_kw = ("管道", "阀门", "电气", "电缆", "仪表", "安装", "调试", "设计", "运输", "税金")
        if any(kw in name for kw in supp_kw):
            ti = col_map.get("total_price", col_map.get("unit_price", -1))
            if ti >= 0 and ti < len(vals) and vals[ti] is not None:
                try:
                    return {name: float(vals[ti])}
                except (ValueError, TypeError):
                    pass
        return {}

    def _row_to_item(
        self, vals: list, col_map: dict, current_structure: str
    ) -> EquipmentItem:
        """将一行数据转换为 EquipmentItem。"""
        def get_val(key: str):
            idx = col_map.get(key, -1)
            if 0 <= idx < len(vals):
                return vals[idx]
            return None

        name = str(get_val("name") or "")
        if not name or name == "None":
            # 尝试从 structure 列取设备名（当 structure 列用作通用名称列时）
            name = str(get_val("structure") or "")
            if name and name == current_structure:
                name = ""

        item = EquipmentItem(
            index=str(get_val("index") or ""),
            structure=current_structure,
            name=name,
            spec=str(get_val("spec") or ""),
            unit=str(get_val("unit") or "台"),
            quantity=self._parse_qty(get_val("quantity")),
            unit_price=self._to_float(get_val("unit_price")),
            total_price=self._to_float(get_val("total_price")),
            remark=str(get_val("remark") or ""),
            raw={i: v for i, v in enumerate(vals) if v is not None},
        )
        return item

    @staticmethod
    def _parse_qty(val) -> int | str:
        if val is None:
            return 0
        try:
            return int(val)
        except (ValueError, TypeError):
            return str(val).strip()

    @staticmethod
    def _to_float(val) -> float:
        if val is None:
            return 0.0
        try:
            return float(str(val).replace(",", "").replace("，", ""))
        except (ValueError, TypeError):
            return 0.0
