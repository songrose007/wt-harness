"""JSON 功能清单 — Effective Harnesses 模式。

用 JSON 而非 Markdown：防止模型不恰当更改或覆盖文件。
Agent 只能修改 passes 字段，不能删除或编辑验证标准。
"""

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class FeatureItem(BaseModel):
    id: str
    description: str
    passes: bool = False
    sprint: int = 0
    validation_criteria: list[str] = Field(default_factory=list)
    notes: str = ""


class FeatureChecklist:
    """JSON 功能清单管理器。

    设计原则（来自 Anthropic）：
    - Agent 只能修改 passes 字段（false → true）
    - 不可删除或编辑验证标准
    - 每次只能处理一个功能点
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._items: dict[str, FeatureItem] = {}
        if self.path.exists():
            self._load()

    def _load(self) -> None:
        import json
        data = json.loads(self.path.read_text())
        for item in data.get("features", []):
            feature = FeatureItem(**item)
            self._items[feature.id] = feature

    def save(self) -> None:
        import json
        features = [item.model_dump() for item in self._items.values()]
        self.path.write_text(
            json.dumps({"features": features}, ensure_ascii=False, indent=2)
        )

    def add(self, item: FeatureItem) -> None:
        self._items[item.id] = item

    def mark_pass(self, feature_id: str, notes: str = "") -> None:
        """唯一允许 Agent 修改的操作：将 passes 设为 true。"""
        if feature_id not in self._items:
            raise KeyError(f"Feature '{feature_id}' not found. Cannot create features here.")
        self._items[feature_id].passes = True
        if notes:
            self._items[feature_id].notes = notes

    def next_pending(self) -> FeatureItem | None:
        """获取下一个未完成的功能（按 sprint 优先级）。"""
        pending = [item for item in self._items.values() if not item.passes]
        if not pending:
            return None
        pending.sort(key=lambda x: (x.sprint, x.id))
        return pending[0]

    def all_passed(self) -> bool:
        return all(item.passes for item in self._items.values())

    def progress(self) -> dict[str, int]:
        total = len(self._items)
        passed = sum(1 for item in self._items.values() if item.passes)
        return {"total": total, "passed": passed, "remaining": total - passed}
