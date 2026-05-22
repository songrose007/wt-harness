"""工具路由 — 统一接口 execute(name, input) -> string。

from Managed Agents: Harness 通过标准工具接口调用 Sandbox。
所有工具调用由路由分发，Harness 不关心底层实现。
"""

from pathlib import Path
from typing import Any, Callable


class ToolRouter:
    """统一工具路由。注册工具处理器，按名称分发调用。"""

    def __init__(self) -> None:
        self._handlers: dict[str, Callable] = {}

    def register(self, name: str, handler: Callable) -> None:
        """注册工具处理器。"""
        self._handlers[name] = handler

    def execute(self, name: str, input_data: dict[str, Any]) -> str:
        """执行工具调用。返回字符串结果。"""
        handler = self._handlers.get(name)
        if handler is None:
            return f"Error: Unknown tool '{name}'. Available: {list(self._handlers)}"
        try:
            result = handler(**input_data)
            return str(result) if not isinstance(result, str) else result
        except Exception as e:
            return f"Error executing '{name}': {e}"

    def register_file_tools(self, work_dir: Path) -> None:
        """注册基本文件操作工具。"""
        self.register("read_file", lambda path: (work_dir / path).read_text())
        self.register("write_file", lambda path, content: (work_dir / path).write_text(content))
        self.register("list_dir", lambda path=".": str(list((work_dir / path).iterdir())))

        def glob_files(pattern: str) -> str:
            return str([str(p) for p in work_dir.glob(pattern)])

        self.register("glob_files", glob_files)

    def register_git_tools(self, work_dir: Path) -> None:
        """注册 Git 操作工具。"""
        import subprocess

        def git(cmd: str) -> str:
            result = subprocess.run(
                ["git", "-C", str(work_dir)] + cmd.split(),
                capture_output=True, text=True, timeout=30,
            )
            return result.stdout + result.stderr

        self.register("git_status", lambda: git("status"))
        self.register("git_diff", lambda: git("diff"))
        self.register("git_log", lambda n="5": git(f"log --oneline -{n}"))
        self.register("git_commit", lambda msg: git(f"commit -am '{msg}'"))

    def list_tools(self) -> list[str]:
        return list(self._handlers.keys())
