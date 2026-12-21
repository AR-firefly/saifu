"""
存储层 —— SQLite 持久化（标准库，无第三方依赖）。

替代原先 main.py 里的三个内存 dict：
    tasks                  -> 表 tasks
    free_usage_by_client   -> 表 quota
    admin_login_attempts   -> 表 login_attempts

解决的原问题：
  1. Render 免费层 15 分钟休眠即重启，内存任务全部丢失，用户拿到的 task_id 直接 404；
  2. 免费次数记在内存里，重启即清零，等于免费额度可以被无限刷新；
  3. 管理员登录限流记在内存里，重启即失效，暴力破解窗口被反复打开。

线程安全：SQLite 连接 check_same_thread=False + RLock，可被 FastAPI 多协程共用。
"""
import json
import os
import sqlite3
import threading
import time
from datetime import datetime

DATA_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "data"))
DB_PATH = os.environ.get("SAIFU_DB_PATH") or os.path.join(DATA_DIR, "saifu.db")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    task_id    TEXT PRIMARY KEY,
    status     TEXT NOT NULL,
    created_at TEXT NOT NULL,
    result     TEXT,
    error      TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status, created_at);

CREATE TABLE IF NOT EXISTS match_history (
    task_id TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    record TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_match_owner ON match_history(owner);

CREATE TABLE IF NOT EXISTS custom_competitions (
    competition_id TEXT PRIMARY KEY,
    collection TEXT NOT NULL,
    record TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_custom_collection ON custom_competitions(collection);

CREATE TABLE IF NOT EXISTS account_plans (
    owner TEXT NOT NULL,
    plan_id TEXT NOT NULL,
    record TEXT NOT NULL,
    PRIMARY KEY(owner, plan_id)
);

CREATE TABLE IF NOT EXISTS quota (
    client_key TEXT PRIMARY KEY,
    used       INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS login_attempts (
    client_key TEXT PRIMARY KEY,
    count      INTEGER NOT NULL DEFAULT 0,
    reset_at   INTEGER NOT NULL
);
"""


class Storage:
    def __init__(self, db_path: str | None = None):
        self.db_path = db_path or DB_PATH
        self._lock = threading.RLock()
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._conn:
            self._conn.executescript(_SCHEMA)

    # ───────────────────────── 任务 ─────────────────────────

    def list_plans(self, owner):
        with self._lock:
            rows = self._conn.execute("SELECT record FROM account_plans WHERE owner=?", (owner,))
            return [json.loads(row["record"]) for row in rows]

    def save_plan(self, owner, record, only_if_missing=False):
        with self._lock, self._conn:
            operation = "IGNORE" if only_if_missing else "REPLACE"
            self._conn.execute(f"INSERT OR {operation} INTO account_plans VALUES (?, ?, ?)",
                               (owner, record["id"], json.dumps(record, ensure_ascii=False)))

    def delete_plan(self, owner, plan_id):
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM account_plans WHERE owner=? AND plan_id=?", (owner, plan_id))

    def save_match_history(self, owner: str, record: dict):
        with self._lock, self._conn:
            self._conn.execute("INSERT OR REPLACE INTO match_history VALUES (?, ?, ?)",
                               (record["task_id"], owner, json.dumps(record, ensure_ascii=False)))

    def get_match_history(self, owner: str, task_id: str):
        with self._lock:
            row = self._conn.execute("SELECT record FROM match_history WHERE owner=? AND task_id=?",
                                     (owner, task_id)).fetchone()
        return json.loads(row["record"]) if row else None

    def list_match_history(self, owner: str):
        with self._lock:
            rows = self._conn.execute("SELECT record FROM match_history WHERE owner=?", (owner,)).fetchall()
        return [json.loads(row["record"]) for row in rows]

    def save_custom_competitions(self, entries, expected=None, deletes=()):
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            if expected:
                collection, record = expected
                if self.get_custom_competition(collection, record['id']) != record:
                    return False
            self._conn.executemany(
                "INSERT INTO custom_competitions VALUES (?, ?, ?) "
                "ON CONFLICT(competition_id) DO UPDATE SET record=excluded.record",
                [(record['id'], collection, json.dumps(record, ensure_ascii=False)) for collection, record in entries],
            )
            self._conn.executemany("DELETE FROM custom_competitions WHERE collection=? AND competition_id=?", deletes)
        return True

    def list_custom_competitions(self, collection):
        with self._lock:
            rows = self._conn.execute("SELECT record FROM custom_competitions WHERE collection=?", (collection,)).fetchall()
        return [json.loads(row['record']) for row in rows]

    def get_custom_competition(self, collection, competition_id):
        with self._lock:
            row = self._conn.execute("SELECT record FROM custom_competitions WHERE collection=? AND competition_id=?",
                                     (collection, competition_id)).fetchone()
        return json.loads(row['record']) if row else None

    def save_task(self, task_id, status="queued", result=None, error=None, created_at=None):
        created_at = created_at or datetime.now().isoformat()
        result_json = json.dumps(result, ensure_ascii=False) if result is not None else None
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO tasks(task_id, status, created_at, result, error) "
                "VALUES(?,?,?,?,?)",
                (task_id, status, created_at, result_json, error),
            )

    def get_task(self, task_id) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM tasks WHERE task_id=?", (task_id,)
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["result"] = json.loads(d["result"]) if d.get("result") else None
        return d

    def update_status(self, task_id, status, result=None, error=None):
        existing = self.get_task(task_id)
        if existing is None:
            # 任务不存在也照写（幂等 upsert），避免后台任务对未知 task_id 静默失败
            self.save_task(task_id, status=status, result=result, error=error)
            return
        self.save_task(
            task_id,
            status=status,
            result=result if result is not None else existing.get("result"),
            error=error if error is not None else existing.get("error"),
            created_at=existing.get("created_at"),
        )

    def set_result(self, task_id, result):
        self.update_status(task_id, "done", result=result, error=None)

    def set_error(self, task_id, error):
        self.update_status(task_id, "error", error=error)

    def get_queue_position(self, task_id) -> int:
        cur = self.get_task(task_id)
        if not cur or cur.get("status") != "queued":
            return 0
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM tasks WHERE status='queued' AND created_at < ?",
                (cur.get("created_at"),),
            ).fetchone()
        return row["c"] if row else 0

    def delete_old_tasks(self, before_iso: str):
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM tasks WHERE created_at < ?", (before_iso,))

    # ───────────────────────── 配额 ─────────────────────────

    def get_quota(self, client_key) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT used FROM quota WHERE client_key=?", (client_key,)
            ).fetchone()
        return row["used"] if row else 0

    def increment_quota(self, client_key, limit: int) -> tuple[bool, int]:
        """原子判断 + 自增，返回 (是否允许, 已用次数)。"""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO quota(client_key, used, updated_at) VALUES(?,1,?) "
                "ON CONFLICT(client_key) DO UPDATE SET used=used+1, updated_at=excluded.updated_at",
                (client_key, datetime.now().isoformat()),
            )
            row = self._conn.execute(
                "SELECT used FROM quota WHERE client_key=?", (client_key,)
            ).fetchone()
        used = row["used"] if row else 0
        return used <= limit, used

    def reset_quota(self, client_key):
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM quota WHERE client_key=?", (client_key,))

    # ───────────────────── 登录限流 ─────────────────────

    def check_login_attempt(self, client_key, max_attempts: int, window_seconds: int) -> tuple[bool, int]:
        """返回 (是否允许, 需等待秒数)。"""
        now = int(time.time())
        with self._lock:
            row = self._conn.execute(
                "SELECT count, reset_at FROM login_attempts WHERE client_key=?", (client_key,)
            ).fetchone()
        if not row:
            return True, 0
        if row["reset_at"] <= now:
            return True, 0
        if row["count"] >= max_attempts:
            return False, max(row["reset_at"] - now, 1)
        return True, 0

    def record_login_failure(self, client_key, window_seconds: int):
        now = int(time.time())
        reset_at = now + window_seconds
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO login_attempts(client_key, count, reset_at) VALUES(?,1,?) "
                "ON CONFLICT(client_key) DO UPDATE SET "
                "  count = CASE WHEN reset_at <= ? THEN 1 ELSE count + 1 END,"
                "  reset_at = CASE WHEN reset_at <= ? THEN ? ELSE reset_at END",
                (client_key, reset_at, now, now, reset_at),
            )

    def clear_login_failures(self, client_key):
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM login_attempts WHERE client_key=?", (client_key,))

    def close(self):
        with self._lock:
            try:
                self._conn.close()
            except Exception:
                pass


_storage: Storage | None = None


def get_storage() -> Storage:
    global _storage
    if _storage is None:
        _storage = Storage()
    return _storage
