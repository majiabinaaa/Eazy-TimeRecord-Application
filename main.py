import sys
import os
import ctypes
import csv
import math
import sqlite3
from ctypes import wintypes
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QTimer, QPropertyAnimation, QEasingCurve, Property, QRectF, QSize, QPoint
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QStackedWidget, QListWidget,
    QListWidgetItem, QLineEdit, QDialog, QGridLayout, QMessageBox,
    QSystemTrayIcon, QMenu, QComboBox
)
from PySide6.QtGui import (
    QFont, QIcon, QPixmap, QPainter, QColor, QAction,
    QPen, QBrush, QPainterPath, QLinearGradient, QConicalGradient,
    QFontMetrics, QCursor
)

# ──────────────────────────────────────────────
# Database
# ──────────────────────────────────────────────

def _default_data_dir():
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).parent / "data"
    return Path(__file__).parent / "data"

CONFIG_FILE = _default_data_dir().parent / ".timerecord_config.json"

def _load_config():
    if CONFIG_FILE.exists():
        try:
            import json
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def _save_config(cfg):
    try:
        import json
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, indent=2)
    except Exception:
        pass

_config = _load_config()
DB_DIR = Path(_config.get("data_dir", _default_data_dir()))
DB_PATH = DB_DIR / "timerecord.db"

PRESET_COLORS = [
    "#4A90D9", "#50C878", "#FF6B6B", "#FFA500", "#9B59B6",
    "#1ABC9C", "#F39C12", "#E91E63", "#00BCD4", "#8BC34A",
]

# Windows native border constants for frameless resize
WM_NCHITTEST = 0x0084
HTCLIENT = 1
HTLEFT, HTRIGHT = 10, 11
HTTOP, HTTOPLEFT, HTTOPRIGHT = 12, 13, 14
HTBOTTOM, HTBOTTOMLEFT, HTBOTTOMRIGHT = 15, 16, 17
BORDER_WIDTH = 8


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


def format_duration(seconds):
    """Format seconds as a human-readable string with full precision."""
    if seconds < 0:
        seconds = 0
    seconds = int(seconds)
    h, remainder = divmod(seconds, 3600)
    m, s = divmod(remainder, 60)
    parts = []
    if h > 0:
        parts.append(f"{h}h")
    if m > 0 or h > 0:
        parts.append(f"{m}m")
    parts.append(f"{s}s")
    return " ".join(parts)


def _conn():
    DB_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DB_PATH))
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    c.row_factory = sqlite3.Row
    return c


def db_init():
    c = _conn()
    c.executescript("""
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            color TEXT NOT NULL DEFAULT '#4A90D9',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            color TEXT NOT NULL DEFAULT '#4A90D9',
            project_id INTEGER DEFAULT NULL,
            created_at TEXT NOT NULL,
            is_archived INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE SET NULL
        );
        CREATE TABLE IF NOT EXISTS time_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT,
            duration INTEGER NOT NULL DEFAULT 0,
            note TEXT DEFAULT NULL,
            FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
        );
    """)
    for col_info in [
        ("tasks", "project_id", "INTEGER DEFAULT NULL"),
        ("time_records", "note", "TEXT DEFAULT NULL"),
    ]:
        try:
            c.execute(f"ALTER TABLE {col_info[0]} ADD COLUMN {col_info[1]} {col_info[2]}")
        except Exception:
            pass
    c.commit()
    c.close()


# ── Project CRUD ──

def db_all_projects():
    c = _conn()
    rows = c.execute("SELECT * FROM projects ORDER BY created_at ASC").fetchall()
    c.close()
    return [dict(r) for r in rows]

def db_create_project(name, color):
    c = _conn()
    now = datetime.now().isoformat()
    cur = c.execute("INSERT INTO projects (name, color, created_at) VALUES (?,?,?)",
                    (name, color, now))
    c.commit()
    pid = cur.lastrowid
    c.close()
    return pid

def db_update_project(pid, name=None, color=None):
    c = _conn()
    if name:
        c.execute("UPDATE projects SET name=? WHERE id=?", (name, pid))
    if color:
        c.execute("UPDATE projects SET color=? WHERE id=?", (color, pid))
    c.commit()
    c.close()

def db_delete_project(pid):
    c = _conn()
    c.execute("UPDATE tasks SET project_id=NULL WHERE project_id=?", (pid,))
    c.execute("DELETE FROM projects WHERE id=?", (pid,))
    c.commit()
    c.close()

# ── Task CRUD ──

def db_create_task(name, color, project_id=None):
    c = _conn()
    now = datetime.now().isoformat()
    cur = c.execute("INSERT INTO tasks (name, color, project_id, created_at) VALUES (?,?,?,?)",
                    (name, color, project_id, now))
    c.commit()
    tid = cur.lastrowid
    c.close()
    return db_get_task(tid)


def db_get_task(tid):
    c = _conn()
    row = c.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
    c.close()
    return dict(row) if row else None


def db_all_tasks():
    c = _conn()
    rows = c.execute(
        "SELECT * FROM tasks WHERE is_archived=0 ORDER BY created_at DESC").fetchall()
    c.close()
    return [dict(r) for r in rows]


def db_update_task(tid, **kw):
    allowed = {"name", "color", "is_archived", "project_id"}
    updates = {k: v for k, v in kw.items() if k in allowed}
    if not updates:
        return
    c = _conn()
    sets = ", ".join(f"{k}=?" for k in updates)
    c.execute(f"UPDATE tasks SET {sets} WHERE id=?", list(updates.values()) + [tid])
    c.commit()
    c.close()


def db_delete_task(tid):
    c = _conn()
    c.execute("DELETE FROM tasks WHERE id=?", (tid,))
    c.commit()
    c.close()


def db_start_timer(task_id):
    c = _conn()
    now = datetime.now().isoformat()
    cur = c.execute("INSERT INTO time_records (task_id, start_time) VALUES (?,?)",
                    (task_id, now))
    c.commit()
    rid = cur.lastrowid
    c.close()
    return rid


def db_stop_timer(record_id):
    c = _conn()
    row = c.execute("SELECT start_time FROM time_records WHERE id=?",
                    (record_id,)).fetchone()
    if row:
        start = datetime.fromisoformat(row["start_time"])
        duration = int((datetime.now() - start).total_seconds())
        now = datetime.now().isoformat()
        c.execute("UPDATE time_records SET end_time=?, duration=? WHERE id=?",
                  (now, duration, record_id))
    c.commit()
    c.close()
    return row is not None


def db_set_record_note(record_id, note):
    c = _conn()
    c.execute("UPDATE time_records SET note=? WHERE id=?", (note, record_id))
    c.commit()
    c.close()


def db_running_timer():
    c = _conn()
    row = c.execute(
        "SELECT * FROM time_records WHERE end_time IS NULL ORDER BY id DESC LIMIT 1"
    ).fetchone()
    c.close()
    return dict(row) if row else None


def db_task_duration(task_id):
    c = _conn()
    row = c.execute(
        "SELECT COALESCE(SUM(duration),0) as t FROM time_records WHERE task_id=?",
        (task_id,)).fetchone()
    c.close()
    return row["t"]


def db_daily_stats():
    today = datetime.now().strftime("%Y-%m-%d")
    c = _conn()
    rows = c.execute("""
        SELECT t.id, t.name, t.color, COALESCE(SUM(tr.duration),0) as total
        FROM tasks t LEFT JOIN time_records tr ON t.id=tr.task_id AND date(tr.start_time)=?
        WHERE t.is_archived=0 GROUP BY t.id ORDER BY total DESC
    """, (today,)).fetchall()
    c.close()
    return [dict(r) for r in rows]


def db_weekly_stats():
    week_start = (datetime.now() - timedelta(days=datetime.now().weekday())).strftime("%Y-%m-%d")
    c = _conn()
    rows = c.execute("""
        SELECT t.id, t.name, t.color, COALESCE(SUM(tr.duration),0) as total
        FROM tasks t LEFT JOIN time_records tr ON t.id=tr.task_id AND date(tr.start_time)>=?
        WHERE t.is_archived=0 GROUP BY t.id ORDER BY total DESC
    """, (week_start,)).fetchall()
    c.close()
    return [dict(r) for r in rows]


def db_total_stats():
    c = _conn()
    rows = c.execute("""
        SELECT t.id, t.name, t.color, COALESCE(SUM(tr.duration),0) as total
        FROM tasks t LEFT JOIN time_records tr ON t.id=tr.task_id
        WHERE t.is_archived=0 GROUP BY t.id ORDER BY total DESC
    """).fetchall()
    c.close()
    return [dict(r) for r in rows]


def db_heatmap(months=12):
    """Return dict of {date_str: total_seconds} for the last N months."""
    start = (datetime.now() - timedelta(days=months * 30)).strftime("%Y-%m-%d")
    c = _conn()
    rows = c.execute("""
        SELECT date(start_time) as d, COALESCE(SUM(duration),0) as total
        FROM time_records
        WHERE date(start_time) >= ?
        GROUP BY d ORDER BY d ASC
    """, (start,)).fetchall()
    c.close()
    return {r["d"]: r["total"] for r in rows}


def db_timeline(date_str):
    """Return time records for a specific date with task info, ordered by start time."""
    c = _conn()
    rows = c.execute("""
        SELECT tr.id, tr.task_id, t.name, t.color, tr.start_time, tr.end_time,
               tr.duration, tr.note
        FROM time_records tr JOIN tasks t ON tr.task_id = t.id
        WHERE date(tr.start_time) = ?
        ORDER BY tr.start_time ASC
    """, (date_str,)).fetchall()
    c.close()
    return [dict(r) for r in rows]


def db_export_records(segment="total"):
    """Return flat list of time records for CSV export."""
    c = _conn()
    today = datetime.now().strftime("%Y-%m-%d")
    week_start = (datetime.now() - timedelta(days=datetime.now().weekday())).strftime("%Y-%m-%d")
    if segment == "daily":
        cond = f"AND date(tr.start_time)='{today}'"
    elif segment == "weekly":
        cond = f"AND date(tr.start_time)>='{week_start}'"
    else:
        cond = ""
    rows = c.execute(f"""
        SELECT t.name, t.color, tr.start_time, tr.end_time, tr.duration
        FROM time_records tr JOIN tasks t ON tr.task_id=t.id
        WHERE 1=1 {cond} ORDER BY tr.start_time DESC
    """).fetchall()
    c.close()
    return [dict(r) for r in rows]


def db_set_data_dir(new_dir):
    """Change the data directory and migrate existing database files."""
    global DB_DIR, DB_PATH
    new_dir = Path(new_dir)
    if new_dir == DB_DIR:
        return False
    new_dir.mkdir(parents=True, exist_ok=True)
    new_path = new_dir / "timerecord.db"
    if DB_PATH.exists() and not new_path.exists():
        import shutil
        shutil.copy2(str(DB_PATH), str(new_path))
        wal_old = str(DB_PATH) + "-wal"
        shm_old = str(DB_PATH) + "-shm"
        if Path(wal_old).exists():
            shutil.copy2(wal_old, str(new_path) + "-wal")
        if Path(shm_old).exists():
            shutil.copy2(shm_old, str(new_path) + "-shm")
    elif DB_PATH.exists() and new_path.exists():
        pass
    DB_DIR = new_dir
    DB_PATH = new_path
    _config["data_dir"] = str(new_dir)
    _save_config(_config)
    return True


def db_get_data_dir():
    """Return the current data directory path."""
    return str(DB_DIR)


# ──────────────────────────────────────────────
# Theme
# ──────────────────────────────────────────────

STYLE = """
QMainWindow, QDialog, QWidget#centralWidget {
    background-color: #1a1a2e; color: #e0e0e0;
}
QScrollBar:vertical { background-color: #1a1a2e; width: 6px; margin: 0; border-radius: 3px; }
QScrollBar::handle:vertical { background-color: #3a3a5c; min-height: 30px; border-radius: 3px; }
QScrollBar::handle:vertical:hover { background-color: #5a5a8c; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background-color: #1a1a2e; height: 6px; margin: 0; border-radius: 3px; }
QScrollBar::handle:horizontal { background-color: #3a3a5c; min-width: 30px; border-radius: 3px; }
QScrollBar::handle:horizontal:hover { background-color: #5a5a8c; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QPushButton { background-color: #2a2a4a; border: 1px solid #3a3a5c; border-radius: 8px; padding: 8px 18px; color: #e0e0e0; font-weight: bold; }
QPushButton:hover { background-color: #35356a; border-color: #5a5a8c; }
QPushButton:pressed { background-color: #252550; }
QPushButton:disabled { background-color: #1f1f35; color: #555; border-color: #2a2a40; }
QPushButton#primaryBtn { background-color: #4A90D9; border: none; color: #fff; font-weight: 600; }
QPushButton#primaryBtn:hover { background-color: #5aa0e9; }
QPushButton#primaryBtn:disabled { background-color: #2a3a5c; color: #888; }
QPushButton#dangerBtn { background-color: #c0392b; border: none; color: #fff; }
QPushButton#dangerBtn:hover { background-color: #e74c3c; }
QLineEdit { background-color: #12121f; border: 1px solid #3a3a5c; border-radius: 8px; padding: 8px 14px; color: #e0e0e0; selection-background-color: #4A90D9; }
QLineEdit:focus { border-color: #4A90D9; }
QListWidget { background: transparent; border: none; outline: none; padding: 2px; }
QListWidget::item { background-color: #1e1e36; border: 1px solid #2a2a4a; border-radius: 10px; padding: 0px; margin: 3px 0; }
QListWidget::item:hover { background-color: #262650; border-color: #4a4a7a; }
QListWidget::item:selected { background-color: #2a2a55; border-color: #4A90D9; }
QToolTip { background-color: #2a2a4a; color: #e0e0e0; border: 1px solid #4A90D9; border-radius: 6px; padding: 5px 10px; }
QLabel#titleLabel { font-size: 24px; font-weight: 700; color: #ffffff; }
QLabel#subtitleLabel { font-size: 13px; color: #888; }
QLabel#timerDisplay { font-size: 72px; font-weight: 200; color: #ffffff; font-family: "Consolas", "Courier New", monospace; }
QLabel#statValue { font-size: 24px; font-weight: 600; color: #4A90D9; }
QLabel#statLabel { font-size: 12px; color: #888; }
"""


# ──────────────────────────────────────────────
# Dialogs
# ──────────────────────────────────────────────

