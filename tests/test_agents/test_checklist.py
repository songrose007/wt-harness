"""功能清单测试。"""

import tempfile
from pathlib import Path

import pytest

from wtah.checklist import FeatureChecklist, FeatureItem, ProgressTracker


@pytest.fixture
def checklist_path():
    d = tempfile.mkdtemp()
    yield Path(d) / "features.json"
    import shutil
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def populated_checklist(checklist_path):
    cl = FeatureChecklist(checklist_path)
    cl.add(FeatureItem(id="f1", description="Feature 1", sprint=1))
    cl.add(FeatureItem(id="f2", description="Feature 2", sprint=2))
    cl.add(FeatureItem(id="f3", description="Feature 3", sprint=1))
    cl.save()
    return cl


class TestFeatureChecklist:
    def test_add_and_retrieve(self, checklist_path):
        cl = FeatureChecklist(checklist_path)
        cl.add(FeatureItem(id="test1", description="Test", sprint=1))
        assert cl.next_pending() is not None
        assert cl.next_pending().id == "test1"

    def test_mark_pass(self, populated_checklist):
        populated_checklist.mark_pass("f1")
        assert populated_checklist.next_pending().id == "f3"  # sprint=1, f3 next

    def test_mark_all_pass(self, populated_checklist):
        populated_checklist.mark_pass("f1")
        populated_checklist.mark_pass("f2")
        populated_checklist.mark_pass("f3")
        assert populated_checklist.all_passed()
        assert populated_checklist.next_pending() is None

    def test_progress(self, populated_checklist):
        assert populated_checklist.progress() == {"total": 3, "passed": 0, "remaining": 3}
        populated_checklist.mark_pass("f1")
        assert populated_checklist.progress()["passed"] == 1

    def test_sorted_by_sprint(self, populated_checklist):
        populated_checklist.mark_pass("f1")
        populated_checklist.mark_pass("f3")
        next_f = populated_checklist.next_pending()
        assert next_f is not None
        assert next_f.sprint == 2  # sprint 1 done, next is sprint 2

    def test_mark_nonexistent(self, populated_checklist):
        with pytest.raises(KeyError):
            populated_checklist.mark_pass("nonexistent")

    def test_persistence(self, checklist_path):
        cl1 = FeatureChecklist(checklist_path)
        cl1.add(FeatureItem(id="p1", description="Persist", sprint=1))
        cl1.save()

        cl2 = FeatureChecklist(checklist_path)
        assert cl2.next_pending().id == "p1"


class TestProgressTracker:
    def test_log_and_read(self):
        import tempfile
        d = tempfile.mkdtemp()
        try:
            tracker = ProgressTracker(Path(d))
            tracker.log("Started work", "f1")
            tracker.log("Completed", "f1")
            assert tracker.last_entry() is not None
            assert "Completed" in tracker.last_entry()
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)

    def test_recent(self):
        import tempfile
        d = tempfile.mkdtemp()
        try:
            tracker = ProgressTracker(Path(d))
            for i in range(15):
                tracker.log(f"Entry {i}")
            assert len(tracker.recent(5)) == 5
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)

    def test_empty_log(self):
        import tempfile
        d = tempfile.mkdtemp()
        try:
            tracker = ProgressTracker(Path(d))
            assert tracker.last_entry() is None
            assert tracker.recent() == []
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)
