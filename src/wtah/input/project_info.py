"""项目概况解析器 — 支持 YAML、JSON、自由文本格式。"""

import json
import re
from pathlib import Path
from typing import Any

import yaml

from pydantic import BaseModel, Field


class ProjectInfo(BaseModel):
    """标准化的项目概况数据模型。"""
    project_name: str = ""
    flow_rate: float = 0.0  # m³/d
    company: str = ""
    background: str = ""
    discharge_standard: str = "GB 18918 一级A"
    water_quality: dict[str, str | float] = Field(default_factory=dict)
    extra: dict[str, Any] = Field(default_factory=dict)


class ProjectInfoParser:
    """解析项目概况文件，支持 YAML/JSON/自由文本。

    自由文本模式使用正则提取水量和常见水质参数。
    """

    # 常见水质参数别名映射（中文 → 标准 key）
    _WQ_ALIASES: dict[str, str] = {
        "化学需氧量": "COD",
        "生化需氧量": "BOD",
        "五日生化需氧量": "BOD5",
        "悬浮物": "SS",
        "氨氮": "NH3-N",
        "总氮": "TN",
        "总磷": "TP",
        "色度": "色度",
        "电导率": "电导率",
        "溶解性总固体": "TDS",
        "全盐量": "TDS",
        "石油类": "石油类",
        "动植物油": "动植物油",
        "阴离子表面活性剂": "LAS",
        "pH值": "pH",
        "锑": "锑",
        "苯胺": "苯胺",
        "甲苯": "甲苯",
        "硫化物": "硫化物",
        "六价铬": "Cr6+",
        "总铬": "总铬",
        "总铜": "总铜",
        "总镍": "总镍",
        "总锌": "总锌",
    }

    # 水量模式
    _FLOW_PATTERNS: list[str] = [
        r"(\d+)\s*(?:吨|m3?|t)\s*/\s*(?:天|日|d)",
        r"(?:设计|处理)\s*水量\s*[:：]?\s*(\d+)",
        r"(?:设计|处理)\s*规模\s*[:：]?\s*(\d+)",
        r"[用水]量\s*[:：]?\s*(\d+)\s*(?:吨|m3?|t)\s*/\s*(?:天|日|d)",
    ]

    def parse(self, source: str | Path) -> ProjectInfo:
        """从文件路径或文本字符串解析项目信息。

        Args:
            source: 文件路径 (.yaml/.json/.txt) 或文本内容。

        Returns:
            ProjectInfo 结构化数据。
        """
        if isinstance(source, Path):
            return self._parse_file(source)
        if isinstance(source, str) and Path(source).exists():
            return self._parse_file(Path(source))
        return self._parse_text(source)

    def _parse_file(self, path: Path) -> ProjectInfo:
        suffix = path.suffix.lower()
        if suffix in (".yaml", ".yml"):
            content = path.read_text(encoding="utf-8")
            data = yaml.safe_load(content) or {}
            return self._from_dict(data)
        if suffix == ".json":
            content = path.read_text(encoding="utf-8")
            data = json.loads(content)
            return self._from_dict(data)
        # .doc/.docx/.txt — 尝试文本读取
        try:
            content = path.read_text(encoding="utf-8")
            return self._parse_text(content)
        except UnicodeDecodeError:
            # 二进制文件（.doc 格式），尝试提取文本
            return self._parse_binary(path)

    def _from_dict(self, data: dict) -> ProjectInfo:
        return ProjectInfo(
            project_name=str(data.get("project_name", data.get("项目名称", ""))),
            flow_rate=float(data.get("flow_rate", data.get("设计水量", 0))),
            company=str(data.get("company", data.get("编制单位", ""))),
            background=str(data.get("background", data.get("项目背景", ""))),
            discharge_standard=str(data.get(
                "discharge_standard",
                data.get("排放标准", "GB 18918 一级A"),
            )),
            water_quality=data.get("water_quality", data.get("进水水质", {})),
            extra={k: v for k, v in data.items()
                   if k not in ("project_name", "项目名称", "flow_rate", "设计水量",
                                "company", "编制单位", "background", "项目背景",
                                "discharge_standard", "排放标准",
                                "water_quality", "进水水质")},
        )

    def _parse_binary(self, path: Path) -> ProjectInfo:
        """从二进制文件（.doc）中提取文本。"""
        raw = path.read_bytes()
        # 从二进制中提取可读文本段
        text = raw.decode("latin-1")
        # 提取中英文混合的可读段
        chunks = re.findall(r"[\x20-\x7e一-鿿]{6,}", text)
        content = "\n".join(chunks[:1000])
        return self._parse_text(content)

    def _parse_text(self, text: str) -> ProjectInfo:
        info = ProjectInfo()

        # 提取水量
        for pattern in self._FLOW_PATTERNS:
            m = re.search(pattern, text)
            if m:
                info.flow_rate = float(m.group(1))
                break

        # 提取项目名称（首行或"项目名称"后）
        lines = text.strip().split("\n")
        if lines:
            first = lines[0].strip()
            if len(first) < 60 and not first.startswith(("#", "//")):
                info.project_name = first

        name_m = re.search(r"(?:项目名称|工程名称)\s*[:：]\s*(.+)", text)
        if name_m:
            info.project_name = name_m.group(1).strip()

        # 提取排放标准
        std_m = re.search(
            r"(GB\s*\d+\s*[—\-]\s*\d+[^\s，,\n]*|[A-Z]+\s*\d+[^\s，,\n]*)", text
        )
        if std_m:
            info.discharge_standard = std_m.group(1).strip()

        # 提取水质参数
        info.water_quality = self._extract_water_quality(text)

        return info

    def _extract_water_quality(self, text: str) -> dict[str, str | float]:
        """从文本中提取水质参数。"""
        wq: dict[str, str | float] = {}

        # 按行匹配 "指标: 数值" 或 "指标 数值"
        for line in text.split("\n"):
            for alias, key in self._WQ_ALIASES.items():
                if alias in line:
                    # 匹配数值（含范围如 "6~9"、"≤500"、"500-1000"）
                    val_m = re.search(
                        r"[:：=]?\s*[≤<]?\s*([\d.]+(?:\s*[~\-—]\s*[\d.]+)?)\s*(?:mg/L|m3|倍|无量纲)?",
                        line,
                    )
                    if val_m:
                        val = val_m.group(1).strip()
                        try:
                            wq[key] = float(val)
                        except ValueError:
                            wq[key] = val
                    break

        return wq

    @staticmethod
    def template_yaml() -> str:
        """生成 YAML 模板文件内容。"""
        return """# WTAH 项目概况文件
project_name: XX污水处理项目
flow_rate: 2000      # m³/d
company: XX环保科技有限公司
background: |
  本项目为某工业园区污水处理工程，
  处理能力2000m³/d，服务范围为园区内企业生产废水及生活污水。

discharge_standard: GB 18918 一级A
# 或: GB/T 31962-2015 表1 B等级

water_quality:
  pH: "6~9"
  COD: 1000
  BOD: 300
  SS: 400
  色度: 80
  NH3-N: 30
  TN: 45
  TP: 5
  # 以下为可选特征指标
  # 电导率: 3000
  # TDS: 2000
  # 锑: 0.1
  # 苯胺: 35
  # 石油类: 20
"""