class TaskDialog(QDialog):
    def __init__(self, parent=None, task_name="", task_color=PRESET_COLORS[0],
                 project_id=None):
        super().__init__(parent)
        self.setWindowTitle("编辑任务" if task_name else "新建任务")
        self.setFixedSize(480, 490)
        self.setModal(True)
        self._color = task_color
        self._project_id = project_id
        self._color_btns = []
        self.setStyleSheet("QDialog { background: #1e1e3a; border-radius: 12px; }")
        self._setup(task_name)

    def _setup(self, task_name):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(14)

        # Header with icon
        hdr = QHBoxLayout()
        icon_lbl = QLabel("📝" if task_name else "➕")
        icon_lbl.setFont(QFont("Segoe UI", 24))
        icon_lbl.setFixedWidth(40)
        hdr.addWidget(icon_lbl)
        title = QLabel("编辑任务" if task_name else "新建任务")
        title.setFont(QFont("Microsoft YaHei", 20, QFont.Bold))
        title.setStyleSheet("color: #ffffff; background: transparent;")
        hdr.addWidget(title)
        hdr.addStretch()
        layout.addLayout(hdr)

        # Name input
        name_lbl = QLabel("任务名称")
        name_lbl.setFont(QFont("Microsoft YaHei", 12))
        name_lbl.setStyleSheet("color: #aaa; background: transparent;")
        layout.addWidget(name_lbl)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("输入任务名称...")
        self.name_edit.setFixedHeight(42)
        self.name_edit.setFont(QFont("Microsoft YaHei", 15))
        self.name_edit.setStyleSheet("""
            QLineEdit { background: #12122a; border: 1px solid #3a3a5c;
                border-radius: 8px; padding: 8px 16px; color: #e0e0e0; }
            QLineEdit:focus { border-color: #4A90D9; }
        """)
        if task_name:
            self.name_edit.setText(task_name)
        layout.addWidget(self.name_edit)

        # Project selector
        proj_lbl = QLabel("所属项目")
        proj_lbl.setFont(QFont("Microsoft YaHei", 12))
        proj_lbl.setStyleSheet("color: #aaa; background: transparent;")
        layout.addWidget(proj_lbl)

        proj_row = QHBoxLayout()
        self._proj_combo = QComboBox()
        self._proj_combo.setFixedHeight(38)
        self._proj_combo.setFont(QFont("Microsoft YaHei", 13))
        self._proj_combo.setStyleSheet("""
            QComboBox { background: #12122a; border: 1px solid #3a3a5c;
                border-radius: 8px; padding: 4px 12px; color: #e0e0e0; }
            QComboBox:hover { border-color: #5a5a8c; }
            QComboBox QAbstractItemView { background: #1f1f38; border: 1px solid #3a3a5c;
                color: #e0e0e0; selection-background-color: #2a2a50; padding: 4px; }
        """)
        self._proj_combo.addItem("无项目", None)
        for p in db_all_projects():
            self._proj_combo.addItem(f"● {p['name']}", p["id"])
        if self._project_id:
            for i in range(self._proj_combo.count()):
                if self._proj_combo.itemData(i) == self._project_id:
                    self._proj_combo.setCurrentIndex(i)
                    break
        proj_row.addWidget(self._proj_combo, 1)
        layout.addLayout(proj_row)

        # Color picker
        color_lbl = QLabel("标签颜色")
        color_lbl.setFont(QFont("Microsoft YaHei", 12))
        color_lbl.setStyleSheet("color: #aaa; background: transparent;")
        layout.addWidget(color_lbl)

        # Color preview bar
        self._preview = QFrame()
        self._preview.setFixedHeight(6)
        self._update_preview()
        layout.addWidget(self._preview)

        grid = QGridLayout()
        grid.setSpacing(10)
        for i, c in enumerate(PRESET_COLORS):
            btn = QPushButton()
            btn.setFixedSize(36, 36)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(c)
            selected = c == self._color
            border_color = "#fff" if selected else "transparent"
            border_width = "3px" if selected else "2px"
            btn.setStyleSheet(f"""
                QPushButton {{ background-color: {c};
                    border: {border_width} solid {border_color}; border-radius: 18px; }}
                QPushButton:hover {{ border-color: #fff; border-width: 3px; }}
            """)
            btn.clicked.connect(lambda checked, clr=c: self._pick(clr))
            grid.addWidget(btn, i // 5, i % 5)
            self._color_btns.append((btn, c))
        layout.addLayout(grid)

        layout.addSpacing(8)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.setSpacing(12)

        cancel = QPushButton("取消")
        cancel.setFixedSize(100, 40)
        cancel.setFont(QFont("Microsoft YaHei", 13))
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.setStyleSheet("""
            QPushButton { background: transparent; border: 1px solid #555;
                border-radius: 8px; color: #ccc; }
            QPushButton:hover { background: #2a2a4a; border-color: #777; }
        """)
        cancel.clicked.connect(self.reject)
        btn_row.addWidget(cancel)

        save = QPushButton("保存")
        save.setFixedSize(100, 40)
        save.setFont(QFont("Microsoft YaHei", 13, QFont.Bold))
        save.setCursor(Qt.PointingHandCursor)
        save.setStyleSheet("""
            QPushButton { background-color: #4A90D9; border: none;
                border-radius: 8px; color: #fff; font-weight: 600; }
            QPushButton:hover { background-color: #5aa0e9; }
            QPushButton:pressed { background-color: #3a80c9; }
        """)
        save.clicked.connect(self._save)
        btn_row.addWidget(save)
        layout.addLayout(btn_row)

    def _pick(self, color):
        self._color = color
        self._update_preview()
        for btn, c in self._color_btns:
            selected = c == color
            border_color = "#fff" if selected else "transparent"
            border_width = "3px" if selected else "2px"
            btn.setStyleSheet(f"""
                QPushButton {{ background-color: {c};
                    border: {border_width} solid {border_color}; border-radius: 18px; }}
                QPushButton:hover {{ border-color: #fff; border-width: 3px; }}
            """)

    def _update_preview(self):
        self._preview.setStyleSheet(
            f"background-color: {self._color}; border-radius: 3px;")

    def _save(self):
        if not self.name_edit.text().strip():
            self.name_edit.setStyleSheet(
                "QLineEdit { background: #12122a; border: 2px solid #e74c3c; "
                "border-radius: 8px; padding: 8px 16px; color: #e0e0e0; }")
            return
        self.accept()

    def result(self):
        pid = self._proj_combo.currentData()
        return self.name_edit.text().strip(), self._color, pid


# ──────────────────────────────────────────────
# Custom Title Bar
# ──────────────────────────────────────────────

class TitleBar(QWidget):
    minimizeClicked = Signal()
    maximizeClicked = Signal()
    closeClicked = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedHeight(42)
        self._drag_pos = None
        self._maxed = False
        self.setStyleSheet("TitleBar { background: #0f0f1a; "
                           "border-bottom: 1px solid #2a2a44; border-radius: 0px; }")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 2, 0)
        layout.setSpacing(0)
        icon = QLabel("⏱")
        icon.setFont(QFont("Segoe UI", 15))
        icon.setStyleSheet("color: #4A90D9; background: transparent; border: none;")
        layout.addWidget(icon)
        title = QLabel("TimeRecord")
        title.setFont(QFont("Microsoft YaHei", 11, QFont.Medium))
        title.setStyleSheet("color: #ccc; background: transparent; border: none;")
        layout.addWidget(title)
        layout.addSpacing(8)
        layout.addStretch()

        for kind, slot in [("min", self._on_min), ("max", self._on_max),
                           ("close", self._on_close)]:
            btn = QPushButton()
            btn.setFixedSize(46, 30)
            btn.setCursor(Qt.PointingHandCursor)
            hover_bg = "#c0392b" if kind == "close" else "#2a2a50"
            btn.setStyleSheet("""
                QPushButton { background: transparent; border: none; border-radius: 4px; }
                QPushButton:hover { background: %s; }
            """ % hover_bg)
            btn.setIcon(self._make_title_icon(kind))
            btn.setIconSize(QSize(16, 16))
            btn.clicked.connect(slot)
            layout.addWidget(btn)

    @staticmethod
    def _make_title_icon(kind):
        pix = QPixmap(16, 16)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor("#bbb"), 1.2, c=Qt.RoundCap, j=Qt.RoundJoin)
        p.setPen(pen)
        if kind == "min":
            p.drawLine(3, 11, 13, 11)
        elif kind == "max":
            p.drawRect(3, 3, 10, 10)
        else:
            p.drawLine(3, 3, 13, 13)
            p.drawLine(13, 3, 3, 13)
        p.end()
        return QIcon(pix)

    def _on_min(self): self.minimizeClicked.emit()
    def _on_max(self): self._maxed = not self._maxed; self.maximizeClicked.emit()
    def _on_close(self): self.closeClicked.emit()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPosition().toPoint()

    def mouseMoveEvent(self, e):
        if self._drag_pos and e.buttons() & Qt.LeftButton:
            delta = e.globalPosition().toPoint() - self._drag_pos
            self.window().move(self.window().pos() + delta)
            self._drag_pos = e.globalPosition().toPoint()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.maximizeClicked.emit()


# ──────────────────────────────────────────────
# Timer Panel
# ──────────────────────────────────────────────

class TimerPanel(QWidget):
    start_clicked = Signal(int)
    stop_clicked = Signal()
    task_changed = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._task_id = None
        self._start_dt = None
        self._initial_secs = 0
        self._tasks = []

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(250)
        self._tick_timer.timeout.connect(self._tick)

        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch(2)

        # Task selector
        sel_layout = QHBoxLayout()
        sel_layout.addStretch()
        sel_layout.setSpacing(12)

        sel_lbl = QLabel("选择任务")
        sel_lbl.setFont(QFont("Microsoft YaHei", 13))
        sel_lbl.setStyleSheet("color: #aaa; background: transparent;")
        sel_layout.addWidget(sel_lbl)

        self._task_combo = QComboBox()
        self._task_combo.setFixedWidth(220)
        self._task_combo.setFixedHeight(36)
        self._task_combo.setFont(QFont("Microsoft YaHei", 13))
        self._task_combo.setCursor(Qt.PointingHandCursor)
        self._task_combo.setStyleSheet("""
            QComboBox { background: #1f1f38; border: 1px solid #3a3a5c;
                border-radius: 8px; padding: 4px 12px; color: #e0e0e0; }
            QComboBox:hover { border-color: #5a5a8c; }
            QComboBox:focus { border-color: #4A90D9; }
            QComboBox::drop-down { border: none; width: 28px; }
            QComboBox::down-arrow { image: none; border-left: 5px solid transparent;
                border-right: 5px solid transparent; border-top: 6px solid #aaa; }
            QComboBox QAbstractItemView { background: #1f1f38; border: 1px solid #3a3a5c;
                border-radius: 4px; color: #e0e0e0; selection-background-color: #2a2a50;
                outline: none; padding: 4px; }
        """)
        self._task_combo.currentIndexChanged.connect(self._on_combo_change)
        sel_layout.addWidget(self._task_combo)
        sel_layout.addStretch()
        layout.addLayout(sel_layout)
        layout.addSpacing(20)

        # Task chip — shows selected task with color dot
        self._task_chip = QFrame()
        self._task_chip.setFixedHeight(38)
        self._task_chip.setVisible(False)
        self._task_chip.setStyleSheet(
            "QFrame { background: #1e1e38; border: 1px solid #3a3a5c; "
            "border-radius: 19px; }")
        chip_lo = QHBoxLayout(self._task_chip)
        chip_lo.setContentsMargins(16, 0, 18, 0)
        chip_lo.setSpacing(10)
        self._chip_dot = QFrame()
        self._chip_dot.setFixedSize(12, 12)
        self._chip_dot.setStyleSheet("border-radius: 6px; border: none;")
        chip_lo.addWidget(self._chip_dot)
        self._chip_label = QLabel()
        self._chip_label.setFont(QFont("Microsoft YaHei", 12, QFont.Medium))
        self._chip_label.setStyleSheet("color: #e0e0e0; background: transparent; border: none;")
        chip_lo.addWidget(self._chip_label)
        chip_lo.addStretch()
        chip_wrapper = QHBoxLayout()
        chip_wrapper.addStretch()
        chip_wrapper.addWidget(self._task_chip)
        chip_wrapper.addStretch()
        layout.addLayout(chip_wrapper)
        layout.addSpacing(16)

        self._display = QLabel("00:00:00")
        self._display.setObjectName("timerDisplay")
        self._display.setAlignment(Qt.AlignCenter)
        self._display.setStyleSheet("background: transparent;")
        layout.addWidget(self._display)
        layout.addSpacing(8)

        self._indicator = QFrame()
        self._indicator.setFixedSize(120, 4)
        self._indicator.setStyleSheet(
            "background: #3a3a5c; border-radius: 2px; border: none;")
        row = QHBoxLayout()
        row.addStretch(); row.addWidget(self._indicator); row.addStretch()
        layout.addLayout(row)
        layout.addSpacing(32)

        btn_row = QHBoxLayout()
        btn_row.addStretch(); btn_row.setSpacing(16)

        self._start_btn = QPushButton("▶  开始")
        self._start_btn.setObjectName("primaryBtn")
        self._start_btn.setFixedSize(130, 48)
        self._start_btn.setFont(QFont("Microsoft YaHei", 14, QFont.Medium))
        self._start_btn.setCursor(Qt.PointingHandCursor)
        self._start_btn.clicked.connect(lambda: self.start_clicked.emit(self._task_id))
        self._start_btn.setEnabled(False)
        btn_row.addWidget(self._start_btn)

        self._stop_btn = QPushButton("⏹  停止计时")
        self._stop_btn.setObjectName("dangerBtn")
        self._stop_btn.setFixedSize(160, 52)
        self._stop_btn.setFont(QFont("Microsoft YaHei", 15, QFont.Bold))
        self._stop_btn.setCursor(Qt.PointingHandCursor)
        self._stop_btn.setStyleSheet(
            "QPushButton {"
            "  background-color: #e74c3c;"
            "  border: 2px solid #ff6b6b;"
            "  border-radius: 26px;"
            "  color: #fff;"
            "  font-weight: 700;"
            "  font-size: 15px;"
            "}"
            "QPushButton:hover {"
            "  background-color: #c0392b;"
            "  border-color: #ff4444;"
            "}"
            "QPushButton:pressed {"
            "  background-color: #a93226;"
            "}")
        self._stop_btn.clicked.connect(self.stop_clicked.emit)
        self._stop_btn.setVisible(False)
        btn_row.addWidget(self._stop_btn)

        btn_row.addStretch()
        layout.addLayout(btn_row)
        layout.addSpacing(40)

        # Summary stats
        sum_row = QHBoxLayout()
        sum_row.addStretch(); sum_row.setSpacing(60)
        self._today = self._stat_box("今日", "0m")
        self._week = self._stat_box("本周", "0m")
        self._total = self._stat_box("总计", "0m")
        sum_row.addWidget(self._today)
        sum_row.addWidget(self._week)
        sum_row.addWidget(self._total)
        sum_row.addStretch()
        layout.addLayout(sum_row)
        layout.addStretch(2)

    def _stat_box(self, label, val):
        w = QFrame()
        w.setStyleSheet("QFrame { background: #1e1e36; border: 1px solid #2a2a4a; "
                        "border-radius: 12px; }")
        w.setFixedSize(130, 70)
        vb = QVBoxLayout(w)
        vb.setContentsMargins(0, 10, 0, 8); vb.setSpacing(2); vb.setAlignment(Qt.AlignCenter)
        vl = QLabel(val)
        vl.setObjectName("statValue"); vl.setAlignment(Qt.AlignCenter)
        vl.setStyleSheet("font-size: 24px; font-weight: 600; color: #4A90D9; "
                         "background: transparent; border: none;")
        vb.addWidget(vl)
        ll = QLabel(label)
        ll.setAlignment(Qt.AlignCenter)
        ll.setStyleSheet("font-size: 11px; color: #777; background: transparent; border: none;")
        vb.addWidget(ll)
        w._val_label = vl
        return w

    def refresh_task_list(self, tasks):
        self._tasks = tasks
        self._task_combo.blockSignals(True)
        self._task_combo.clear()
        self._task_combo.addItem("-- 选择任务 --", -1)
        for t in tasks:
            self._task_combo.addItem(f"● {t['name']}", t["id"])
        if self._task_id is None:
            self._task_combo.setCurrentIndex(0)
        else:
            for i in range(self._task_combo.count()):
                if self._task_combo.itemData(i) == self._task_id:
                    self._task_combo.setCurrentIndex(i)
                    break
        self._task_combo.blockSignals(False)

    def _on_combo_change(self, index):
        if index < 0:
            return
        tid = self._task_combo.itemData(index)
        if tid == -1 or tid is None:
            self.clear_task()
            return
        if tid == self._task_id:
            return
        task = next((t for t in self._tasks if t["id"] == tid), None)
        if task:
            self.set_task(task)
            self.task_changed.emit(task)

    def set_task(self, task):
        self._task_id = task["id"]
        color = task.get("color", "#4A90D9")
        self._chip_dot.setStyleSheet(
            f"background: {color}; border-radius: 5px; border: none;")
        self._chip_label.setText(task["name"])
        self._task_chip.setVisible(True)
        self._start_btn.setStyleSheet(
            f"QPushButton {{ background-color: {color}; border: none; "
            f"border-radius: 24px; color: #fff; font-weight: 600; font-size: 14px; }}"
            f"QPushButton:hover {{ background-color: {color}; opacity: 0.9; }}")
        self._start_btn.setEnabled(True)
        self._indicator.setStyleSheet(
            f"background: {color}; border-radius: 2px; border: none;")
        # Sync combo box
        self._task_combo.blockSignals(True)
        for i in range(self._task_combo.count()):
            if self._task_combo.itemData(i) == task["id"]:
                self._task_combo.setCurrentIndex(i)
                break
        self._task_combo.blockSignals(False)

    def clear_task(self):
        self._task_id = None
        self._task_chip.setVisible(False)
        self._start_btn.setStyleSheet("")
        self._start_btn.setObjectName("primaryBtn")
        self._start_btn.setEnabled(False)
        self._indicator.setStyleSheet(
            "background: #3a3a5c; border-radius: 2px; border: none;")
        self._task_combo.blockSignals(True)
        self._task_combo.setCurrentIndex(0)
        self._task_combo.blockSignals(False)

    def is_task_set(self):
        return self._task_id is not None

    def start(self, initial_elapsed=0):
        self._initial_secs = int(initial_elapsed)
        self._start_dt = datetime.now()
        self._tick_timer.start()
        self._start_btn.setVisible(False)
        self._stop_btn.setVisible(True)
        self._indicator.setStyleSheet("background: #50C878; border-radius: 2px; border: none;")
        self._tick()

    def stop(self):
        self._tick_timer.stop()
        self._start_dt = None
        self._initial_secs = 0
        self._display.setText("00:00:00")
        self._start_btn.setVisible(True)
        self._stop_btn.setVisible(False)
        self._indicator.setStyleSheet("background: #3a3a5c; border-radius: 2px; border: none;")

    def _tick(self):
        if self._start_dt is None:
            return
        secs = self._initial_secs + int((datetime.now() - self._start_dt).total_seconds())
        h, m, s = secs // 3600, (secs % 3600) // 60, secs % 60
        self._display.setText(f"{h:02d}:{m:02d}:{s:02d}")

    def update_summary(self, today_s, week_s, total_s):
        for w, v in [(self._today, today_s), (self._week, week_s), (self._total, total_s)]:
            w._val_label.setText(format_duration(v))


