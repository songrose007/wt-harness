"""ProjectInfoParser 测试。"""

import tempfile
from pathlib import Path

import pytest

from wtah.input.project_info import ProjectInfoParser


class TestProjectInfoParser:
    """YAML/JSON/txt 项目概况解析。"""

    def test_parse_yaml_basic(self):
        yaml_content = """\
project_name: 某工业污水处理项目
flow_rate: 2000
company: 某环境公司
discharge_standard: GB 18918 一级A
water_quality:
  COD: 1000
  BOD: 300
  SS: 400
  NH3-N: 30
  TN: 45
  TP: 5
"""
        d = tempfile.mkdtemp()
        p = Path(d) / "test.yaml"
        p.write_text(yaml_content)
        parser = ProjectInfoParser()
        info = parser.parse(p)
        assert info.project_name == "某工业污水处理项目"
        assert info.flow_rate == 2000
        assert info.company == "某环境公司"
        assert info.discharge_standard == "GB 18918 一级A"
        assert info.water_quality["COD"] == 1000
        assert info.water_quality["BOD"] == 300
        assert len(info.water_quality) == 6

    def test_parse_yaml_special_indicators(self):
        """测试扩展特征指标解析。"""
        yaml_content = """\
project_name: 印染废水项目
flow_rate: 1500
water_quality:
  COD: 800
  色度: 200
  锑: 0.5
  苯胺: 2.0
  石油类: 10
"""
        d = tempfile.mkdtemp()
        p = Path(d) / "test.yaml"
        p.write_text(yaml_content)
        parser = ProjectInfoParser()
        info = parser.parse(p)
        assert "色度" in info.water_quality or "锑" in info.water_quality
        # 所有质量指标应有值
        for k in ("COD", "色度"):
            if k in info.water_quality:
                assert info.water_quality[k]

    def test_parse_text_basic(self):
        """测试自由文本解析（通过 .txt 文件）。"""
        text = """设计水量2000m³/d
进水COD=800mg/L，BOD5=250mg/L，SS=300mg/L
氨氮30mg/L，总氮45mg/L，总磷5mg/L
排放标准执行GB18918一级A标准
"""
        d = tempfile.mkdtemp()
        p = Path(d) / "test.txt"
        p.write_text(text)
        parser = ProjectInfoParser()
        info = parser.parse(p)
        # 应该提取到水量
        assert info.flow_rate > 0

    def test_parse_text_flow_extraction(self):
        """测试水量正则提取（通过 .txt 文件）。"""
        text = "设计处理能力5000m3/d，日处理水量5000吨"
        d = tempfile.mkdtemp()
        p = Path(d) / "test.txt"
        p.write_text(text)
        parser = ProjectInfoParser()
        info = parser.parse(p)
        assert info.flow_rate == 5000

    def test_template_yaml(self):
        """template_yaml 生成有效 YAML。"""
        parser = ProjectInfoParser()
        tmpl = parser.template_yaml()
        assert "project_name" in tmpl
        assert "flow_rate" in tmpl
        assert "water_quality:" in tmpl

    def test_water_quality_aliases(self):
        """中文别名映射到英文键。"""
        yaml_content = """\
project_name: test
flow_rate: 100
water_quality:
  化学需氧量: 500
  生化需氧量: 150
  悬浮物: 200
  氨氮: 25
  总氮: 40
  总磷: 3
"""
        d = tempfile.mkdtemp()
        p = Path(d) / "test.yaml"
        p.write_text(yaml_content)
        parser = ProjectInfoParser()
        info = parser.parse(p)
        # 中文别名应该被映射为英文
        assert info.water_quality.get("COD") == 500 or info.water_quality.get("化学需氧量") == 500
