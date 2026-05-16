import sys
import os
import ctypes
import math
import sqlite3
from ctypes import wintypes
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QTimer, QPropertyAnimation, QEasingCurve, Property, QRectF, QSize
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QStackedWidget, QListWidget,
    QListWidgetItem, QLineEdit, QDialog, QGridLayout, QMessageBox,
    QSystemTrayIcon, QMenu, QComboBox
)
from PySide6.QtGui import (
    QFont, QIcon, QPixmap, QPainter, QColor, QAction,
    QPen, QBrush, QPainterPath, QLinearGradient, QConicalGradient,
    QFontMetrics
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
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            color TEXT NOT NULL DEFAULT '#4A90D9',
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
    """)
    c.commit()
    c.close()


def db_create_task(name, color):
    c = _conn()
    now = datetime.now().isoformat()
    cur = c.execute("INSERT INTO tasks (name, color, created_at) VALUES (?,?,?)",
                    (name, color, now))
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
    allowed = {"name", "color", "is_archived"}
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
    background-color: #1a1a2e;
    color: #e0e0e0;
}
QScrollBar:vertical {
    background-color: #1a1a2e; width: 6px; margin: 0; border-radius: 3px;
}
QScrollBar::handle:vertical {
    background-color: #3a3a5c; min-height: 30px; border-radius: 3px;
}
QScrollBar::handle:vertical:hover { background-color: #5a5a8c; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal {
    background-color: #1a1a2e; height: 6px; margin: 0; border-radius: 3px;
}
QScrollBar::handle:horizontal {
    background-color: #3a3a5c; min-width: 30px; border-radius: 3px;
}
QScrollBar::handle:horizontal:hover { background-color: #5a5a8c; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QPushButton {
    background-color: #2a2a4a; border: 1px solid #3a3a5c;
    border-radius: 8px; padding: 10px 20px; color: #e0e0e0; font-weight: bold;
}
QPushButton:hover { background-color: #3a3a5c; border-color: #5a5a8c; }
QPushButton:pressed { background-color: #252545; }
QPushButton:disabled { background-color: #1f1f35; color: #555; border-color: #2a2a40; }
QPushButton#primaryBtn {
    background-color: #4A90D9; border: none; color: #fff; font-weight: 600;
}
QPushButton#primaryBtn:hover { background-color: #5aa0e9; }
QPushButton#primaryBtn:disabled { background-color: #2a3a5c; color: #888; }
QPushButton#dangerBtn { background-color: #c0392b; border: none; color: #fff; }
QPushButton#dangerBtn:hover { background-color: #e74c3c; }
QLineEdit {
    background-color: #12121f; border: 1px solid #3a3a5c; border-radius: 6px;
    padding: 8px 12px; color: #e0e0e0; selection-background-color: #4A90D9;
}
QLineEdit:focus { border-color: #4A90D9; }
QListWidget {
    background: transparent; border: none; outline: none; padding: 2px;
}
QListWidget::item {
    background-color: #1f1f38; border: 1px solid transparent;
    border-radius: 10px; padding: 0px; margin: 2px 0;
}
QListWidget::item:hover { background-color: #2a2a4a; border-color: #3a3a5c; }
QListWidget::item:selected { background-color: #2a2a50; border-color: #4A90D9; }
QToolTip {
    background-color: #2a2a4a; color: #e0e0e0;
    border: 1px solid #4A90D9; border-radius: 4px; padding: 4px 8px;
}
QLabel#titleLabel { font-size: 22px; font-weight: 700; color: #ffffff; }
QLabel#subtitleLabel { font-size: 13px; color: #888; }
QLabel#timerDisplay {
    font-size: 72px; font-weight: 200; color: #ffffff;
    font-family: "Consolas", "Courier New", monospace;
}
QLabel#statValue { font-size: 24px; font-weight: 600; color: #4A90D9; }
QLabel#statLabel { font-size: 12px; color: #888; }
"""


# ──────────────────────────────────────────────
# Dialogs
# ──────────────────────────────────────────────

class TaskDialog(QDialog):
    def __init__(self, parent=None, task_name="", task_color=PRESET_COLORS[0]):
        super().__init__(parent)
        self.setWindowTitle("编辑任务" if task_name else "新建任务")
        self.setFixedSize(480, 420)
        self.setModal(True)
        self._color = task_color
        self._color_btns = []
        self.setStyleSheet("QDialog { background: #1e1e3a; border-radius: 12px; }")
        self._setup(task_name)

    def _setup(self, task_name):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(18)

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
        self.name_edit.setFixedHeight(44)
        self.name_edit.setFont(QFont("Microsoft YaHei", 15))
        self.name_edit.setStyleSheet("""
            QLineEdit { background: #12122a; border: 1px solid #3a3a5c;
                border-radius: 8px; padding: 8px 16px; color: #e0e0e0; }
            QLineEdit:focus { border-color: #4A90D9; }
        """)
        if task_name:
            self.name_edit.setText(task_name)
        layout.addWidget(self.name_edit)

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
        return self.name_edit.text().strip(), self._color


# ──────────────────────────────────────────────
# Custom Title Bar
# ──────────────────────────────────────────────

class TitleBar(QWidget):
    minimizeClicked = Signal()
    maximizeClicked = Signal()
    closeClicked = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedHeight(40)
        self._drag_pos = None
        self._maxed = False
        self.setStyleSheet("TitleBar { background: #12121f; border-bottom: 1px solid #2a2a4a; }")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 0, 0)
        layout.setSpacing(0)
        icon = QLabel("⏱")
        icon.setFont(QFont("Segoe UI", 14))
        icon.setStyleSheet("background: transparent; border: none;")
        layout.addWidget(icon)
        layout.addStretch()

        for kind, slot in [("min", self._on_min), ("max", self._on_max),
                           ("close", self._on_close)]:
            btn = QPushButton()
            btn.setFixedSize(46, 30)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet("""
                QPushButton { background: transparent; border: none; }
                QPushButton:hover { background: %s; }
            """ % ("#c0392b" if kind == "close" else "#2a2a4a"))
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
        self._task_chip.setFixedHeight(36)
        self._task_chip.setVisible(False)
        self._task_chip.setStyleSheet(
            "QFrame { background: #1f1f38; border: 1px solid #3a3a5c; "
            "border-radius: 18px; }")
        chip_lo = QHBoxLayout(self._task_chip)
        chip_lo.setContentsMargins(14, 0, 16, 0)
        chip_lo.setSpacing(8)
        self._chip_dot = QFrame()
        self._chip_dot.setFixedSize(10, 10)
        self._chip_dot.setStyleSheet("border-radius: 5px; border: none;")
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
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        vb = QVBoxLayout(w)
        vb.setContentsMargins(0, 0, 0, 0); vb.setSpacing(4); vb.setAlignment(Qt.AlignCenter)
        vl = QLabel(val)
        vl.setObjectName("statValue"); vl.setAlignment(Qt.AlignCenter)
        vl.setStyleSheet("background: transparent;")
        vb.addWidget(vl)
        ll = QLabel(label)
        ll.setObjectName("statLabel"); ll.setAlignment(Qt.AlignCenter)
        ll.setStyleSheet("background: transparent;")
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

    def __init__(self, parent=None):
        super().__init__(parent)
        self._segment = "daily"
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
        self._stack.addWidget(self.timer_page)
        self._stack.addWidget(self.task_page)
        self._stack.addWidget(self.stats_page)
        cl.addWidget(self._stack)
        body.addWidget(cw, 1)
        root.addLayout(body, 1)

        self._stack.setCurrentIndex(0)
        self._nav[0].setChecked(True)

        self._setup_tray()

    def _sidebar(self):
        bar = QFrame()
        bar.setFixedWidth(200)
        bar.setStyleSheet("QFrame { background: #16162b; border-right: 1px solid #2a2a4a; }")
        lo = QVBoxLayout(bar)
        lo.setContentsMargins(12, 16, 12, 16); lo.setSpacing(4)

        logo = QLabel("⏱  TimeRecord")
        logo.setFont(QFont("Microsoft YaHei", 13, QFont.Bold))
        logo.setStyleSheet("color: #e0e0e0; padding: 8px 12px; border: none; background: transparent;")
        lo.addWidget(logo)
        sep = QFrame(); sep.setFixedHeight(1)
        sep.setStyleSheet("background: #2a2a4a; border: none;"); lo.addWidget(sep)
        lo.addSpacing(8)

        for icon, text, idx in [("⏱", "计时器", 0), ("📋", "任务", 1), ("📊", "统计", 2)]:
            btn = QPushButton(f"  {icon}  {text}")
            btn.setFont(QFont("Microsoft YaHei", 12))
            btn.setCursor(Qt.PointingHandCursor)
            btn.setCheckable(True)
            btn.setFixedHeight(42)
            btn.setStyleSheet("""
                QPushButton { text-align: left; padding-left: 12px; background: transparent;
                    border: none; border-radius: 8px; color: #aaa; font-weight: 500; }
                QPushButton:hover { background: #1f1f38; color: #e0e0e0; }
                QPushButton:checked { background: #1f1f38; color: #4A90D9; font-weight: 600; }
            """)
            btn.clicked.connect(lambda checked, i=idx: self._go(i))
            lo.addWidget(btn)
            self._nav.append(btn)

        lo.addSpacing(12)
        sep2 = QFrame(); sep2.setFixedHeight(1)
        sep2.setStyleSheet("background: #2a2a4a; border: none;"); lo.addWidget(sep2)
        lo.addSpacing(10)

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

        lo.addStretch()
        ver = QLabel("v1.0.1")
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
            QMessageBox.information(self, "完成",
                f"数据存储路径已更改，已有数据已迁移到:\n{new_dir}")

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
            x = ctypes.c_int16(msg.lParam & 0xFFFF).value
            y = ctypes.c_int16((msg.lParam >> 16) & 0xFFFF).value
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
            # Explicitly return HTCLIENT to prevent Windows default resize handling
            return True, HTCLIENT
        return False, None

    def closeEvent(self, event):
        self._on_close()
        event.ignore()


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

        # ── Wire signals ──
        tp = self._win.task_page
        tp.add_requested.connect(self._add_task)
        tp.edit_requested.connect(self._edit_task)
        tp.delete_requested.connect(self._delete_task)
        tp.task_selected.connect(self._select_task)

        tmr = self._win.timer_page
        tmr.start_clicked.connect(self._start_timer)
        tmr.stop_clicked.connect(self._stop_timer)

        self._win.stats_page.segment_changed.connect(self._refresh_stats)
        self._win.quit_app.connect(self._quit)

        self._refresh_tasks()
        self._refresh_stats("daily")
        self._restore()

        self._win.show()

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
            name, color = dlg.result()
            db_create_task(name, color)
            self._refresh_tasks()

    def _edit_task(self, task_id):
        task = db_get_task(task_id)
        if not task:
            return
        dlg = TaskDialog(self._win, task_name=task["name"], task_color=task["color"])
        if dlg.exec():
            name, color = dlg.result()
            db_update_task(task_id, name=name, color=color)
            self._refresh_tasks()
            if self._win.timer_page._task_id == task_id:
                updated = db_get_task(task_id)
                if updated:
                    self._win.timer_page.set_task(updated)

    def _delete_task(self, task_id):
        reply = QMessageBox.question(
            self._win, "确认删除", "确定删除此任务？相关计时记录也会删除。",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply != QMessageBox.Yes:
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
            self._win._go(0)

    def _start_timer(self, task_id):
        if self._running_record or task_id is None:
            return
        self._running_record = db_start_timer(task_id)
        self._running_task = task_id
        self._running_start = datetime.now()
        elapsed = (datetime.now() - self._running_start).total_seconds()
        self._win.timer_page.start(elapsed)

    def _stop_timer(self):
        if not self._running_record:
            return
        self._stop_timer_internal()
        self._refresh_tasks()
        self._refresh_stats()

    def _stop_timer_internal(self):
        db_stop_timer(self._running_record)
        self._running_record = None
        self._running_task = None
        self._running_start = None
        self._win.timer_page.stop()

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
