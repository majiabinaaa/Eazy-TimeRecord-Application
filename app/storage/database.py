import sqlite3
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "timerecord.db")


def get_db_path():
    data_dir = os.path.dirname(DB_PATH)
    os.makedirs(data_dir, exist_ok=True)
    return DB_PATH


def get_connection():
    conn = sqlite3.connect(get_db_path())
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            color TEXT NOT NULL DEFAULT '#4A90D9',
            icon TEXT NOT NULL DEFAULT '●',
            created_at TEXT NOT NULL,
            is_archived INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS time_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT,
            duration INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_records_task ON time_records(task_id);
        CREATE INDEX IF NOT EXISTS idx_records_start ON time_records(start_time);
    """)
    conn.commit()
    conn.close()


def create_task(name, color="#4A90D9", icon="●"):
    conn = get_connection()
    now = datetime.now().isoformat()
    cur = conn.execute(
        "INSERT INTO tasks (name, color, icon, created_at) VALUES (?, ?, ?, ?)",
        (name, color, icon, now)
    )
    conn.commit()
    task_id = cur.lastrowid
    conn.close()
    return get_task(task_id)


def get_task(task_id):
    conn = get_connection()
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_all_tasks(include_archived=False):
    conn = get_connection()
    if include_archived:
        rows = conn.execute("SELECT * FROM tasks ORDER BY created_at DESC").fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE is_archived = 0 ORDER BY created_at DESC"
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_task(task_id, **kwargs):
    allowed = {"name", "color", "icon", "is_archived"}
    updates = {k: v for k, v in kwargs.items() if k in allowed}
    if not updates:
        return
    conn = get_connection()
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    values = list(updates.values()) + [task_id]
    conn.execute(f"UPDATE tasks SET {set_clause} WHERE id = ?", values)
    conn.commit()
    conn.close()


def delete_task(task_id):
    conn = get_connection()
    conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()


def start_timer(task_id):
    conn = get_connection()
    now = datetime.now().isoformat()
    cur = conn.execute(
        "INSERT INTO time_records (task_id, start_time) VALUES (?, ?)",
        (task_id, now)
    )
    conn.commit()
    record_id = cur.lastrowid
    conn.close()
    return record_id


def stop_timer(record_id):
    conn = get_connection()
    now = datetime.now().isoformat()
    row = conn.execute(
        "SELECT start_time FROM time_records WHERE id = ?", (record_id,)
    ).fetchone()
    if row:
        start = datetime.fromisoformat(row["start_time"])
        duration = int((datetime.now() - start).total_seconds())
        conn.execute(
            "UPDATE time_records SET end_time = ?, duration = ? WHERE id = ?",
            (now, duration, record_id)
        )
    conn.commit()
    conn.close()


def get_running_timer():
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM time_records WHERE end_time IS NULL ORDER BY id DESC LIMIT 1"
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_task_total_duration(task_id):
    conn = get_connection()
    row = conn.execute(
        "SELECT COALESCE(SUM(duration), 0) as total FROM time_records WHERE task_id = ?",
        (task_id,)
    ).fetchone()
    conn.close()
    return row["total"]


def get_records_for_task(task_id, limit=50):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM time_records WHERE task_id = ? ORDER BY start_time DESC LIMIT ?",
        (task_id, limit)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_daily_stats(date_str=None):
    if date_str is None:
        date_str = datetime.now().strftime("%Y-%m-%d")
    conn = get_connection()
    rows = conn.execute("""
        SELECT t.id, t.name, t.color, COALESCE(SUM(tr.duration), 0) as total
        FROM tasks t
        LEFT JOIN time_records tr ON t.id = tr.task_id
            AND date(tr.start_time) = ?
        WHERE t.is_archived = 0
        GROUP BY t.id
        ORDER BY total DESC
    """, (date_str,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_weekly_stats():
    from datetime import timedelta
    today = datetime.now()
    week_start = (today - timedelta(days=today.weekday())).strftime("%Y-%m-%d")
    conn = get_connection()
    rows = conn.execute("""
        SELECT t.id, t.name, t.color, COALESCE(SUM(tr.duration), 0) as total
        FROM tasks t
        LEFT JOIN time_records tr ON t.id = tr.task_id
            AND date(tr.start_time) >= ?
        WHERE t.is_archived = 0
        GROUP BY t.id
        ORDER BY total DESC
    """, (week_start,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_total_stats():
    conn = get_connection()
    rows = conn.execute("""
        SELECT t.id, t.name, t.color, COALESCE(SUM(tr.duration), 0) as total
        FROM tasks t
        LEFT JOIN time_records tr ON t.id = tr.task_id
        WHERE t.is_archived = 0
        GROUP BY t.id
        ORDER BY total DESC
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]
