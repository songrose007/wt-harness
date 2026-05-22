"""反向校核测试。"""

from wtah.verification import ReverseChecker, DrawingDimension


class TestReverseChecker:
    def test_volume_match(self):
        checker = ReverseChecker(drawing_data=[
            DrawingDimension(unit_name="UASB", length_m=8, width_m=6, height_m=8),
        ])
        calc_results = [{
            "unit": "UASB厌氧反应器",
            "results": {"effective_volume_m3": 350},
        }]
        results = checker.check_against_calculation(calc_results)
        assert len(results) == 1
        assert results[0].warning_level == "OK"
        assert results[0].volume_match

    def test_volume_mismatch_red(self):
        checker = ReverseChecker(drawing_data=[
            DrawingDimension(unit_name="UASB", length_m=5, width_m=4, height_m=6),
        ])
        calc_results = [{
            "unit": "UASB厌氧反应器",
            "results": {"effective_volume_m3": 400},
        }]
        results = checker.check_against_calculation(calc_results)
        assert results[0].warning_level == "RED"
        assert not results[0].volume_match

    def test_low_confidence_suspended(self):
        checker = ReverseChecker(drawing_data=[
            DrawingDimension(unit_name="UASB", length_m=8, width_m=6, height_m=8,
                             confidence="low"),
        ])
        results = checker.check_against_calculation([])
        assert results[0].warning_level == "WARN"
        assert "置信度低" in results[0].message
