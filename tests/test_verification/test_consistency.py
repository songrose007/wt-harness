"""一致性检查测试。"""

from wtah.verification import ConsistencyChecker


class TestConsistencyChecker:
    def test_removal_rate_warning(self):
        checker = ConsistencyChecker()
        issues = checker.check_removal_chain(
            {"COD": 5000}, {"COD": 5},
        )
        assert any("COD" in i.location and i.severity == "WARNING" for i in issues)

    def test_influent_already_meets_standard(self):
        checker = ConsistencyChecker()
        issues = checker.check_removal_chain(
            {"COD": 30}, {"COD": 50},
        )
        assert any("COD" in i.location and i.severity == "ERROR" for i in issues)

    def test_downstream_compatibility(self):
        checker = ConsistencyChecker()
        issues = checker.check_downstream_compatibility([
            {"unit": "池A", "results": {"volume": 100}},
            {"unit": "池B", "error": "计算失败"},
        ])
        assert any(i.severity == "ERROR" for i in issues)

    def test_equipment_match_warning(self):
        checker = ConsistencyChecker()
        issues = checker.check_equipment_match(
            [{"unit_type": "pump", "warning": "No equipment found"}],
            [],
        )
        assert len(issues) == 1
        assert issues[0].severity == "WARNING"
