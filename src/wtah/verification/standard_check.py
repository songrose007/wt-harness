"""GB规范边界校验模块。

自动将所有设计参数与国家规范进行边界比较。
支持用户覆盖（用户给定参数不触发FAIL）。
"""

from dataclasses import dataclass, field

# 规范参考值库
STANDARDS = {
    "GB50014": {
        "name": "室外排水设计标准",
        "limits": {
            "regulation_tank_HRT": (6, 12, "h"),
            "regulation_tank_depth": (3, 5, "m"),
            "primary_clarifier_surface_load": (1.5, 3.0, "m³/(m²·h)"),
            "bio_tank_MLSS": (2500, 4500, "mg/L"),
            "bio_tank_BOD_load": (0.05, 0.15, "kgBOD/(kgMLSS·d)"),
            "secondary_clarifier_surface_load": (0.6, 1.5, "m³/(m²·h)"),
            "secondary_clarifier_HRT": (1.5, 2.5, "h"),
            "disinfection_contact_time": (30, 60, "min"),
        },
    },
    "GB18918": {
        "name": "城镇污水处理厂污染物排放标准",
        "levels": {
            "一级A": {"COD": 50, "BOD": 10, "NH3-N": 5, "TN": 15, "TP": 0.5, "SS": 10},
            "一级B": {"COD": 60, "BOD": 20, "NH3-N": 8, "TN": 20, "TP": 1.0, "SS": 20},
            "二级": {"COD": 100, "BOD": 30, "NH3-N": 25, "TN": 30, "TP": 3.0, "SS": 30},
        },
    },
    "GB31962": {
        "name": "污水排入城镇下水道水质标准",
        "limits": {
            "COD": 500, "BOD": 350, "NH3-N": 45, "TN": 70, "TP": 8, "SS": 400,
        },
    },
}


@dataclass
class StandardCheckResult:
    parameter: str
    design_value: float
    standard_min: float
    standard_max: float
    unit: str
    passed: bool
    user_overridden: bool = False
    deviation_pct: float = 0.0
    message: str = ""


@dataclass
class StandardChecker:
    """GB规范边界校验器。"""

    user_overrides: dict = field(default_factory=dict)

    def check(self, parameter: str, value: float) -> StandardCheckResult:
        """检查单个参数是否在规范范围内。"""
        for standard_key, standard in STANDARDS.items():
            if "limits" not in standard:
                continue
            if parameter in standard["limits"]:
                low, high, unit = standard["limits"][parameter]
                overridden = parameter in self.user_overrides

                if overridden:
                    return StandardCheckResult(
                        parameter=parameter, design_value=value,
                        standard_min=low, standard_max=high, unit=unit,
                        passed=True, user_overridden=True,
                        message=f"用户覆盖: {value}{unit}（规范范围 [{low}, {high}]{unit}）",
                    )

                if low <= value <= high:
                    return StandardCheckResult(
                        parameter=parameter, design_value=value,
                        standard_min=low, standard_max=high, unit=unit,
                        passed=True,
                        message=f"合格: {value}{unit} 在规范范围 [{low}, {high}]{unit} 内",
                    )

                if value < low:
                    dev = (low - value) / low * 100
                else:
                    dev = (value - high) / high * 100

                return StandardCheckResult(
                    parameter=parameter, design_value=value,
                    standard_min=low, standard_max=high, unit=unit,
                    passed=False, deviation_pct=round(dev, 1),
                    message=(
                        f"超标: {value}{unit} 超出规范范围 [{low}, {high}]{unit}，"
                        f"偏差 {dev:.1f}%"
                    ),
                )

        return StandardCheckResult(
            parameter=parameter, design_value=value,
            standard_min=0, standard_max=0, unit="",
            passed=True,
            message=f"无规范限制: {parameter}={value}",
        )

    def check_discharge_standard(
        self, effluent: dict[str, float], standard_level: str
    ) -> list[StandardCheckResult]:
        """检查出水水质是否满足排放标准。"""
        results = []
        levels = STANDARDS.get("GB18918", {}).get("levels", {})
        limits = levels.get(standard_level, {})

        for param, limit in limits.items():
            value = effluent.get(param, 0)
            passed = value <= limit
            results.append(StandardCheckResult(
                parameter=f"effluent_{param}",
                design_value=value,
                standard_min=0, standard_max=limit, unit="mg/L",
                passed=passed,
                message=(
                    f"{'合格' if passed else '超标'}: 出水{param}={value}mg/L，"
                    f"排放限值 ≤{limit}mg/L ({standard_level})"
                ),
            ))
        return results