# ──────────────────────────────────────────────
# Task List Panel
# ──────────────────────────────────────────────

class TaskListPanel(QWidget):
    task_selected = Signal(int)
    edit_requested = Signal(int)
    delete_requested = Signal(int)
    add_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ignore = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(12)

        hdr = QHBoxLayout()
        t = QLabel("任务列表")
        t.setObjectName("titleLabel")
        t.setFont(QFont("Microsoft YaHei", 18, QFont.Bold))
        t.setStyleSheet("background: transparent;")
        hdr.addWidget(t); hdr.addStretch()

        add = QPushButton("＋ 新建任务")
        add.setFixedSize(140, 40)
        add.setFont(QFont("Microsoft YaHei", 13, QFont.Medium))
        add.setCursor(Qt.PointingHandCursor)
        add.setStyleSheet(
            "QPushButton { background-color: #4A90D9; border: none; "
            "border-radius: 10px; color: #fff; font-weight: 600; }"
            "QPushButton:hover { background-color: #5aa0e9; }"
            "QPushButton:pressed { background-color: #3a80c9; }")
        add.clicked.connect(self.add_requested.emit)
        hdr.addWidget(add)
        layout.addLayout(hdr)

        self._list = QListWidget()
        self._list.setCursor(Qt.PointingHandCursor)
        self._list.itemClicked.connect(self._on_click)
        self._list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout.addWidget(self._list)

        self._empty = QLabel("暂无任务\n点击「+ 新建」创建第一个任务")
        self._empty.setAlignment(Qt.AlignCenter)
        self._empty.setStyleSheet("color: #666; font-size: 14px; padding: 60px 0; background: transparent;")
        self._empty.setVisible(False)
        layout.addWidget(self._empty)
        layout.addStretch()

    def _on_click(self, item):
        if self._ignore:
            return
        self.task_selected.emit(item.data(Qt.UserRole))

    def refresh(self, tasks):
        self._list.clear()
        empty = not tasks
        self._empty.setVisible(empty)
        self._list.setVisible(not empty)
        for tk in tasks:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, tk["id"])
            w = self._make_row(tk)
            item.setSizeHint(w.sizeHint())
            self._list.addItem(item)
            self._list.setItemWidget(item, w)

    def _make_row(self, tk):
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        lo = QHBoxLayout(w)
        lo.setContentsMargins(16, 14, 16, 14); lo.setSpacing(12)

        dot = QFrame()
        dot.setFixedSize(12, 12)
        dot.setStyleSheet(f"background: {tk['color']}; border-radius: 6px; border: none;")
        lo.addWidget(dot)

        info = QVBoxLayout(); info.setSpacing(4)
        nm = QLabel(tk["name"])
        nm.setFont(QFont("Microsoft YaHei", 13, QFont.Medium))
        nm.setStyleSheet("color: #e0e0e0; background: transparent;")
        info.addWidget(nm)
        secs = tk.get("total_duration", 0)
        dur = QLabel(format_duration(secs))
        dur.setStyleSheet("color: #888; font-size: 12px; background: transparent;")
        info.addWidget(dur)
        lo.addLayout(info)
        lo.addStretch()

        tid = tk["id"]

        # Edit button
        edit_btn = QPushButton()
        edit_btn.setFixedSize(36, 36)
        edit_btn.setCursor(Qt.PointingHandCursor)
        edit_btn.setToolTip("编辑任务 — 修改名称或颜色")
        edit_btn.setIcon(self._make_action_icon("edit"))
        edit_btn.setIconSize(QSize(20, 20))
        edit_btn.setStyleSheet(
            "QPushButton { background: transparent; border: 1px solid transparent; "
            "border-radius: 18px; } "
            "QPushButton:hover { background: #2a2a5a; border-color: #5a5a8c; }"
            "QPushButton:pressed { background: #1a1a4a; }")
        edit_btn.clicked.connect(lambda checked, t=tid: self._btn_click(self.edit_requested, t))
        lo.addWidget(edit_btn)

        # Delete button
        del_btn = QPushButton()
        del_btn.setFixedSize(36, 36)
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.setToolTip("删除任务 — 将同时删除相关计时记录")
        del_btn.setIcon(self._make_action_icon("delete"))
        del_btn.setIconSize(QSize(20, 20))
        del_btn.setStyleSheet(
            "QPushButton { background: transparent; border: 1px solid transparent; "
            "border-radius: 18px; } "
            "QPushButton:hover { background: #c0392b; border-color: #e74c3c; }"
            "QPushButton:pressed { background: #a93226; }")
        del_btn.clicked.connect(lambda checked, t=tid: self._btn_click(self.delete_requested, t))
        lo.addWidget(del_btn)
        return w

    @staticmethod
    def _make_action_icon(kind):
        size = 32
        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy = size / 2, size / 2
        if kind == "edit":
            # Pencil icon
            pen = QPen(QColor("#aaa"), 1.8, c=Qt.RoundCap, j=Qt.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            # Pencil shaft (diagonal)
            p.drawLine(6, 26, 21, 11)
            # Pencil tip (triangle)
            p.drawLine(6, 26, 3, 29)
            p.drawLine(6, 26, 8, 29)
            # Eraser top
            p.setPen(QPen(QColor("#ccc"), 2.0, c=Qt.RoundCap))
            p.drawLine(21, 11, 24, 8)
            # Grip lines on pencil
            p.setPen(QPen(QColor("#888"), 1.0))
            p.drawLine(18, 14, 20, 16)
            p.drawLine(15, 17, 17, 19)
        else:
            # Trash / X icon
            pen = QPen(QColor("#ccc"), 2.0, c=Qt.RoundCap, j=Qt.RoundJoin)
            p.setPen(pen)
            p.drawLine(8, 8, 24, 24)
            p.drawLine(24, 8, 8, 24)
        p.end()
        return QIcon(pix)

    def _btn_click(self, signal, task_id):
        self._ignore = True
        signal.emit(task_id)
        QTimer.singleShot(200, self._clear_ignore)

    def _clear_ignore(self):
        self._ignore = False



# ──────────────────────────────────────────────
# Stats Panel
# ──────────────────────────────────────────────

class DonutChart(QWidget):
    """Animated donut ring chart with hover tooltips and smooth transitions."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(280, 280)
        self.setMouseTracking(True)
        self._data = []  # [(name, color, seconds), ...]
        self._total = 0
        self._hover_idx = -1
        self._progress = 1.0
        self._mouse_pos = None
        self._anim = QPropertyAnimation(self, b"donut_progress")
        self._anim.setDuration(750)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    # -- animatable property --
    def _get_donut_progress(self):
        return self._progress

    def _set_donut_progress(self, val):
        self._progress = val
        self.update()

    donut_progress = Property(float, _get_donut_progress, _set_donut_progress)

    def set_data(self, data):
        self._data = [(name, color, secs) for name, color, secs in data if secs > 0]
        self._total = sum(secs for _, _, secs in self._data)
        self._hover_idx = -1
        self._anim.stop()
        self._progress = 0.0
        if self._data:
            self._anim.start()
        self.update()

    def _layout_metrics(self):
        w, h = self.width(), self.height()
        size = min(w, h)
        cx, cy = w / 2, h / 2
        outer_r = size * 0.38
        inner_r = outer_r * 0.55
        return cx, cy, outer_r, inner_r

    def _hit_segment(self, mx, my):
        cx, cy, outer_r, inner_r = self._layout_metrics()
        dx, dy = mx - cx, my - cy
        dist = math.hypot(dx, dy)
        if dist < inner_r - 4 or dist > outer_r + 8:
            return -1
        # atan2(-dy, dx): 0°=right, 90°=top (matches Qt painter coords)
        angle = (math.degrees(math.atan2(-dy, dx)) + 360) % 360
        cursor = 90.0  # draw starts at top, going counter-clockwise
        gap = 2.0
        total_angle = 360 - gap * max(1, len(self._data))
        for i, (_, _, secs) in enumerate(self._data):
            sweep = (secs / self._total) * total_angle if self._total > 0 else 0
            sweep = sweep * self._progress
            if sweep < 0.5:
                cursor += sweep + gap
                continue
            seg_end = (cursor + sweep) % 360
            if cursor <= seg_end:
                if cursor <= angle <= seg_end:
                    return i
            else:
                if angle >= cursor or angle <= seg_end:
                    return i
            cursor = seg_end + gap
        return -1

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        if not self._data:
            p.setPen(QColor("#666"))
            p.setFont(QFont("Microsoft YaHei", 13))
            p.drawText(0, 0, w, h, Qt.AlignCenter, "暂无数据")
            p.end()
            return

        cx, cy, outer_r, inner_r = self._layout_metrics()
        gap = 2.0
        total_angle = 360 - gap * max(1, len(self._data))
        pen_w = max(4, int(outer_r - inner_r))
        cursor = 90.0  # start from top

        for i, (name, color, secs) in enumerate(self._data):
            sweep = (secs / self._total) * total_angle if self._total > 0 else 0
            sweep = sweep * self._progress
            if sweep < 0.5:
                cursor += sweep + gap
                continue

            span = int(sweep * 16)
            hover_boost = 0
            if i == self._hover_idx:
                hover_boost = 8

            r = outer_r + hover_boost
            rect = QRectF(cx - r, cy - r, r * 2, r * 2)

            # shadow / glow for hover
            if hover_boost:
                glow = QPen(QColor(color).lighter(130), pen_w + 4, s=Qt.SolidLine, c=Qt.RoundCap)
                p.setPen(glow)
                p.drawArc(rect, int(cursor * 16), span)

            pen = QPen(QColor(color), pen_w, s=Qt.SolidLine, c=Qt.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawArc(rect, int(cursor * 16), span)
            cursor += sweep + gap

        # ── centre label ──
        p.setPen(QColor("#e0e0e0"))
        p.setFont(QFont("Microsoft YaHei", 12))
        fm = QFontMetrics(p.font())
        total_label = format_duration(int(self._total * self._progress))
        p.drawText(int(cx - 80), int(cy - fm.height() // 2), 160, fm.height(),
                   Qt.AlignCenter, "总计")
        p.setPen(QColor("#ffffff"))
        p.setFont(QFont("Microsoft YaHei", 14, QFont.Bold))
        p.drawText(int(cx - 80), int(cy + 8), 160, 22, Qt.AlignCenter, total_label)

        # ── tooltip ──
        if self._hover_idx >= 0 and self._mouse_pos is not None:
            idx = self._hover_idx
            name, color, secs = self._data[idx]
            p.setFont(QFont("Microsoft YaHei", 11))
            fm = QFontMetrics(p.font())
            tip_text = f"{name}  {format_duration(secs)}"
            tw = fm.horizontalAdvance(tip_text) + 24
            th = fm.height() + 14
            mx, my = self._mouse_pos.x(), self._mouse_pos.y()
            tx = mx + 16
            if tx + tw > w:
                tx = mx - tw - 16
            ty = my - th - 12
            if ty < 4:
                ty = my + 16

            tip_rect = QRectF(tx, ty, tw, th)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#2a2a4a"))
            p.drawRoundedRect(tip_rect, 6, 6)
            p.setPen(QPen(QColor(color), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(tip_rect, 6, 6)
            p.setPen(QColor("#ffffff"))
            p.drawText(tip_rect, Qt.AlignCenter, tip_text)

        p.end()

    def mouseMoveEvent(self, event):
        old = self._hover_idx
        self._mouse_pos = event.position()
        mx, my = self._mouse_pos.x(), self._mouse_pos.y()
        self._hover_idx = self._hit_segment(mx, my)
        if old != self._hover_idx or self._hover_idx >= 0:
            self.update()

    def leaveEvent(self, event):
        if self._hover_idx != -1:
            self._hover_idx = -1
            self.update()


class StatsPanel(QWidget):
    segment_changed = Signal(str)
    export_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._segment = "daily"
        self._export_enabled = True
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(16)

        t = QLabel("统计")
        t.setObjectName("titleLabel")
        t.setFont(QFont("Microsoft YaHei", 18, QFont.Bold))
        t.setStyleSheet("background: transparent;")
        layout.addWidget(t)

        seg_layout = QHBoxLayout(); seg_layout.setSpacing(0)
        self._seg_btns = []
        for text, key in [("今日", "daily"), ("本周", "weekly"), ("总计", "total")]:
            btn = QPushButton(text)
            btn.setFixedHeight(34)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFont(QFont("Microsoft YaHei", 12))
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, k=key: self._switch(k))
            seg_layout.addWidget(btn)
            self._seg_btns.append((btn, key))
        seg_layout.addStretch()

        # Export button
        self._export_btn = QPushButton("📥 导出")
        self._export_btn.setFixedSize(100, 34)
        self._export_btn.setFont(QFont("Microsoft YaHei", 12))
        self._export_btn.setCursor(Qt.PointingHandCursor)
        self._export_btn.setStyleSheet("""
            QPushButton { color: #aaa; background: #1f1f38;
                border: 1px solid #3a3a5c; border-radius: 8px; }
            QPushButton:hover { color: #fff; background: #2a2a4a; border-color: #5a5a8c; }
        """)
        self._export_btn.setToolTip("导出为 CSV 文件")
        self._export_btn.clicked.connect(
            lambda: self.export_requested.emit(self._segment))
        seg_layout.addWidget(self._export_btn)
        layout.addLayout(seg_layout)

        self._chart = DonutChart()
        self._chart.setStyleSheet("background: transparent;")
        layout.addWidget(self._chart, 1)

        hint = QLabel("将鼠标悬停在彩色弧线上查看任务详情")
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet("color: #555; font-size: 12px; background: transparent;")
        layout.addWidget(hint)
        layout.addStretch()
        self._update_seg_style()

    def _switch(self, key):
        self._segment = key
        self._update_seg_style()
        self.segment_changed.emit(key)

    def _update_seg_style(self):
        for btn, key in self._seg_btns:
            if key == self._segment:
                btn.setChecked(True)
                btn.setStyleSheet(
                    "QPushButton { color: #fff; background: #4A90D9; border: none; "
                    "border-radius: 8px; padding: 0 20px; font-weight: 600; }")
            else:
                btn.setChecked(False)
                btn.setStyleSheet(
                    "QPushButton { color: #888; background: #1f1f38; border: none; "
                    "border-radius: 8px; padding: 0 20px; }"
                    "QPushButton:hover { color: #ccc; background: #2a2a4a; }")

    def set_data(self, stats):
        self._chart.set_data([(s["name"], s["color"], s["total"]) for s in stats])



# ──────────────────────────────────────────────
# Heatmap Panel
# ──────────────────────────────────────────────

class HeatmapPanel(QWidget):
    """GitHub-style contribution heatmap — 3×4 month grid with daily cells."""

    COLORS = [
        "#1e1e36",  # 0: no data
        "#0e4429",  # 1: < 0.5h
        "#006d32",  # 2: < 1h
        "#26a641",  # 3: < 2h
        "#39d353",  # 4: < 4h
        "#7ee787",  # 5: >= 4h
    ]

    CELL = 14
    GAP = 3
    STEP = CELL + GAP

    MONTH_NAMES = ["1月","2月","3月","4月","5月","6月",
                   "7月","8月","9月","10月","11月","12月"]
    WEEKDAYS = ["一","二","三","四","五","六","日"]

    _current_year = datetime.now().year

    def __init__(self, parent=None):
        super().__init__(parent)
        self._data = {}
        self._year = self._current_year
        self._hover_date = None
        self._month_geos = []  # [(month, x, y, w, h)]
        self.setMouseTracking(True)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # Header with year navigation
        hdr = QHBoxLayout()
        t = QLabel("活动热力图")
        t.setObjectName("titleLabel")
        t.setFont(QFont("Microsoft YaHei", 18, QFont.Bold))
        t.setStyleSheet("background: transparent;")
        hdr.addWidget(t)
        hdr.addStretch()

        nav_style = """
            QPushButton { background: #1f1f38; border: 1px solid #3a3a5c;
                border-radius: 8px; color: #aaa; padding: 4px 12px; }
            QPushButton:hover { background: #2a2a4a; color: #fff; }
        """
        self._prev_btn = QPushButton("◀ 上一年")
        self._prev_btn.setFont(QFont("Microsoft YaHei", 11))
        self._prev_btn.setCursor(Qt.PointingHandCursor)
        self._prev_btn.setStyleSheet(nav_style)
        self._prev_btn.clicked.connect(self._prev_year)
        hdr.addWidget(self._prev_btn)

        self._year_label = QLabel(str(self._year))
        self._year_label.setFont(QFont("Microsoft YaHei", 16, QFont.Bold))
        self._year_label.setAlignment(Qt.AlignCenter)
        self._year_label.setFixedWidth(70)
        self._year_label.setStyleSheet("color: #fff; background: transparent;")
        hdr.addWidget(self._year_label)

        self._next_btn = QPushButton("下一年 ▶")
        self._next_btn.setFont(QFont("Microsoft YaHei", 11))
        self._next_btn.setCursor(Qt.PointingHandCursor)
        self._next_btn.setStyleSheet(nav_style)
        self._next_btn.clicked.connect(self._next_year)
        hdr.addWidget(self._next_btn)

        hdr.addStretch()
        layout.addLayout(hdr)

        # Legend
        legend = QHBoxLayout()
        legend.addStretch()
        lbl = QLabel("少")
        lbl.setStyleSheet("color: #555; font-size: 10px; background: transparent;")
        legend.addWidget(lbl)
        for c in self.COLORS:
            dot = QFrame()
            dot.setFixedSize(12, 12)
            dot.setStyleSheet(
                f"background: {c}; border-radius: 2px; border: 1px solid #333;")
            legend.addWidget(dot)
        lbl2 = QLabel("多")
        lbl2.setStyleSheet("color: #555; font-size: 10px; background: transparent;")
        legend.addWidget(lbl2)
        legend.addStretch()
        layout.addLayout(legend)

        # Canvas (no scroll needed — 3×4 layout fits vertically)
        from PySide6.QtWidgets import QScrollArea
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollBar:vertical { background: transparent; width: 6px; }"
            "QScrollBar::handle:vertical { background: #3a3a5c; border-radius: 3px; }")
        self._canvas = HeatmapCanvas(self)
        scroll.setWidget(self._canvas)
        layout.addWidget(scroll, 1)

        # Tooltip
        self._tip = QLabel()
        self._tip.setFont(QFont("Microsoft YaHei", 10))
        self._tip.setAlignment(Qt.AlignCenter)
        self._tip.setVisible(False)
        self._tip.setStyleSheet(
            "color: #ccc; background: #2a2a4a; border-radius: 6px; "
            "padding: 4px 12px; border: 1px solid #4A90D9;")
        layout.addWidget(self._tip)

    def _prev_year(self):
        self._year -= 1
        self.load()

    def _next_year(self):
        if self._year < self._current_year:
            self._year += 1
            self.load()

    def load(self):
        self._year_label.setText(str(self._year))
        self._prev_btn.setEnabled(self._year > 2020)
        self._next_btn.setEnabled(self._year < self._current_year)
        self._data = db_heatmap(months=12)
        self._canvas.set_data(self._data, self._year)



class HeatmapCanvas(QWidget):
    """Paints a 3-column × 4-row month grid with daily cells."""

    def __init__(self, panel, parent=None):
        super().__init__(parent)
        self._panel = panel
        self._data = {}
        self._year = datetime.now().year
        self._hover_date = None
        self.setMouseTracking(True)
        self.setMinimumWidth(500)
        self.setStyleSheet("background: transparent;")

    def set_data(self, data, year):
        self._data = data
        self._year = year
        self._hover_date = None
        self._geom_cache = None
        self.updateGeometry()
        self.update()

    def sizeHint(self):
        _, h = self._compute_total()
        return QSize(600, max(h, 300))

    def minimumSizeHint(self):
        return self.sizeHint()

    def _compute_total(self):
        """Return (total_w, total_h) for current layout."""
        w = self.width()
        if w < 100:
            w = 700
        cols = 3
        rows = 4
        S = HeatmapPanel.STEP
        # 5 week-columns + some padding
        month_w = 5 * S + 28
        month_h = 7 * S + 22
        total_w = cols * (month_w + 30) - 30
        total_h = rows * (month_h + 16) + 10
        return total_w, total_h

    def _layout(self):
        """Compute positions for all 12 months in 3×4 grid."""
        w = self.width()
        if w < 100:
            w = 700
        _, total_h = self._compute_total()

        cols = 3
        rows = 4
        S = HeatmapPanel.STEP
        month_w = 5 * S + 28
        month_h = 7 * S + 22
        cell_start_x = 22

        start_x = max(10, (w - (cols * (month_w + 30) - 30)) // 2)
        start_y = 10

        geos = []
        for m in range(12):
            col = m % cols
            row = m // cols
            mx = start_x + col * (month_w + 30)
            my = start_y + row * (month_h + 16)
            geos.append((m + 1, mx, my, month_w, month_h, cell_start_x))
        self._geom_cache = (geos, total_h)
        return geos

    def resizeEvent(self, event):
        self._geom_cache = None
        self.updateGeometry()
        super().resizeEvent(event)

    def _get_cell_rect(self, geos, m_idx, week_col, day_row):
        """Get rect for a specific cell within a month block."""
        _, mx, my, _, mh, cx = geos[m_idx]
        S = HeatmapPanel.STEP
        x = mx + cx + week_col * S
        y = my + 20 + day_row * S
        return QRectF(x, y, HeatmapPanel.CELL, HeatmapPanel.CELL)

    def _date_at_pos(self, mx, my):
        geos = self._layout()
        for idx, (m, gx, gy, gw, gh, cx) in enumerate(geos):
            if gx <= mx <= gx + gw and gy <= my <= gy + gh:
                first = datetime(self._year, m, 1)
                start_wd = first.weekday()  # Mon=0
                days_in_month = (datetime(self._year, m % 12 + 1, 1)
                                 - timedelta(days=1)).day if m < 12 else 31
                for day in range(1, days_in_month + 1):
                    d = datetime(self._year, m, day)
                    wd = d.weekday()
                    week_col = (day + start_wd - 1) // 7
                    rect = self._get_cell_rect(geos, idx, week_col, wd)
                    if rect.contains(mx, my):
                        return d.strftime("%Y-%m-%d")
        return None

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        if not self._data:
            p.setPen(QColor("#555"))
            p.setFont(QFont("Microsoft YaHei", 14))
            p.drawText(0, 0, self.width(), self.height(),
                       Qt.AlignCenter, "暂无数据")
            p.end()
            return

        geos = self._layout()

        for idx, (m, mx, my, gw, gh, cx) in enumerate(geos):
            # Month label
            p.setPen(QColor("#888"))
            p.setFont(QFont("Microsoft YaHei", 11, QFont.Bold))
            p.drawText(int(mx), int(my), int(gw), 18,
                       Qt.AlignHCenter, HeatmapPanel.MONTH_NAMES[m - 1])

            # Weekday labels (tiny, once per row)
            if idx % 3 == 0:
                p.setFont(QFont("Microsoft YaHei", 8))
                p.setPen(QColor("#444"))
                for wd in range(7):
                    y = my + 20 + wd * HeatmapPanel.STEP
                    if wd % 2 == 0:  # only label every other day to save space
                        p.drawText(int(mx + 2), int(y),
                                   int(cx - 4), int(HeatmapPanel.CELL),
                                   Qt.AlignRight | Qt.AlignVCenter,
                                   HeatmapPanel.WEEKDAYS[wd])

            # Cells
            first = datetime(self._year, m, 1)
            start_wd = first.weekday()
            days_in_month = (datetime(self._year, m % 12 + 1, 1)
                             - timedelta(days=1)).day if m < 12 else 31

            for day in range(1, days_in_month + 1):
                d = datetime(self._year, m, day)
                ds = d.strftime("%Y-%m-%d")
                wd = d.weekday()
                week_col = (day + start_wd - 1) // 7
                rect = self._get_cell_rect(geos, idx, week_col, wd)

                secs = self._data.get(ds, 0)
                if secs <= 0:
                    ci = 0
                elif secs < 1800:
                    ci = 1
                elif secs < 3600:
                    ci = 2
                elif secs < 7200:
                    ci = 3
                elif secs < 14400:
                    ci = 4
                else:
                    ci = 5

                color = HeatmapPanel.COLORS[ci]
                if ds == self._hover_date:
                    color = QColor(color).lighter(140).name()

                p.setPen(QPen(QColor("#2a2a44"), 1))
                p.setBrush(QColor(color))
                p.drawRoundedRect(rect, 3, 3)

        p.end()

    def mouseMoveEvent(self, event):
        old = self._hover_date
        mx, my = event.position().x(), event.position().y()
        self._hover_date = self._date_at_pos(mx, my)
        if old != self._hover_date:
            self.update()
        if self._hover_date:
            secs = self._data.get(self._hover_date, 0)
            h, m = secs // 3600, (secs % 3600) // 60
            dur = f"{h}h{m}m" if h > 0 else f"{m}m"
            d = datetime.strptime(self._hover_date, "%Y-%m-%d")
            wd = HeatmapPanel.WEEKDAYS[d.weekday()]
            tip = f"{self._hover_date}  周{wd}   {dur}"
            self._panel._tip.setText(tip)
            self._panel._tip.setVisible(True)
        else:
            self._panel._tip.setVisible(False)

    def leaveEvent(self, event):
        self._hover_date = None
        self.update()
        self._panel._tip.setVisible(False)

    def mousePressEvent(self, event):
        if self._hover_date:
            win = self.window()
            if hasattr(win, 'timeline_page'):
                win.timeline_page._date = self._hover_date
                win.timeline_page.load()
                if hasattr(win, '_go'):
                    win._go(5)  # Switch to timeline page


# ──────────────────────────────────────────────
# Timeline Panel
# ──────────────────────────────────────────────

class TimelinePanel(QWidget):
    """Daily timeline view showing task work sessions as colored time blocks."""

    HOUR_H = 48  # pixels per hour

    def __init__(self, parent=None):
        super().__init__(parent)
        self._date = datetime.now().strftime("%Y-%m-%d")
        self._records = []
        self._dates_with_data = []
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # Header
        hdr = QHBoxLayout()
        t = QLabel("时间线")
        t.setObjectName("titleLabel")
        t.setFont(QFont("Microsoft YaHei", 18, QFont.Bold))
        t.setStyleSheet("background: transparent;")
        hdr.addWidget(t)
        hdr.addStretch()

        # Date picker — shows only dates with records
        self._date_combo = QComboBox()
        self._date_combo.setFixedWidth(200)
        self._date_combo.setFixedHeight(34)
        self._date_combo.setFont(QFont("Microsoft YaHei", 12))
        self._date_combo.setCursor(Qt.PointingHandCursor)
        self._date_combo.setStyleSheet("""
            QComboBox { background: #1f1f38; border: 1px solid #3a3a5c;
                border-radius: 8px; padding: 4px 12px; color: #e0e0e0; }
            QComboBox:hover { border-color: #5a5a8c; }
            QComboBox::drop-down { border: none; width: 26px; }
            QComboBox QAbstractItemView { background: #1f1f38; border: 1px solid #3a3a5c;
                border-radius: 4px; color: #e0e0e0; selection-background-color: #2a2a50;
                outline: none; padding: 4px; }
        """)
        self._date_combo.currentIndexChanged.connect(self._on_date_picked)
        hdr.addWidget(self._date_combo)

        hdr.addSpacing(8)

        # Nav buttons — use content-based sizing with horizontal padding
        btn_style = """
            QPushButton { background: #1f1f38; border: 1px solid #3a3a5c;
                border-radius: 8px; color: #aaa; padding: 4px 12px; }
            QPushButton:hover { background: #2a2a4a; color: #fff; }
        """
        self._prev_btn = QPushButton("前一天")
        self._prev_btn.setFont(QFont("Microsoft YaHei", 11))
        self._prev_btn.setCursor(Qt.PointingHandCursor)
        self._prev_btn.setToolTip("查看前一天的时间线")
        self._prev_btn.setStyleSheet(btn_style)
        self._prev_btn.clicked.connect(self._prev_day)
        hdr.addWidget(self._prev_btn)

        self._next_btn = QPushButton("后一天")
        self._next_btn.setFont(QFont("Microsoft YaHei", 11))
        self._next_btn.setCursor(Qt.PointingHandCursor)
        self._next_btn.setToolTip("查看后一天的时间线")
        self._next_btn.setStyleSheet(btn_style)
        self._next_btn.clicked.connect(self._next_day)
        hdr.addWidget(self._next_btn)

        self._today_btn = QPushButton("今天")
        self._today_btn.setFont(QFont("Microsoft YaHei", 11))
        self._today_btn.setCursor(Qt.PointingHandCursor)
        self._today_btn.setStyleSheet(
            "QPushButton { background: #4A90D9; border: none; border-radius: 8px; "
            "color: #fff; font-weight: 600; }"
            "QPushButton:hover { background: #5aa0e9; }")
        self._today_btn.clicked.connect(self._go_today)
        hdr.addWidget(self._today_btn)
        hdr.addStretch()
        layout.addLayout(hdr)

        # Timeline canvas with mouse hover tracking
        from PySide6.QtWidgets import QScrollArea
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(
            "QScrollArea { background: #1a1a2e; border: none; }"
            "QScrollBar:vertical { background: #1a1a2e; width: 6px; }"
            "QScrollBar::handle:vertical { background: #3a3a5c; border-radius: 3px; }")
        self._canvas = TimelineCanvas(self)
        scroll.setWidget(self._canvas)
        layout.addWidget(scroll, 1)

        # Legend bar — task colors & daily totals
        self._legend = QFrame()
        self._legend.setStyleSheet(
            "QFrame { background: #1e1e36; border-top: 1px solid #2a2a4a; "
            "border-radius: 8px; }")
        self._legend.setMinimumHeight(50)
        self._legend_lo = QHBoxLayout(self._legend)
        self._legend_lo.setContentsMargins(16, 8, 16, 8)
        self._legend_lo.setSpacing(20)
        self._legend_lo.addStretch()
        self._legend_empty = QLabel("暂无记录")
        self._legend_empty.setStyleSheet("color: #555; background: transparent;")
        self._legend_lo.addWidget(self._legend_empty)
        self._legend_lo.addStretch()
        layout.addWidget(self._legend)

        # Tooltip label for hover
        self._tooltip = QLabel()
        self._tooltip.setFont(QFont("Microsoft YaHei", 10))
        self._tooltip.setAlignment(Qt.AlignCenter)
        self._tooltip.setVisible(False)
        self._tooltip.setStyleSheet(
            "color: #ccc; background: #2a2a4a; border-radius: 6px; "
            "padding: 4px 12px; border: 1px solid #4A90D9;")
        layout.addWidget(self._tooltip)

    def _load_dates_with_data(self):
        """Load all dates that have time records for the date picker."""
        self._dates_with_data = []
        try:
            c = _conn()
            rows = c.execute(
                "SELECT DISTINCT date(start_time) as d FROM time_records "
                "ORDER BY d DESC LIMIT 90").fetchall()
            c.close()
            self._dates_with_data = [r["d"] for r in rows]
        except Exception:
            pass

    def _rebuild_date_combo(self):
        self._date_combo.blockSignals(True)
        self._date_combo.clear()
        for ds in self._dates_with_data:
            d = datetime.strptime(ds, "%Y-%m-%d")
            today = datetime.now().strftime("%Y-%m-%d")
            tag = "今天" if ds == today else d.strftime("%m/%d")
            self._date_combo.addItem(f"{ds}  {tag}", ds)
        self._date_combo.insertSeparator(0)
        self._date_combo.insertItem(0, "— 选择有记录的日期 —", "")
        self._date_combo.setCurrentIndex(0)
        self._date_combo.blockSignals(False)

    def _on_date_picked(self, idx):
        if idx <= 0:
            return
        ds = self._date_combo.itemData(idx)
        if ds:
            self._date = ds
            self.load()

    def _prev_day(self):
        d = datetime.strptime(self._date, "%Y-%m-%d") - timedelta(days=1)
        self._date = d.strftime("%Y-%m-%d")
        self._date_combo.blockSignals(True)
        self._date_combo.setCurrentIndex(0)
        self._date_combo.blockSignals(False)
        self.load()

    def _next_day(self):
        d = datetime.strptime(self._date, "%Y-%m-%d") + timedelta(days=1)
        if d <= datetime.now():
            self._date = d.strftime("%Y-%m-%d")
            self._date_combo.blockSignals(True)
            self._date_combo.setCurrentIndex(0)
            self._date_combo.blockSignals(False)
            self.load()

    def _go_today(self):
        self._date = datetime.now().strftime("%Y-%m-%d")
        self._date_combo.blockSignals(True)
        self._date_combo.setCurrentIndex(0)
        self._date_combo.blockSignals(False)
        self.load()

    def load(self):
        self._load_dates_with_data()
        self._rebuild_date_combo()
        self._records = db_timeline(self._date)
        self._canvas.set_records(self._records)

        # Rebuild legend
        self._clear_legend()
        if not self._records:
            self._legend_empty = QLabel("暂无记录")
            self._legend_empty.setStyleSheet("color: #555; background: transparent;")
            self._legend_lo.addWidget(self._legend_empty)
            self._legend_lo.addStretch()
            return

        # Aggregate by task
        tasks = {}  # task_id -> {name, color, total_secs}
        for rec in self._records:
            tid = rec["task_id"]
            if tid not in tasks:
                tasks[tid] = {
                    "name": rec["name"],
                    "color": rec["color"],
                    "total": 0,
                }
            tasks[tid]["total"] += (rec["duration"] or 0)

        for tid, info in tasks.items():
            item = QHBoxLayout()
            item.setSpacing(6)
            dot = QFrame()
            dot.setFixedSize(10, 10)
            dot.setStyleSheet(
                f"background: {info['color']}; border-radius: 5px; border: none;")
            item.addWidget(dot)
            lbl = QLabel()
            h, m = info["total"] // 3600, (info["total"] % 3600) // 60
            dur_str = f"{h}h{m}m" if h > 0 else f"{m}m"
            lbl.setText(f"{info['name']}  {dur_str}")
            lbl.setFont(QFont("Microsoft YaHei", 10))
            lbl.setStyleSheet("color: #ccc; background: transparent;")
            item.addWidget(lbl)
            self._legend_lo.addLayout(item)

        total = sum(info["total"] for info in tasks.values())
        h, m = total // 3600, (total % 3600) // 60
        total_lbl = QLabel(f"合计  {h}h{m}m" if h > 0 else f"合计  {m}m")
        total_lbl.setFont(QFont("Microsoft YaHei", 10, QFont.Bold))
        total_lbl.setStyleSheet("color: #aaa; background: transparent;")
        self._legend_lo.addStretch()
        self._legend_lo.addWidget(total_lbl)

    def _clear_legend(self):
        while self._legend_lo.count():
            item = self._legend_lo.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())

    def _clear_layout(self, lo):
        while lo.count():
            item = lo.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())




class TimelineCanvas(QWidget):
    """Paints the timeline grid and color-only task blocks with hover tracking."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._records = []
        self._hover_idx = -1
        self._panel = parent  # TimelinePanel reference for tooltip
        self.setMouseTracking(True)
        self.setMinimumHeight(TimelinePanel.HOUR_H * 24 + 20)
        self.setMinimumWidth(500)
        self.setStyleSheet("background: transparent;")

    def set_records(self, records):
        self._records = records
        self._hover_idx = -1
        self.update()

    def _block_geometry(self, rec):
        """Return (y1, block_h) in widget coordinates for a record."""
        hh = TimelinePanel.HOUR_H
        start = datetime.fromisoformat(rec["start_time"])
        start_secs = start.hour * 3600 + start.minute * 60 + start.second
        dur = rec["duration"] or 0
        now_secs = (datetime.now().hour * 3600 + datetime.now().minute * 60
                    + datetime.now().second)
        if dur == 0:
            end_secs = now_secs
        else:
            end_secs = start_secs + dur
        y1 = 10 + (start_secs / 3600.0) * hh
        y2 = 10 + (end_secs / 3600.0) * hh
        return y1, max(y2 - y1, 16)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        hh = TimelinePanel.HOUR_H
        content_left = 50
        content_w = w - content_left - 16

        # Hour grid
        p.setFont(QFont("Consolas", 9))
        for hour in range(0, 24):
            y = 10 + hour * hh
            p.setPen(QPen(QColor("#2a2a4a"), 1))
            p.drawLine(content_left, y, w - 16, y)
            p.setPen(QColor("#555"))
            p.drawText(2, y - 8, 42, 16, Qt.AlignRight | Qt.AlignVCenter,
                       f"{hour:02d}:00")
            if hour < 23:
                yh = 10 + (hour + 0.5) * hh
                p.setPen(QPen(QColor("#1e1e30"), 1, Qt.DotLine))
                p.drawLine(content_left, yh, w - 16, yh)

        if not self._records:
            p.setPen(QColor("#555"))
            p.setFont(QFont("Microsoft YaHei", 14))
            p.drawText(0, 0, w, self.height(), Qt.AlignCenter, "暂无记录")
            p.end()
            return

        # Draw blocks — color only, no text
        block_geos = []
        for i, rec in enumerate(self._records):
            y1, block_h = self._block_geometry(rec)
            block_geos.append((y1, block_h))
            color = rec.get("color", "#4A90D9")
            boost = 0
            if i == self._hover_idx:
                boost = 2
                # Highlight border
                p.setPen(QPen(QColor(color).lighter(150), 2))
            else:
                p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            rect = QRectF(content_left + 2, y1 + 1 + boost,
                          content_w - 4, block_h - 2 - boost * 2)
            p.drawRoundedRect(rect, 5, 5)

        # Now line
        now_secs = (datetime.now().hour * 3600 + datetime.now().minute * 60
                    + datetime.now().second)
        for rec in self._records:
            if rec.get("end_time") is None:
                now_y = 10 + (now_secs / 3600.0) * hh
                p.setPen(QPen(QColor("#e74c3c"), 2, Qt.DotLine))
                p.drawLine(content_left, int(now_y), w - 16, int(now_y))
                break

        p.end()
        self._block_geos = block_geos

    def mouseMoveEvent(self, event):
        content_left = 50
        w = self.width()
        content_w = w - content_left - 16
        mx, my = event.position().x(), event.position().y()

        old = self._hover_idx
        self._hover_idx = -1
        for i, rec in enumerate(self._records):
            y1, block_h = self._block_geometry(rec)
            if (content_left <= mx <= content_left + content_w
                    and y1 <= my <= y1 + block_h):
                self._hover_idx = i
                break

        if old != self._hover_idx:
            self.update()
            if self._hover_idx >= 0:
                rec = self._records[self._hover_idx]
                start = datetime.fromisoformat(rec["start_time"])
                dur = rec["duration"] or 0
                if dur == 0:
                    end_str = "进行中"
                else:
                    end_str = (start + timedelta(seconds=dur)).strftime("%H:%M")
                tip = (f"{rec['name']}    {start.strftime('%H:%M')} — {end_str}"
                       f"    {format_duration(dur) if dur > 0 else ''}")
                if rec.get("note"):
                    tip += f"\n📝 {rec['note']}"
                if self._panel:
                    self._panel._tooltip.setText(tip)
                    self._panel._tooltip.setVisible(True)
            else:
                if self._panel:
                    self._panel._tooltip.setVisible(False)

    def leaveEvent(self, event):
        self._hover_idx = -1
        self.update()
        if self._panel:
            self._panel._tooltip.setVisible(False)


# ──────────────────────────────────────────────
# Pomodoro Panel
# ──────────────────────────────────────────────

class PomodoroPanel(QWidget):
    """Pomodoro timer with focus/break cycles."""

    DEFAULT_FOCUS = 25 * 60
    DEFAULT_SHORT_BREAK = 5 * 60
    DEFAULT_LONG_BREAK = 15 * 60
    CYCLES_BEFORE_LONG = 4

    def __init__(self, parent=None):
        super().__init__(parent)
        self._remaining = self.DEFAULT_FOCUS
        self._total = self.DEFAULT_FOCUS
        self._phase = "focus"  # focus | short_break | long_break
        self._cycles_completed = 0
        self._running = False

        self._tick = QTimer(self)
        self._tick.setInterval(1000)
        self._tick.timeout.connect(self._on_tick)

        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch(2)

        # Phase label
        self._phase_lbl = QLabel("🍅 专注时间")
        self._phase_lbl.setAlignment(Qt.AlignCenter)
        self._phase_lbl.setFont(QFont("Microsoft YaHei", 16, QFont.Bold))
        self._phase_lbl.setStyleSheet("color: #e74c3c; background: transparent;")
        layout.addWidget(self._phase_lbl)
        layout.addSpacing(16)

        # Countdown display
        self._display = QLabel(self._fmt_time(self._remaining))
        self._display.setObjectName("timerDisplay")
        self._display.setAlignment(Qt.AlignCenter)
        self._display.setStyleSheet("background: transparent;")
        layout.addWidget(self._display)
        layout.addSpacing(12)

        # Progress bar
        self._progress = QFrame()
        self._progress.setFixedSize(200, 6)
        self._progress.setStyleSheet(
            "background: #2a2a4a; border-radius: 3px; border: none;")
        layout.addWidget(self._progress, alignment=Qt.AlignCenter)
        layout.addSpacing(16)

        # Cycle dots
        dots_layout = QHBoxLayout()
        dots_layout.addStretch()
        self._dots = []
        for i in range(self.CYCLES_BEFORE_LONG):
            dot = QFrame()
            dot.setFixedSize(14, 14)
            dot.setStyleSheet(
                "background: #2a2a4a; border-radius: 7px; border: none;")
            dots_layout.addWidget(dot)
            self._dots.append(dot)
        dots_layout.addStretch()
        layout.addLayout(dots_layout)
        layout.addSpacing(24)

        # Controls
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.setSpacing(16)

        self._start_btn = QPushButton("▶  开始专注")
        self._start_btn.setFixedSize(160, 48)
        self._start_btn.setFont(QFont("Microsoft YaHei", 14, QFont.Medium))
        self._start_btn.setCursor(Qt.PointingHandCursor)
        self._start_btn.setStyleSheet(
            "QPushButton { background-color: #e74c3c; border: none; "
            "border-radius: 24px; color: #fff; font-weight: 600; }"
            "QPushButton:hover { background-color: #c0392b; }")
        self._start_btn.clicked.connect(self._toggle)
        btn_row.addWidget(self._start_btn)

        self._reset_btn = QPushButton("↺  重置")
        self._reset_btn.setFixedSize(100, 48)
        self._reset_btn.setFont(QFont("Microsoft YaHei", 13))
        self._reset_btn.setCursor(Qt.PointingHandCursor)
        self._reset_btn.setStyleSheet(
            "QPushButton { background: transparent; border: 1px solid #3a3a5c; "
            "border-radius: 24px; color: #aaa; }"
            "QPushButton:hover { background: #2a2a4a; color: #fff; }")
        self._reset_btn.clicked.connect(self._reset)
        btn_row.addWidget(self._reset_btn)

        btn_row.addStretch()
        layout.addLayout(btn_row)
        layout.addSpacing(40)

        # Summary
        lbl = QLabel(f"每 {self.DEFAULT_FOCUS//60} 分钟专注 + {self.DEFAULT_SHORT_BREAK//60} 分钟休息\n"
                     f"完成 {self.CYCLES_BEFORE_LONG} 轮后进入 {self.DEFAULT_LONG_BREAK//60} 分钟长休息")
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet("color: #555; font-size: 12px; background: transparent;")
        layout.addWidget(lbl)
        layout.addStretch(2)

    def _fmt_time(self, secs):
        m, s = divmod(max(0, secs), 60)
        return f"{m:02d}:{s:02d}"

    def _update_progress(self):
        pct = max(0, self._remaining) / max(1, self._total)
        w = int(200 * pct)
        if self._phase == "focus":
            c = "#e74c3c"
        elif self._phase == "short_break":
            c = "#50C878"
        else:
            c = "#4A90D9"
        self._progress.setStyleSheet(
            f"background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {c},stop:{pct:.2f} {c},"
            f"stop:{pct:.2f} #2a2a4a,stop:1 #2a2a4a); border-radius: 3px; border: none;")

    def _toggle(self):
        if self._running:
            self._pause()
        else:
            self._resume()

    def _pause(self):
        self._running = False
        self._tick.stop()
        self._start_btn.setText("▶  继续")

    def _resume(self):
        self._running = True
        self._tick.start()
        self._start_btn.setText("⏸  暂停")

    def _reset(self):
        self._running = False
        self._tick.stop()
        self._phase = "focus"
        self._remaining = self.DEFAULT_FOCUS
        self._total = self.DEFAULT_FOCUS
        self._cycles_completed = 0
        self._phase_lbl.setText("🍅 专注时间")
        self._phase_lbl.setStyleSheet("color: #e74c3c; background: transparent;")
        self._display.setText(self._fmt_time(self._remaining))
        self._start_btn.setText("▶  开始专注")
        self._start_btn.setStyleSheet(
            "QPushButton { background-color: #e74c3c; border: none; "
            "border-radius: 24px; color: #fff; font-weight: 600; }"
            "QPushButton:hover { background-color: #c0392b; }")
        self._update_progress()
        for d in self._dots:
            d.setStyleSheet("background: #2a2a4a; border-radius: 7px; border: none;")

    def _on_tick(self):
        self._remaining -= 1
        self._display.setText(self._fmt_time(self._remaining))
        self._update_progress()

        if self._remaining <= 0:
            self._tick.stop()
            self._running = False
            self._advance_phase()

    def _advance_phase(self):
        if self._phase == "focus":
            self._cycles_completed += 1
            # Update dot
            if self._cycles_completed <= len(self._dots):
                self._dots[self._cycles_completed - 1].setStyleSheet(
                    "background: #e74c3c; border-radius: 7px; border: none;")
            # Determine next break type
            if self._cycles_completed % self.CYCLES_BEFORE_LONG == 0:
                self._phase = "long_break"
                self._remaining = self.DEFAULT_LONG_BREAK
                self._total = self.DEFAULT_LONG_BREAK
                self._phase_lbl.setText("☕ 长休息")
                self._phase_lbl.setStyleSheet("color: #4A90D9; background: transparent;")
            else:
                self._phase = "short_break"
                self._remaining = self.DEFAULT_SHORT_BREAK
                self._total = self.DEFAULT_SHORT_BREAK
                self._phase_lbl.setText("☕ 短休息")
                self._phase_lbl.setStyleSheet("color: #50C878; background: transparent;")
        elif self._phase in ("short_break", "long_break"):
            self._phase = "focus"
            self._remaining = self.DEFAULT_FOCUS
            self._total = self.DEFAULT_FOCUS
            self._phase_lbl.setText("🍅 专注时间")
            self._phase_lbl.setStyleSheet("color: #e74c3c; background: transparent;")
            if self._cycles_completed >= self.CYCLES_BEFORE_LONG * 2:
                self._cycles_completed = 0
                for d in self._dots:
                    d.setStyleSheet("background: #2a2a4a; border-radius: 7px; border: none;")

        self._display.setText(self._fmt_time(self._remaining))
        self._start_btn.setText("▶  开始专注" if self._phase == "focus" else "▶  开始休息")
        c = "#e74c3c" if self._phase == "focus" else ("#50C878" if self._phase == "short_break" else "#4A90D9")
        self._start_btn.setStyleSheet(
            f"QPushButton {{ background-color: {c}; border: none; "
            f"border-radius: 24px; color: #fff; font-weight: 600; }}"
            f"QPushButton:hover {{ background-color: {c}; opacity: 0.9; }}")
        self._update_progress()

        # Flash notification
        self._tray_blink()

    def _tray_blink(self):
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app and hasattr(app, 'alert'):
            pass



# ──────────────────────────────────────────────
# Main Window
# ──────────────────────────────────────────────

class MainWindow(QMainWindow):
    quit_app = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle("TimeRecord")
        self.setMinimumSize(900, 620)
        self.resize(960, 660)
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self._page = 0
        self._nav = []

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)

        self._titlebar = TitleBar(self)
        self._titlebar.closeClicked.connect(self._on_close)
        self._titlebar.minimizeClicked.connect(self.showMinimized)
        self._titlebar.maximizeClicked.connect(self._toggle_max)
        root.addWidget(self._titlebar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0); body.setSpacing(0)
        body.addWidget(self._sidebar())

        cw = QWidget()
        cw.setStyleSheet("background: #1a1a2e;")
        cl = QVBoxLayout(cw)
        cl.setContentsMargins(32, 24, 32, 24); cl.setSpacing(0)

        self._stack = QStackedWidget()
        self._stack.setStyleSheet("background: transparent;")
        self.timer_page = TimerPanel()
        self.task_page = TaskListPanel()
        self.stats_page = StatsPanel()
        self.pomodoro_page = PomodoroPanel()
        self.timeline_page = TimelinePanel()
        self.heatmap_page = HeatmapPanel()
        self._stack.addWidget(self.timer_page)
        self._stack.addWidget(self.task_page)
        self._stack.addWidget(self.stats_page)
        self._stack.addWidget(self.pomodoro_page)
        self._stack.addWidget(self.timeline_page)
        self._stack.addWidget(self.heatmap_page)
        cl.addWidget(self._stack)
        body.addWidget(cw, 1)
        root.addLayout(body, 1)

        self._stack.setCurrentIndex(0)
        self._nav[0].setChecked(True)

        self._setup_tray()

    def _sidebar(self):
        bar = QFrame()
        bar.setFixedWidth(210)
        bar.setStyleSheet("QFrame { background: #14142a; border-right: 1px solid #2a2a4a; }")
        lo = QVBoxLayout(bar)
        lo.setContentsMargins(14, 18, 14, 16); lo.setSpacing(2)

        # Logo
        logo_row = QHBoxLayout()
        logo_icon = QLabel("⏱")
        logo_icon.setFont(QFont("Segoe UI", 18))
        logo_icon.setStyleSheet("color: #4A90D9; background: transparent; border: none;")
        logo_row.addWidget(logo_icon)
        logo_text = QLabel("TimeRecord")
        logo_text.setFont(QFont("Microsoft YaHei", 14, QFont.Bold))
        logo_text.setStyleSheet("color: #e0e0e0; background: transparent; border: none;")
        logo_row.addWidget(logo_text)
        logo_row.addStretch()
        lo.addLayout(logo_row)
        lo.addSpacing(16)

        # Nav buttons
        for icon, text, idx in [("⏱", "计时器", 0), ("📋", "任务", 1),
                                 ("📊", "统计", 2), ("🍅", "番茄钟", 3),
                                 ("🕐", "时间线", 4), ("🔥", "热力图", 5)]:
            btn = QPushButton(f"  {icon}   {text}")
            btn.setFont(QFont("Microsoft YaHei", 12))
            btn.setCursor(Qt.PointingHandCursor)
            btn.setCheckable(True)
            btn.setFixedHeight(44)
            btn.setStyleSheet("""
                QPushButton { text-align: left; padding-left: 14px; background: transparent;
                    border: none; border-radius: 10px; color: #999; font-weight: 500; }
                QPushButton:hover { background: #1e1e40; color: #ddd; }
                QPushButton:checked { background: #222250; color: #5aa0e9; font-weight: 600; }
            """)
            btn.clicked.connect(lambda checked, i=idx: self._go(i))
            lo.addWidget(btn)
            self._nav.append(btn)

        lo.addSpacing(10)
        sep = QFrame(); sep.setFixedHeight(1)
        sep.setStyleSheet("background: #2a2a44; border: none;"); lo.addWidget(sep)
        lo.addSpacing(8)

        # Float window toggle
        self._float_btn = QPushButton("🪟   迷你悬浮窗")
        self._float_btn.setFont(QFont("Microsoft YaHei", 10))
        self._float_btn.setCursor(Qt.PointingHandCursor)
        self._float_btn.setFixedHeight(34)
        self._float_btn.setStyleSheet("""
            QPushButton { text-align: left; padding-left: 14px; background: transparent;
                border: none; border-radius: 8px; color: #888; }
            QPushButton:hover { background: #1e1e40; color: #ddd; }
        """)
        lo.addWidget(self._float_btn)
        lo.addSpacing(4)

        # ── Data storage section ──
        ds_box = QFrame()
        ds_box.setStyleSheet("QFrame { background: #1a1a32; border-radius: 8px; }")
        ds_lo = QVBoxLayout(ds_box)
        ds_lo.setContentsMargins(10, 8, 10, 10)
        ds_lo.setSpacing(4)

        ds_hdr = QHBoxLayout()
        ds_icon = QLabel("💾")
        ds_icon.setFont(QFont("Segoe UI", 11))
        ds_hdr.addWidget(ds_icon)
        ds_title = QLabel("数据存储")
        ds_title.setFont(QFont("Microsoft YaHei", 10, QFont.Bold))
        ds_title.setStyleSheet("color: #aaa; background: transparent;")
        ds_hdr.addWidget(ds_title)
        ds_hdr.addStretch()
        ds_lo.addLayout(ds_hdr)

        self._data_path_label = QLabel(self._shorten_path(db_get_data_dir()))
        self._data_path_label.setFont(QFont("Consolas", 8))
        self._data_path_label.setStyleSheet(
            "color: #777; padding: 2px 4px; background: transparent;")
        self._data_path_label.setWordWrap(True)
        self._data_path_label.setToolTip(db_get_data_dir())
        ds_lo.addWidget(self._data_path_label)

        self._data_path_btn = QPushButton("📂  更改目录")
        self._data_path_btn.setFont(QFont("Microsoft YaHei", 10, QFont.Medium))
        self._data_path_btn.setCursor(Qt.PointingHandCursor)
        self._data_path_btn.setMinimumHeight(32)
        self._data_path_btn.setStyleSheet("""
            QPushButton { text-align: center; background: #2a2a4a;
                border: 1px solid #3a3a5c; border-radius: 6px; color: #bbb;
                padding: 4px 8px; }
            QPushButton:hover { background: #3a3a5c; color: #fff; }
        """)
        self._data_path_btn.clicked.connect(self._change_data_dir)
        ds_lo.addWidget(self._data_path_btn)

        lo.addWidget(ds_box)

        lo.addSpacing(10)

        # Project management button
        self._proj_btn = QPushButton("📁  管理项目")
        self._proj_btn.setFont(QFont("Microsoft YaHei", 10))
        self._proj_btn.setCursor(Qt.PointingHandCursor)
        self._proj_btn.setFixedHeight(34)
        self._proj_btn.setStyleSheet("""
            QPushButton { text-align: left; padding-left: 14px; background: transparent;
                border: none; border-radius: 8px; color: #888; }
            QPushButton:hover { background: #1e1e40; color: #ddd; }
        """)
        lo.addWidget(self._proj_btn)

        lo.addStretch()
        ver = QLabel("v1.0.4")
        ver.setStyleSheet("color: #555; font-size: 11px; padding: 8px 12px; background: transparent;")
        ver.setAlignment(Qt.AlignCenter)
        lo.addWidget(ver)
        return bar

    def _shorten_path(self, path):
        try:
            p = Path(path)
            if len(str(p)) > 30:
                return "..." + str(p)[-27:]
            return str(p)
        except Exception:
            return path

    def _change_data_dir(self):
        from PySide6.QtWidgets import QFileDialog
        new_dir = QFileDialog.getExistingDirectory(
            self, "选择数据存储目录", db_get_data_dir())
        if not new_dir:
            return
        if db_set_data_dir(new_dir):
            self._data_path_label.setText(self._shorten_path(new_dir))
            self._data_path_label.setToolTip(new_dir)
            self._show_message("完成",
                f"数据存储路径已更改\n已有数据已迁移到:\n{new_dir}")

    def _go(self, idx):
        if idx == self._page:
            return
        for i, b in enumerate(self._nav):
            b.setChecked(i == idx)
        self._stack.setCurrentIndex(idx)
        self._page = idx

    def _toggle_max(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _on_close(self):
        self.hide()
        self._tray.showMessage("TimeRecord", "已最小化到系统托盘",
                               QSystemTrayIcon.Information, 2000)

    def _setup_tray(self):
        self._tray = QSystemTrayIcon(self)
        self._tray.setToolTip("TimeRecord")
        menu = QMenu()
        menu.addAction("显示主窗口", self._show_from_tray)
        self._float_action = QAction("迷你悬浮窗", self)
        self._float_action.setCheckable(True)
        menu.addAction(self._float_action)
        menu.addSeparator()
        qa = QAction("退出", self)
        qa.triggered.connect(self.quit_app.emit)
        menu.addAction(qa)
        self._tray.setContextMenu(menu)
        self._tray.activated.connect(
            lambda r: r == QSystemTrayIcon.DoubleClick and self._show_from_tray())
        pm = QPixmap(32, 32)
        pm.fill(Qt.transparent)
        pa = QPainter(pm)
        pa.setRenderHint(QPainter.Antialiasing)
        pa.setBrush(QColor("#4A90D9")); pa.setPen(Qt.NoPen)
        pa.drawEllipse(4, 4, 24, 24)
        pa.setBrush(QColor("#1a1a2e"))
        pa.drawEllipse(8, 8, 16, 16)
        pa.setBrush(QColor("#4A90D9"))
        pa.drawEllipse(12, 12, 8, 8)
        pa.end()
        self._tray.setIcon(QIcon(pm))
        self._tray.show()

    def _show_from_tray(self):
        self.show(); self.raise_(); self.activateWindow()

    def nativeEvent(self, eventType, message):
        if sys.platform != "win32":
            return False, None
        try:
            msg = ctypes.cast(int(message), ctypes.POINTER(MSG)).contents
        except Exception:
            return False, None
        if msg.message == WM_NCHITTEST:
            # Use QCursor.pos() to get logical coordinates matching frameGeometry()
            gp = QCursor.pos()
            x, y = gp.x(), gp.y()
            geo = self.frameGeometry()
            left, top = geo.x(), geo.y()
            right, bottom = left + geo.width(), top + geo.height()
            bw = BORDER_WIDTH
            if self.isMaximized():
                bw = 0

            on_left = left <= x < left + bw
            on_right = right - bw <= x <= right
            on_top = top <= y < top + bw
            on_bottom = bottom - bw <= y <= bottom

            if on_top and on_left:
                return True, HTTOPLEFT
            if on_top and on_right:
                return True, HTTOPRIGHT
            if on_bottom and on_left:
                return True, HTBOTTOMLEFT
            if on_bottom and on_right:
                return True, HTBOTTOMRIGHT
            if on_top:
                return True, HTTOP
            if on_bottom:
                return True, HTBOTTOM
            if on_left:
                return True, HTLEFT
            if on_right:
                return True, HTRIGHT
            return True, HTCLIENT
        return False, None

    def _show_message(self, title, msg):
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        dlg.setFixedSize(380, 160)
        dlg.setModal(True)
        dlg.setStyleSheet("QDialog { background: #1e1e3a; border-radius: 12px; }")
        lo = QVBoxLayout(dlg)
        lo.setContentsMargins(28, 24, 28, 20)
        lo.setSpacing(16)
        icon_lbl = QLabel("✅")
        icon_lbl.setFont(QFont("Segoe UI", 28))
        icon_lbl.setAlignment(Qt.AlignCenter)
        icon_lbl.setStyleSheet("background: transparent;")
        lo.addWidget(icon_lbl)
        lbl = QLabel(msg)
        lbl.setFont(QFont("Microsoft YaHei", 12))
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("color: #ccc; background: transparent;")
        lo.addWidget(lbl)
        ok = QPushButton("确 定")
        ok.setFixedSize(100, 36)
        ok.setFont(QFont("Microsoft YaHei", 12, QFont.Bold))
        ok.setCursor(Qt.PointingHandCursor)
        ok.setStyleSheet(
            "QPushButton { background: #4A90D9; border: none; border-radius: 8px; "
            "color: #fff; } QPushButton:hover { background: #5aa0e9; }")
        ok.clicked.connect(dlg.accept)
        btn_row = QHBoxLayout()
        btn_row.addStretch(); btn_row.addWidget(ok); btn_row.addStretch()
        lo.addLayout(btn_row)
        dlg.exec()

    def _show_confirm(self, title, msg):
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        dlg.setFixedSize(380, 160)
        dlg.setModal(True)
        dlg.setStyleSheet("QDialog { background: #1e1e3a; border-radius: 12px; }")
        lo = QVBoxLayout(dlg)
        lo.setContentsMargins(28, 24, 28, 20)
        lo.setSpacing(16)
        icon_lbl = QLabel("⚠️")
        icon_lbl.setFont(QFont("Segoe UI", 28))
        icon_lbl.setAlignment(Qt.AlignCenter)
        icon_lbl.setStyleSheet("background: transparent;")
        lo.addWidget(icon_lbl)
        lbl = QLabel(msg)
        lbl.setFont(QFont("Microsoft YaHei", 12))
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("color: #ddd; background: transparent;")
        lo.addWidget(lbl)
        btn_row = QHBoxLayout()
        btn_row.addStretch(); btn_row.setSpacing(12)
        no = QPushButton("取 消")
        no.setFixedSize(90, 36)
        no.setFont(QFont("Microsoft YaHei", 12))
        no.setCursor(Qt.PointingHandCursor)
        no.setStyleSheet(
            "QPushButton { background: transparent; border: 1px solid #555; "
            "border-radius: 8px; color: #ccc; } QPushButton:hover { background: #2a2a4a; }")
        no.clicked.connect(dlg.reject)
        btn_row.addWidget(no)
        yes = QPushButton("确 定")
        yes.setFixedSize(90, 36)
        yes.setFont(QFont("Microsoft YaHei", 12, QFont.Bold))
        yes.setCursor(Qt.PointingHandCursor)
        yes.setStyleSheet(
            "QPushButton { background: #e74c3c; border: none; border-radius: 8px; "
            "color: #fff; } QPushButton:hover { background: #c0392b; }")
        yes.clicked.connect(dlg.accept)
        btn_row.addWidget(yes)
        btn_row.addStretch()
        lo.addLayout(btn_row)
        return dlg.exec() == QDialog.Accepted

    def _show_note_dialog(self, task_name):
        """Ask for an optional work note after stopping the timer."""
        dlg = QDialog(self)
        dlg.setWindowTitle("记录工作内容")
        dlg.setFixedSize(400, 200)
        dlg.setModal(True)
        dlg.setStyleSheet("QDialog { background: #1e1e3a; border-radius: 12px; }")
        lo = QVBoxLayout(dlg)
        lo.setContentsMargins(28, 24, 28, 16)
        lo.setSpacing(12)
        lbl = QLabel(f"已完成「{task_name}」\n要记录一下刚才做了什么吗？（可选）")
        lbl.setFont(QFont("Microsoft YaHei", 12))
        lbl.setStyleSheet("color: #ccc; background: transparent;")
        lbl.setWordWrap(True)
        lo.addWidget(lbl)
        edit = QLineEdit()
        edit.setPlaceholderText("例如：修复了登录页面 bug...")
        edit.setFixedHeight(36)
        edit.setFont(QFont("Microsoft YaHei", 13))
        edit.setStyleSheet(
            "QLineEdit { background: #12122a; border: 1px solid #3a3a5c; "
            "border-radius: 8px; padding: 4px 12px; color: #e0e0e0; }"
            "QLineEdit:focus { border-color: #4A90D9; }")
        lo.addWidget(edit)
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.setSpacing(12)
        skip = QPushButton("跳过")
        skip.setFixedSize(80, 34)
        skip.setFont(QFont("Microsoft YaHei", 12))
        skip.setCursor(Qt.PointingHandCursor)
        skip.setStyleSheet(
            "QPushButton { background: transparent; border: 1px solid #555; "
            "border-radius: 8px; color: #ccc; } QPushButton:hover { background: #2a2a4a; }")
        skip.clicked.connect(dlg.reject)
        btn_row.addWidget(skip)
        save = QPushButton("保存")
        save.setFixedSize(80, 34)
        save.setFont(QFont("Microsoft YaHei", 12, QFont.Bold))
        save.setCursor(Qt.PointingHandCursor)
        save.setStyleSheet(
            "QPushButton { background: #4A90D9; border: none; border-radius: 8px; "
            "color: #fff; } QPushButton:hover { background: #5aa0e9; }")
        save.clicked.connect(dlg.accept)
        btn_row.addWidget(save)
        btn_row.addStretch()
        lo.addLayout(btn_row)
        if dlg.exec() == QDialog.Accepted:
            return edit.text().strip()
        return ""

    def closeEvent(self, event):
        self._on_close()
        event.ignore()


# ──────────────────────────────────────────────
# Mini Floating Window
# ──────────────────────────────────────────────

class ProjectDialog(QDialog):
    """Dialog to manage projects (create / delete)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("管理项目")
        self.setFixedSize(440, 380)
        self.setModal(True)
        self.setStyleSheet("QDialog { background: #1e1e3a; border-radius: 12px; }")
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(14)

        title = QLabel("📁  管理项目")
        title.setFont(QFont("Microsoft YaHei", 18, QFont.Bold))
        title.setStyleSheet("color: #fff; background: transparent;")
        layout.addWidget(title)

        desc = QLabel("创建项目来归类你的任务")
        desc.setStyleSheet("color: #777; font-size: 12px; background: transparent;")
        layout.addWidget(desc)

        # Create row
        create_row = QHBoxLayout()
        create_row.setSpacing(8)
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("输入项目名称...")
        self._name_edit.setFixedHeight(38)
        self._name_edit.setFont(QFont("Microsoft YaHei", 13))
        self._name_edit.setStyleSheet(
            "QLineEdit { background: #12122a; border: 1px solid #3a3a5c; "
            "border-radius: 8px; padding: 4px 12px; color: #e0e0e0; }"
            "QLineEdit:focus { border-color: #4A90D9; }")
        create_row.addWidget(self._name_edit)
        add_btn = QPushButton("创建")
        add_btn.setMinimumWidth(70)
        add_btn.setFixedHeight(38)
        add_btn.setFont(QFont("Microsoft YaHei", 12, QFont.Bold))
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.setStyleSheet(
            "QPushButton { background: #4A90D9; border: none; border-radius: 8px; "
            "color: #fff; } QPushButton:hover { background: #5aa0e9; }")
        add_btn.clicked.connect(self._create_project)
        create_row.addWidget(add_btn)
        layout.addLayout(create_row)

        # Project list
        self._list = QListWidget()
        self._list.setStyleSheet(
            "QListWidget { background: transparent; border: none; outline: none; }"
            "QListWidget::item { background: #1e1e36; border: 1px solid #2a2a4a; "
            "border-radius: 8px; margin: 2px 0; color: #ccc; }"
            "QListWidget::item:hover { background: #262650; }")
        self._refresh_list()
        layout.addWidget(self._list)

        # Close
        close_btn = QPushButton("关闭")
        close_btn.setFixedSize(80, 34)
        close_btn.setFont(QFont("Microsoft YaHei", 12))
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setStyleSheet(
            "QPushButton { background: transparent; border: 1px solid #555; "
            "border-radius: 8px; color: #ccc; } QPushButton:hover { background: #2a2a4a; }")
        close_btn.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(); row.addWidget(close_btn)
        layout.addLayout(row)

    def _create_project(self):
        name = self._name_edit.text().strip()
        if not name:
            return
        import random
        color = PRESET_COLORS[hash(name) % len(PRESET_COLORS)]
        db_create_project(name, color)
        self._name_edit.clear()
        self._refresh_list()

    def _refresh_list(self):
        self._list.clear()
        for p in db_all_projects():
            item = QListWidgetItem()
            w = QWidget()
            w.setStyleSheet("background: transparent;")
            h = QHBoxLayout(w)
            h.setContentsMargins(12, 10, 12, 10)
            h.setSpacing(10)
            dot = QFrame()
            dot.setFixedSize(12, 12)
            dot.setStyleSheet(
                f"background: {p['color']}; border-radius: 6px; border: none;")
            h.addWidget(dot)
            lbl = QLabel(p["name"])
            lbl.setFont(QFont("Microsoft YaHei", 13))
            lbl.setStyleSheet("color: #ddd; background: transparent;")
            h.addWidget(lbl)
            h.addStretch()
            del_btn = QPushButton("删除")
            del_btn.setFixedHeight(30)
            del_btn.setMinimumWidth(56)
            del_btn.setFont(QFont("Microsoft YaHei", 10))
            del_btn.setCursor(Qt.PointingHandCursor)
            del_btn.setStyleSheet(
                "QPushButton { background: transparent; border: 1px solid #555; "
                "border-radius: 6px; color: #999; padding: 2px 10px; }"
                "QPushButton:hover { background: #c0392b; color: #fff; border-color: #c0392b; }")
            del_btn.clicked.connect(lambda checked, pid=p["id"]: self._delete_project(pid))
            h.addWidget(del_btn, alignment=Qt.AlignVCenter)
            item.setSizeHint(QSize(0, 46))
            self._list.addItem(item)
            self._list.setItemWidget(item, w)

    def _delete_project(self, pid):
        db_delete_project(pid)
        self._refresh_list()


class FloatWindow(QWidget):
    """Compact always-on-top window showing current task and live timer."""

    restoreRequested = Signal()
    startRequested = Signal()
    stopRequested = Signal()

    def __init__(self):
        super().__init__()
        self._drag_pos = None
        self._running = False
        self.setWindowFlags(
            Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setFixedSize(310, 68)
        self.setStyleSheet(
            "FloatWindow { background: #1a1a2e; border: 1px solid #3a3a5c; "
            "border-radius: 12px; }")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 6, 0)
        layout.setSpacing(8)

        self._dot = QFrame()
        self._dot.setFixedSize(10, 10)
        self._dot.setStyleSheet("background: #555; border-radius: 5px; border: none;")
        layout.addWidget(self._dot)

        self._name = QLabel("未选择任务")
        self._name.setFont(QFont("Microsoft YaHei", 11))
        self._name.setStyleSheet("color: #ccc; background: transparent; border: none;")
        self._name.setMaximumWidth(80)
        layout.addWidget(self._name)

        self._time = QLabel("00:00:00")
        self._time.setFont(QFont("Consolas", 15, QFont.Bold))
        self._time.setStyleSheet("color: #fff; background: transparent; border: none;")
        self._time.setMinimumWidth(105)
        layout.addWidget(self._time)

        # Start/stop toggle
        self._ctrl_btn = QPushButton()
        self._ctrl_btn.setFixedSize(24, 24)
        self._ctrl_btn.setCursor(Qt.PointingHandCursor)
        self._ctrl_btn.setToolTip("开始计时")
        self._ctrl_btn.setIcon(self._make_play_icon())
        self._ctrl_btn.setIconSize(QSize(12, 12))
        self._ctrl_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; }"
            "QPushButton:hover { background: #2a2a4a; border-radius: 12px; }")
        self._ctrl_btn.clicked.connect(self._on_ctrl_click)
        layout.addWidget(self._ctrl_btn)

        # Restore button
        restore_btn = QPushButton()
        restore_btn.setFixedSize(24, 24)
        restore_btn.setCursor(Qt.PointingHandCursor)
        restore_btn.setToolTip("还原主窗口")
        restore_btn.setIcon(self._make_restore_icon())
        restore_btn.setIconSize(QSize(14, 14))
        restore_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; }"
            "QPushButton:hover { background: #2a2a4a; border-radius: 12px; }")
        restore_btn.clicked.connect(self._on_restore)
        layout.addWidget(restore_btn)

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(200)
        self._tick_timer.timeout.connect(self._update_time)

    def _on_ctrl_click(self):
        if self._running:
            self.stopRequested.emit()
        else:
            self.startRequested.emit()

    def set_running(self, running):
        self._running = running
        if running:
            self._ctrl_btn.setToolTip("停止计时")
            self._ctrl_btn.setIcon(self._make_stop_icon())
        else:
            self._ctrl_btn.setToolTip("开始计时")
            self._ctrl_btn.setIcon(self._make_play_icon())

    @staticmethod
    def _make_play_icon():
        pix = QPixmap(12, 12)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#50C878"))
        poly = [QPoint(3, 2), QPoint(10, 6), QPoint(3, 10)]
        p.drawPolygon(poly)
        p.end()
        return QIcon(pix)

    @staticmethod
    def _make_stop_icon():
        pix = QPixmap(12, 12)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#e74c3c"))
        p.drawRect(2, 2, 8, 8)
        p.end()
        return QIcon(pix)

    @staticmethod
    def _make_restore_icon():
        pix = QPixmap(14, 14)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#aaa"), 1.4, c=Qt.RoundCap, j=Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        # Arrow pointing up-left (restore/open)
        p.drawLine(10, 4, 4, 10)
        p.drawLine(4, 10, 4, 5)
        p.drawLine(4, 10, 9, 10)
        p.end()
        return QIcon(pix)

    def _on_restore(self):
        self.hide()
        self.restoreRequested.emit()

    def set_task(self, name, color):
        self._name.setText(name)
        self._dot.setStyleSheet(
            f"background: {color}; border-radius: 5px; border: none;")

    def start(self, elapsed=0):
        self._elapsed = int(elapsed)
        self._start_dt = datetime.now()
        self._tick_timer.start()
        self._update_time()

    def stop(self):
        self._tick_timer.stop()

    def _update_time(self):
        secs = self._elapsed + int((datetime.now() - self._start_dt).total_seconds())
        h, m, s = secs // 3600, (secs % 3600) // 60, secs % 60
        self._time.setText(f"{h:02d}:{m:02d}:{s:02d}")

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPosition().toPoint()

    def mouseMoveEvent(self, e):
        if self._drag_pos and e.buttons() & Qt.LeftButton:
            delta = e.globalPosition().toPoint() - self._drag_pos
            self.move(self.pos() + delta)
            self._drag_pos = e.globalPosition().toPoint()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._on_restore()


# ──────────────────────────────────────────────
# Application
# ──────────────────────────────────────────────

class App:
    def __init__(self):
        db_init()
        self._running_record = None
        self._running_task = None
        self._running_start = None

        self._qapp = QApplication(sys.argv)
        self._qapp.setStyleSheet(STYLE)

        self._win = MainWindow()

        # ── Float window ──
        self._float = FloatWindow()
        self._float.restoreRequested.connect(self._restore_from_float)
        self._float.startRequested.connect(
            lambda: self._start_timer(self._win.timer_page._task_id))
        self._float.stopRequested.connect(
            lambda: self._stop_timer())
        self._win._float_action.triggered.connect(
            lambda checked: self._enter_float_mode() if checked else self._restore_from_float())
        self._win._float_btn.clicked.connect(self._enter_float_mode)
        self._win._proj_btn.clicked.connect(self._manage_projects)

        # ── Wire signals ──
        tp = self._win.task_page
        tp.add_requested.connect(self._add_task)
        tp.edit_requested.connect(self._edit_task)
        tp.delete_requested.connect(self._delete_task)
        tp.task_selected.connect(self._select_task)

        tmr = self._win.timer_page
        tmr.start_clicked.connect(self._start_timer)
        tmr.stop_clicked.connect(self._stop_timer)
        tmr.task_changed.connect(lambda t: self._float.set_task(
            t["name"], t.get("color", "#4A90D9")))

        self._win.stats_page.segment_changed.connect(self._refresh_stats)
        self._win.stats_page.export_requested.connect(self._export_csv)
        self._win.quit_app.connect(self._quit)

        self._refresh_tasks()
        self._refresh_stats("daily")
        self._restore()
        self._win.timeline_page.load()
        self._win.heatmap_page.load()

        # Auto-load timeline/heatmap when user switches to them
        self._win._stack.currentChanged.connect(
            lambda idx: (
                self._win.timeline_page.load() if idx == 4
                else self._win.heatmap_page.load() if idx == 5
                else None))

        self._win.show()
        self._apply_rounded_corners(self._win)

    def _manage_projects(self):
        dlg = ProjectDialog(self._win)
        dlg.exec()
        self._refresh_tasks()

    @staticmethod
    def _apply_rounded_corners(window):
        try:
            DWMWA_WINDOW_CORNER_PREFERENCE = 33
            DWMWCP_ROUND = 2
            hwnd = int(window.winId())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, DWMWA_WINDOW_CORNER_PREFERENCE,
                ctypes.byref(ctypes.c_int(DWMWCP_ROUND)),
                ctypes.sizeof(ctypes.c_int))
        except Exception:
            pass

    def _enter_float_mode(self):
        self._win.hide()
        self._float.show()
        self._win._float_action.setChecked(True)

    def _restore_from_float(self):
        self._float.hide()
        self._win._show_from_tray()
        self._win._float_action.setChecked(False)

    def _refresh_tasks(self):
        tasks = db_all_tasks()
        for t in tasks:
            t["total_duration"] = db_task_duration(t["id"])
        self._win.task_page.refresh(tasks)
        self._win.timer_page.refresh_task_list(tasks)

    def _refresh_stats(self, segment="daily"):
        if segment == "daily":
            stats = db_daily_stats()
        elif segment == "weekly":
            stats = db_weekly_stats()
        else:
            stats = db_total_stats()
        self._win.stats_page.set_data(stats)

        today = sum(s["total"] for s in db_daily_stats())
        week = sum(s["total"] for s in db_weekly_stats())
        total = sum(s["total"] for s in db_total_stats())
        self._win.timer_page.update_summary(today, week, total)

    def _add_task(self):
        dlg = TaskDialog(self._win)
        if dlg.exec():
            name, color, pid = dlg.result()
            db_create_task(name, color, pid)
            self._refresh_tasks()

    def _edit_task(self, task_id):
        task = db_get_task(task_id)
        if not task:
            return
        dlg = TaskDialog(self._win, task_name=task["name"],
                         task_color=task["color"],
                         project_id=task.get("project_id"))
        if dlg.exec():
            name, color, pid = dlg.result()
            db_update_task(task_id, name=name, color=color, project_id=pid)
            self._refresh_tasks()
            if self._win.timer_page._task_id == task_id:
                updated = db_get_task(task_id)
                if updated:
                    self._win.timer_page.set_task(updated)

    def _delete_task(self, task_id):
        if not self._win._show_confirm("确认删除",
                "确定删除此任务？\n相关计时记录也会一并删除。"):
            return
        if self._running_record and self._running_task == task_id:
            self._stop_timer_internal()
        db_delete_task(task_id)
        if self._win.timer_page._task_id == task_id:
            self._win.timer_page.clear_task()
        self._refresh_tasks()

    def _select_task(self, task_id):
        task = db_get_task(task_id)
        if task:
            self._win.timer_page.set_task(task)
            self._float.set_task(task["name"], task.get("color", "#4A90D9"))
            self._win._go(0)

    def _start_timer(self, task_id):
        if self._running_record or task_id is None:
            return
        self._running_record = db_start_timer(task_id)
        self._running_task = task_id
        self._running_start = datetime.now()
        elapsed = (datetime.now() - self._running_start).total_seconds()
        self._win.timer_page.start(elapsed)
        self._float.start(elapsed)
        self._float.set_running(True)

    def _stop_timer(self):
        if not self._running_record:
            return
        task = db_get_task(self._running_task) if self._running_task else None
        task_name = task["name"] if task else ""
        record_id = self._running_record
        self._stop_timer_internal()
        if task_name:
            note = self._win._show_note_dialog(task_name)
            if note:
                db_set_record_note(record_id, note)
        self._refresh_tasks()
        self._refresh_stats()
        self._win.timeline_page.load()
        self._win.heatmap_page.load()

    def _stop_timer_internal(self):
        db_stop_timer(self._running_record)
        self._running_record = None
        self._running_task = None
        self._running_start = None
        self._win.timer_page.stop()
        self._float.stop()
        self._float.set_running(False)

    def _export_csv(self, segment):
        from PySide6.QtWidgets import QFileDialog
        segment_names = {"daily": "今日", "weekly": "本周", "total": "全部"}
        seg_name = segment_names.get(segment, segment)
        default_name = f"TimeRecord_{seg_name}_{datetime.now():%Y%m%d}.csv"
        path, _ = QFileDialog.getSaveFileName(
            self._win, "导出 CSV", default_name,
            "CSV 文件 (*.csv);;所有文件 (*)")
        if not path:
            return
        records = db_export_records(segment)
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(["任务名称", "开始时间", "结束时间", "时长(秒)", "时长"])
            for r in records:
                dur_secs = r["duration"] or 0
                w.writerow([
                    r["name"],
                    r["start_time"] or "",
                    r["end_time"] or "",
                    dur_secs,
                    format_duration(dur_secs),
                ])
        self._win._show_message("导出完成",
            f"已导出 {len(records)} 条记录到:\n{path}")

    def _quit(self):
        if self._running_record:
            self._stop_timer_internal()
        self._win._tray.hide()
        self._qapp.quit()

    def _restore(self):
        running = db_running_timer()
        if not running:
            return
        start = datetime.fromisoformat(running["start_time"])
        elapsed = (datetime.now() - start).total_seconds()
        self._running_record = running["id"]
        self._running_task = running["task_id"]
        self._running_start = start
        task = db_get_task(running["task_id"])
        if task:
            self._win.timer_page.set_task(task)
            self._win.timer_page.start(elapsed)

    def run(self):
        sys.exit(self._qapp.exec())


if __name__ == "__main__":
    App().run()
