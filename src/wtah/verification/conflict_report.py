"""冲突预警单生成模块。

from water_collab_copilot: 当图纸尺寸满足不了工艺要求时，
生成红色的《图纸与工艺冲突预警单》。
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class ConflictItem:
    id: str
    category: str  # dimension_conflict / standard_violation / logic_contradiction
    severity: str  # RED / YELLOW
    source: str  # 冲突来源（图纸/规范/逻辑）
    conflict_description: str
    suggestion: str


@dataclass
class ConflictReport:
    """冲突预警单。"""

    report_id: str
    project_id: str
    generated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    title: str = "图纸与工艺冲突预警单"
    conflicts: list[ConflictItem] = field(default_factory=list)

    def add_conflict(
        self, category: str, severity: str, source: str,
        description: str, suggestion: str,
    ) -> None:
        self.conflicts.append(ConflictItem(
            id=f"CF-{len(self.conflicts)+1:03d}",
            category=category,
            severity=severity,
            source=source,
            conflict_description=description,
            suggestion=suggestion,
        ))

    @property
    def red_count(self) -> int:
        return sum(1 for c in self.conflicts if c.severity == "RED")

    @property
    def yellow_count(self) -> int:
        return sum(1 for c in self.conflicts if c.severity == "YELLOW")

    def is_critical(self) -> bool:
        return self.red_count > 0

    def format_text(self) -> str:
        lines = [
            f"# {self.title}",
            f"",
            f"- 报告编号: {self.report_id}",
            f"- 项目编号: {self.project_id}",
            f"- 生成时间: {self.generated_at}",
            f"- 冲突总数: {len(self.conflicts)} (🔴RED: {self.red_count}, 🟡YELLOW: {self.yellow_count})",
            f"",
            f"---",
            f"",
        ]
        for item in self.conflicts:
            icon = "🔴" if item.severity == "RED" else "🟡"
            lines.append(f"### {icon} {item.id} — {item.severity} 级别")
            lines.append(f"- **类别**: {item.category}")
            lines.append(f"- **来源**: {item.source}")
            lines.append(f"- **冲突描述**: {item.conflict_description}")
            lines.append(f"- **处理建议**: {item.suggestion}")
            lines.append("")
        return "\n".join(lines)

    def format_json(self) -> dict[str, Any]:
        return {
            "report_id": self.report_id,
            "project_id": self.project_id,
            "generated_at": self.generated_at,
            "title": self.title,
            "red_count": self.red_count,
            "yellow_count": self.yellow_count,
            "is_critical": self.is_critical(),
            "conflicts": [
                {
                    "id": c.id, "category": c.category,
                    "severity": c.severity, "source": c.source,
                    "conflict_description": c.conflict_description,
                    "suggestion": c.suggestion,
                }
                for c in self.conflicts
            ],
        }
