"""工具路由测试。"""

import tempfile
from pathlib import Path

import pytest

from wtah.harness import ToolRouter


@pytest.fixture
def router():
    return ToolRouter()


@pytest.fixture
def work_dir():
    d = tempfile.mkdtemp()
    yield Path(d)
    import shutil
    shutil.rmtree(d, ignore_errors=True)


class TestToolRouter:
    def test_register_and_execute(self, router):
        router.register("add", lambda a, b: str(a + b))
        result = router.execute("add", {"a": 2, "b": 3})
        assert "5" in result

    def test_unknown_tool(self, router):
        result = router.execute("nonexistent", {})
        assert "Unknown" in result
        assert "nonexistent" in result

    def test_execute_error(self, router):
        router.register("fail", lambda: 1 / 0)
        result = router.execute("fail", {})
        assert "Error" in result

    def test_file_tools(self, router, work_dir):
        router.register_file_tools(work_dir)
        router.execute("write_file", {"path": "test.txt", "content": "hello"})
        result = router.execute("read_file", {"path": "test.txt"})
        assert "hello" in result

    def test_list_dir(self, router, work_dir):
        (work_dir / "a.txt").write_text("a")
        (work_dir / "b.txt").write_text("b")
        router.register_file_tools(work_dir)
        result = router.execute("list_dir", {"path": "."})
        assert "a.txt" in result
        assert "b.txt" in result

    def test_glob_files(self, router, work_dir):
        (work_dir / "test1.py").write_text("")
        (work_dir / "test2.py").write_text("")
        (work_dir / "test3.txt").write_text("")
        router.register_file_tools(work_dir)
        result = router.execute("glob_files", {"pattern": "*.py"})
        assert "test1.py" in result
        assert "test2.py" in result

    def test_list_tools(self, router):
        router.register("tool1", lambda: "")
        router.register("tool2", lambda: "")
        tools = router.list_tools()
        assert "tool1" in tools
        assert "tool2" in tools
