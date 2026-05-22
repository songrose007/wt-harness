"""进度追踪 — 文本进度日志 + Git 集成。

from Effective Harnesses: 每项变更后提交 Git，写入进度摘要。
使 Agent 能用 git 回滚错误更改、恢复代码库的可用状态。
"""

from datetime import datetime, timezone
from pathlib import Path

from .feature_list import FeatureChecklist


class ProgressTracker:
    """进度日志管理。纯文本追加，与 JSON 功能清单互补。"""

    def __init__(self, project_dir: Path) -> None:
        self.project_dir = Path(project_dir)
        self.log_path = self.project_dir / "claude-progress.txt"

    def log(self, message: str, feature_id: str | None = None) -> None:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        prefix = f"[{ts}]"
        if feature_id:
            prefix += f" [{feature_id}]"
        with open(self.log_path, "a") as f:
            f.write(f"{prefix} {message}\n")

    def last_entry(self) -> str | None:
        if not self.log_path.exists():
            return None
        lines = self.log_path.read_text().strip().split("\n")
        return lines[-1] if lines else None

    def recent(self, n: int = 10) -> list[str]:
        if not self.log_path.exists():
            return []
        lines = self.log_path.read_text().strip().split("\n")
        return lines[-n:]

    def summary(self, checklist: FeatureChecklist) -> str:
        progress = checklist.progress()
        return (
            f"Progress: {progress['passed']}/{progress['total']} features passed, "
            f"{progress['remaining']} remaining"
        )
