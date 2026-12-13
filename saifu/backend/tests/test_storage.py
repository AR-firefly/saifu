"""存储层测试 —— SQLite 持久化替代内存 dict 的核心行为。"""
import os
import shutil
import tempfile
import unittest

from storage import Storage


class TestTaskStorage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="saifu_test_")
        self.db = os.path.join(self.tmp, "test.db")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_task_lifecycle(self):
        s = Storage(self.db)
        s.save_task("t1", status="queued")
        self.assertEqual(s.get_task("t1")["status"], "queued")

        s.update_status("t1", "processing")
        self.assertEqual(s.get_task("t1")["status"], "processing")

        s.set_result("t1", {"open": [], "summary": "hi"})
        t = s.get_task("t1")
        self.assertEqual(t["status"], "done")
        self.assertEqual(t["result"]["summary"], "hi")

    def test_task_not_found(self):
        s = Storage(self.db)
        self.assertIsNone(s.get_task("nope"))

    def test_persist_across_restart(self):
        """核心：模拟进程重启（新建 Storage 实例连同一 db 文件），任务必须还在。"""
        s1 = Storage(self.db)
        s1.set_result("t1", {"open": [1, 2, 3]})
        s1.close()

        s2 = Storage(self.db)
        t = s2.get_task("t1")
        self.assertEqual(t["status"], "done")
        self.assertEqual(t["result"]["open"], [1, 2, 3])

    def test_queue_position(self):
        s = Storage(self.db)
        s.save_task("a", status="queued", created_at="2026-01-01T00:00:00")
        s.save_task("b", status="queued", created_at="2026-01-02T00:00:00")
        s.save_task("c", status="processing", created_at="2026-01-03T00:00:00")
        self.assertEqual(s.get_queue_position("a"), 0)
        self.assertEqual(s.get_queue_position("b"), 1)  # 前面只有 a
        self.assertEqual(s.get_queue_position("c"), 0)  # processing 不参与排队计数

    def test_delete_old_tasks(self):
        s = Storage(self.db)
        s.save_task("old", status="done", created_at="2026-01-01T00:00:00")
        s.save_task("new", status="done", created_at="2030-01-01T00:00:00")
        s.delete_old_tasks("2026-06-01T00:00:00")
        self.assertIsNone(s.get_task("old"))
        self.assertIsNotNone(s.get_task("new"))


class TestQuota(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="saifu_quota_")
        self.db = os.path.join(self.tmp, "test.db")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_quota_increment_and_limit(self):
        s = Storage(self.db)
        ok1, used1 = s.increment_quota("ip1", 3)
        self.assertTrue(ok1)
        self.assertEqual(used1, 1)

        s.increment_quota("ip1", 3)
        ok3, used3 = s.increment_quota("ip1", 3)
        self.assertTrue(ok3)
        self.assertEqual(used3, 3)

        ok4, used4 = s.increment_quota("ip1", 3)
        self.assertFalse(ok4)  # 超限
        self.assertEqual(used4, 4)

    def test_quota_isolated_by_client(self):
        s = Storage(self.db)
        s.increment_quota("ip1", 3)
        self.assertEqual(s.get_quota("ip2"), 0)


class TestLoginAttempts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="saifu_login_")
        self.db = os.path.join(self.tmp, "test.db")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_login_rate_limit(self):
        s = Storage(self.db)
        for _ in range(5):
            s.record_login_failure("ip", 600)
        allowed, retry = s.check_login_attempt("ip", 5, 600)
        self.assertFalse(allowed)
        self.assertGreaterEqual(retry, 1)

        s.clear_login_failures("ip")
        allowed2, _ = s.check_login_attempt("ip", 5, 600)
        self.assertTrue(allowed2)


if __name__ == "__main__":
    unittest.main()
