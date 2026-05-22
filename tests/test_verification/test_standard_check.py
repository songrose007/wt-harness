"""规范边界校验测试。"""

from wtah.verification import StandardChecker


class TestStandardChecker:
    def test_parameter_in_range(self):
        checker = StandardChecker()
        result = checker.check("regulation_tank_HRT", 8.0)
        assert result.passed
        assert "合格" in result.message

    def test_parameter_out_of_range(self):
        checker = StandardChecker()
        result = checker.check("regulation_tank_HRT", 2.0)
        assert not result.passed
        assert "超标" in result.message

    def test_parameter_user_overridden(self):
        checker = StandardChecker(user_overrides={"regulation_tank_HRT": True})
        result = checker.check("regulation_tank_HRT", 2.0)
        assert result.passed
        assert result.user_overridden

    def test_unknown_parameter(self):
        checker = StandardChecker()
        result = checker.check("unknown_param", 100)
        assert result.passed
        assert "无规范限制" in result.message

    def test_discharge_standard_check_pass(self):
        checker = StandardChecker()
        results = checker.check_discharge_standard(
            {"COD": 30, "BOD": 5, "NH3-N": 3, "TN": 10, "TP": 0.3, "SS": 8},
            "一级A",
        )
        assert all(r.passed for r in results)

    def test_discharge_standard_check_fail(self):
        checker = StandardChecker()
        results = checker.check_discharge_standard(
            {"COD": 80, "BOD": 5, "NH3-N": 3, "TN": 10, "TP": 0.3, "SS": 8},
            "一级A",
        )
        cod_check = [r for r in results if "COD" in r.parameter]
        assert not cod_check[0].passed
