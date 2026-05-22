"""冲突预警报告测试。"""

from wtah.verification import ConflictReport


class TestConflictReport:
    def test_empty_report(self):
        report = ConflictReport(report_id="R1", project_id="P1")
        assert report.red_count == 0
        assert not report.is_critical()

    def test_add_red_conflict(self):
        report = ConflictReport(report_id="R1", project_id="P1")
        report.add_conflict("dimension_conflict", "RED", "图纸",
                            "UASB容积不满足工艺要求", "增大池体尺寸")
        assert report.red_count == 1
        assert report.yellow_count == 0
        assert report.is_critical()

    def test_add_yellow_conflict(self):
        report = ConflictReport(report_id="R1", project_id="P1")
        report.add_conflict("standard_violation", "YELLOW", "规范",
                            "参数接近边界值", "确认用户意图")
        assert report.red_count == 0
        assert report.yellow_count == 1
        assert not report.is_critical()

    def test_format_text(self):
        report = ConflictReport(report_id="R1", project_id="P1")
        report.add_conflict("dimension_conflict", "RED", "图纸",
                            "容积不足", "增大尺寸")
        text = report.format_text()
        assert "RED" in text
        assert "容积不足" in text

    def test_format_json(self):
        report = ConflictReport(report_id="R1", project_id="P1")
        report.add_conflict("logic_contradiction", "YELLOW", "计算",
                            "去除率>99.9%", "建议分步核算")
        data = report.format_json()
        assert data["red_count"] == 0
        assert data["yellow_count"] == 1
        assert len(data["conflicts"]) == 1
