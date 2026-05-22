"""图纸解析器 — PDF/DWG 图纸文本、尺寸和布局信息提取。"""

import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class Dimension(BaseModel):
    """单个尺寸标注。"""
    label: str = ""        # 标注文字
    value: float = 0.0     # 数值
    unit: str = "m"        # 单位


class StructureInfo(BaseModel):
    """从图纸中提取的构筑物信息。"""
    name: str = ""
    dimensions: dict[str, float] = Field(default_factory=dict)  # {长: x, 宽: y, 高: z}
    area: float = 0.0
    notes: list[str] = Field(default_factory=list)


class DrawingData(BaseModel):
    """图纸解析结果。"""
    source: str = ""
    page_count: int = 0
    text_content: str = ""         # 全部文本内容
    structures: list[StructureInfo] = Field(default_factory=list)
    dimensions: list[Dimension] = Field(default_factory=list)
    tables: list[list[list[str]]] = Field(default_factory=list)  # 提取的表格
    raw_blocks: list[dict[str, Any]] = Field(default_factory=list)


class DrawingParser:
    """解析平面布置图 PDF/DWG。

    PDF 支持: PyMuPDF (文本+标注) + pdfplumber (表格提取)
    DWG 支持: 基础字符串提取 (需要 libredwg 或 ezdxf 获得完整支持)
    """

    # 尺寸匹配模式
    _DIM_PATTERNS: list[tuple[str, re.Pattern]] = [
        ("L×B×H", re.compile(r"(\d+\.?\d*)\s*[×xX]\s*(\d+\.?\d*)\s*[×xX]\s*(\d+\.?\d*)\s*m?")),
        ("L×B", re.compile(r"(\d+\.?\d*)\s*[×xX]\s*(\d+\.?\d*)\s*m?")),
        ("φ×H", re.compile(r"[φΦ]\s*(\d+\.?\d*)\s*[×xX]\s*(\d+\.?\d*)\s*m?")),
        ("面积", re.compile(r"(?:占地|建筑|有效)?面积\s*[:：]?\s*(\d+\.?\d*)\s*m?2")),
        ("容积", re.compile(r"(?:有效)?容积\s*[:：]?\s*(\d+\.?\d*)\s*m?3")),
    ]

    # 构筑物名称关键词
    _STRUCTURE_KW = (
        "调节池", "集水池", "初沉池", "二沉池", "三沉池",
        "厌氧池", "缺氧池", "好氧池", "兼氧池", "水解酸化池",
        "沉淀池", "混凝池", "絮凝池", "气浮池",
        "MBR", "A2O", "A²O", "UASB", "SBR",
        "清水池", "中间水池", "回用水池", "排放池",
        "污泥浓缩池", "污泥池", "储泥池",
        "风机房", "加药间", "压滤机房", "配电间", "操作楼",
        "设备房", "综合楼", "在线监测房",
        "事故池", "应急池", "消毒池",
    )

    def parse_pdf(self, path: str | Path) -> DrawingData:
        """解析 PDF 图纸。

        Args:
            path: PDF 文件路径。

        Returns:
            DrawingData 包含提取的文本、尺寸、构筑物和表格。
        """
        path = Path(path)
        data = DrawingData(source=str(path))

        # PyMuPDF 提取文本块
        try:
            import fitz
            doc = fitz.open(str(path))
            data.page_count = len(doc)

            all_text_parts: list[str] = []
            for page_num, page in enumerate(doc):
                # 文本块
                blocks = page.get_text("dict").get("blocks", [])
                for block in blocks:
                    if block.get("type") == 0:  # 文本块
                        for line in block.get("lines", []):
                            line_text = " ".join(
                                span["text"] for span in line.get("spans", [])
                            )
                            all_text_parts.append(line_text)
                            data.raw_blocks.append({
                                "page": page_num,
                                "text": line_text,
                                "bbox": block.get("bbox", []),
                            })

                # 标注/注释
                for annot in page.annots() if hasattr(page, "annots") else []:
                    try:
                        content = annot.info.get("content", "")
                        if content:
                            all_text_parts.append(content)
                    except Exception:
                        pass

            doc.close()
            data.text_content = "\n".join(all_text_parts)
        except ImportError:
            pass

        # pdfplumber 提取表格
        try:
            import pdfplumber
            with pdfplumber.open(str(path)) as pdf:
                for page in pdf.pages:
                    tables = page.extract_tables()
                    for table in tables:
                        if table:
                            clean = [
                                [str(c or "") for c in row]
                                for row in table
                            ]
                            data.tables.append(clean)
        except ImportError:
            pass

        # 从文本中解析构筑物和尺寸
        data.structures = self._extract_structures(data.text_content)
        data.dimensions = self._extract_dimensions(data.text_content)

        return data

    def parse_dwg(self, path: str | Path) -> DrawingData:
        """解析 DWG 图纸（基础支持）。

        尝试 ezdxf 库。如不可用，回退到从二进制文件中提取文本字符串。
        """
        path = Path(path)
        data = DrawingData(source=str(path))

        try:
            import ezdxf
            doc = ezdxf.readfile(str(path))
            msp = doc.modelspace()
            text_parts: list[str] = []
            for entity in msp:
                if entity.dxftype() == "TEXT":
                    text_parts.append(entity.dxf.text)
                elif entity.dxftype() == "MTEXT":
                    text_parts.append(entity.text)
                elif entity.dxftype() == "DIMENSION":
                    text_parts.append(f"DIM: {entity.dxf.dimension_text}")
            data.text_content = "\n".join(text_parts)
        except ImportError:
            # 回退：从二进制文件提取可读字符串
            try:
                content = path.read_bytes()
                # 用 latin-1 解码以保留所有字节，然后匹配可打印字符
                text = content.decode("latin-1")
                # 匹配中文字符范围 (U+4E00-U+9FFF) 或 ASCII 可打印
                strings = re.findall(r"[\x20-\x7e一-鿿]{4,}", text)
                data.text_content = "\n".join(strings[:500])
            except Exception:
                pass

        data.structures = self._extract_structures(data.text_content)
        data.dimensions = self._extract_dimensions(data.text_content)
        return data

    def parse(self, path: str | Path) -> DrawingData:
        """自动检测格式并解析。"""
        suffix = Path(path).suffix.lower()
        if suffix in (".pdf",):
            return self.parse_pdf(path)
        if suffix in (".dwg", ".dxf"):
            return self.parse_dwg(path)
        raise ValueError(f"不支持的图纸格式: {suffix}")

    def _extract_structures(self, text: str) -> list[StructureInfo]:
        """从文本中识别构筑物名称和尺寸。"""
        structures: list[StructureInfo] = []
        seen: set[str] = set()

        lines = text.split("\n")
        for line in lines:
            for kw in self._STRUCTURE_KW:
                if kw in line and kw not in seen:
                    seen.add(kw)
                    struct = StructureInfo(name=kw)

                    # 提取该行的尺寸
                    for dim_type, pattern in self._DIM_PATTERNS:
                        m = pattern.search(line)
                        if m:
                            if dim_type == "L×B×H":
                                struct.dimensions = {
                                    "长": float(m.group(1)),
                                    "宽": float(m.group(2)),
                                    "高": float(m.group(3)),
                                }
                            elif dim_type == "L×B":
                                struct.dimensions = {
                                    "长": float(m.group(1)),
                                    "宽": float(m.group(2)),
                                }
                            elif dim_type == "φ×H":
                                struct.dimensions = {
                                    "直径": float(m.group(1)),
                                    "高": float(m.group(2)),
                                }
                            elif dim_type == "面积":
                                struct.area = float(m.group(1))
                            elif dim_type == "容积":
                                struct.dimensions["容积"] = float(m.group(1))
                            break

                    structures.append(struct)
                    break

        return structures

    def _extract_dimensions(self, text: str) -> list[Dimension]:
        """提取所有尺寸标注。"""
        dims: list[Dimension] = []
        for dim_type, pattern in self._DIM_PATTERNS:
            for m in pattern.finditer(text):
                if dim_type == "L×B×H":
                    dims.append(Dimension(label="长", value=float(m.group(1)), unit="m"))
                    dims.append(Dimension(label="宽", value=float(m.group(2)), unit="m"))
                    dims.append(Dimension(label="高", value=float(m.group(3)), unit="m"))
                elif dim_type == "L×B":
                    dims.append(Dimension(label="长", value=float(m.group(1)), unit="m"))
                    dims.append(Dimension(label="宽", value=float(m.group(2)), unit="m"))
                elif dim_type == "φ×H":
                    dims.append(Dimension(label="直径", value=float(m.group(1)), unit="m"))
                    dims.append(Dimension(label="高", value=float(m.group(2)), unit="m"))
                elif dim_type == "面积":
                    dims.append(Dimension(label="面积", value=float(m.group(1)), unit="m2"))
                elif dim_type == "容积":
                    dims.append(Dimension(label="容积", value=float(m.group(1)), unit="m3"))
        return dims
