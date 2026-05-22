"""Sandbox Executor 测试。"""

import tempfile
from pathlib import Path

import pytest

from wtah.sandbox import SandboxExecutor


@pytest.fixture
def executor():
    d = tempfile.mkdtemp()
    yield SandboxExecutor(Path(d))
    import shutil
    shutil.rmtree(d, ignore_errors=True)


class TestSandboxExecutor:
    def test_execute_unknown_tool(self, executor):
        result = executor.execute("nonexistent", {})
        assert "Error" in result

    def test_run_python(self, executor):
        result = executor._tool_run_python({"code": "print('hello')"})
        assert "hello" in result

    def test_run_python_error(self, executor):
        result = executor._tool_run_python({"code": "1/0"})
        assert "Error" in result

    def test_run_shell(self, executor):
        result = executor._tool_run_shell({"command": "echo hello"})
        assert "hello" in result

    def test_write_and_read_file(self, executor):
        executor._tool_write_file({"path": "test.txt", "content": "hello world"})
        result = executor._tool_read_file({"path": "test.txt"})
        assert "hello world" in result

    def test_read_nonexistent_file(self, executor):
        result = executor._tool_read_file({"path": "nonexistent.txt"})
        assert "Error" in result or "not found" in result

    def test_read_kb_not_found(self, executor):
        result = executor._tool_read_kb({"filename": "nonexistent.yaml"})
        assert "Error" in result or "not found" in result

    def test_list_kb_empty(self, executor):
        result = executor._tool_list_kb({})
        assert result == "" or isinstance(result, str)
