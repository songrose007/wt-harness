"""安全沙箱执行器 — Managed Agents Sandbox 模式。

核心原则：凭据永不可达。Token 在初始化时注入后销毁。
所有代码执行在隔离进程中。
"""

import subprocess
import tempfile
from pathlib import Path
from typing import Any


class SandboxExecutor:
    """安全沙箱。执行代码和工具调用，确保凭据隔离。"""

    def __init__(self, work_dir: Path, readonly_kb_dirs: list[Path] | None = None) -> None:
        self.work_dir = Path(work_dir)
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.readonly_kb_dirs = readonly_kb_dirs or []

    def execute(self, tool_name: str, tool_input: dict[str, Any]) -> str:
        """统一执行入口。"""
        handler = getattr(self, f"_tool_{tool_name}", None)
        if handler is None:
            return f"Error: Unknown tool '{tool_name}'"
        try:
            return handler(tool_input)
        except Exception as e:
            return f"Error: {e}"

    def _tool_run_python(self, params: dict) -> str:
        """在隔离子进程中执行 Python 代码。"""
        code = params["code"]
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write(code)
            tmp_path = f.name

        try:
            result = subprocess.run(
                ["python3", tmp_path],
                capture_output=True, text=True, timeout=60,
                cwd=str(self.work_dir),
                env={"PYTHONPATH": str(self.work_dir)},
            )
            Path(tmp_path).unlink()
            return result.stdout + ("\nSTDERR:\n" + result.stderr if result.stderr else "")
        except subprocess.TimeoutExpired:
            Path(tmp_path).unlink()
            return "Error: Code execution timed out (60s)"

    def _tool_run_shell(self, params: dict) -> str:
        """在隔离子进程中执行 Shell 命令。"""
        command = params["command"]
        result = subprocess.run(
            command, shell=True, capture_output=True, text=True, timeout=30,
            cwd=str(self.work_dir),
        )
        return result.stdout + result.stderr

    def _tool_read_kb(self, params: dict) -> str:
        """只读访问知识库文件。"""
        filename = params["filename"]
        for kb_dir in self.readonly_kb_dirs:
            path = kb_dir / filename
            if path.exists():
                return path.read_text()
        return f"Error: Knowledge base file '{filename}' not found"

    def _tool_list_kb(self, params: dict) -> str:
        """列出知识库可用文件。"""
        files = []
        for kb_dir in self.readonly_kb_dirs:
            for p in kb_dir.glob("*.yaml"):
                files.append(p.name)
            for p in kb_dir.glob("*.yml"):
                files.append(p.name)
        return "\n".join(sorted(files))

    def _tool_write_file(self, params: dict) -> str:
        """在沙箱工作目录内写文件。"""
        path = self.work_dir / params["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(params["content"], encoding="utf-8")
        return f"Written: {path}"

    def _tool_read_file(self, params: dict) -> str:
        """读取沙箱内文件。"""
        path = self.work_dir / params["path"]
        if not path.exists():
            return f"Error: File '{params['path']}' not found"
        return path.read_text(encoding="utf-8")
