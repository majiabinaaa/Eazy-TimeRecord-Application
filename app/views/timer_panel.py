from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame
)
from PySide6.QtGui import QFont

def _fmt_duration(seconds):
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


class TimerPanel(QWidget):
    """Core timer display and control panel."""

    startRequested = Signal(int)
    stopRequested = Signal()
    addTaskRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._start_time = None
        self._initial_elapsed = 0
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(250)
        self._update_timer.timeout.connect(self._tick)
        self._current_task_id = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addStretch(2)

        # Current task label
        self.task_label = QLabel("选择一个任务开始计时")
        self.task_label.setObjectName("subtitleLabel")
        self.task_label.setAlignment(Qt.AlignCenter)
        self.task_label.setFont(QFont("Microsoft YaHei", 13))
        self.task_label.setStyleSheet("color: #888; background: transparent;")
        layout.addWidget(self.task_label)
        layout.addSpacing(16)

        # Timer display
        self.timer_display = QLabel("00:00:00")
        self.timer_display.setObjectName("timerDisplay")
        self.timer_display.setAlignment(Qt.AlignCenter)
        self.timer_display.setStyleSheet("""
            QLabel {
                font-size: 72px;
                font-weight: 200;
                color: #ffffff;
                font-family: "Consolas", "Courier New", monospace;
                background: transparent;
            }
        """)
        layout.addWidget(self.timer_display)
        layout.addSpacing(8)

        # Subtle status indicator
        self.status_indicator = QFrame()
        self.status_indicator.setFixedSize(80, 3)
        self.status_indicator.setStyleSheet(
            "background-color: #3a3a5c; border-radius: 1px; border: none;"
        )
        status_layout = QHBoxLayout()
        status_layout.addStretch()
        status_layout.addWidget(self.status_indicator)
        status_layout.addStretch()
        layout.addLayout(status_layout)

        layout.addSpacing(32)

        # Control buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        btn_layout.setSpacing(16)

        self.start_btn = QPushButton("▶  开始")
        self.start_btn.setObjectName("primaryBtn")
        self.start_btn.setFixedSize(130, 48)
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.setFont(QFont("Microsoft YaHei", 14, QFont.Medium))
        self.start_btn.clicked.connect(self._on_start)
        self.start_btn.setEnabled(False)
        btn_layout.addWidget(self.start_btn)

        self.stop_btn = QPushButton("■  停止")
        self.stop_btn.setObjectName("dangerBtn")
        self.stop_btn.setFixedSize(130, 48)
        self.stop_btn.setCursor(Qt.PointingHandCursor)
        self.stop_btn.setFont(QFont("Microsoft YaHei", 14, QFont.Medium))
        self.stop_btn.clicked.connect(self._on_stop)
        self.stop_btn.setVisible(False)
        btn_layout.addWidget(self.stop_btn)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        layout.addSpacing(40)

        # Stats summary row
        summary_layout = QHBoxLayout()
        summary_layout.addStretch()
        summary_layout.setSpacing(60)

        self.today_label = self._make_stat_widget("今日", "0h 0m")
        summary_layout.addWidget(self.today_label)

        self.week_label = self._make_stat_widget("本周", "0h 0m")
        summary_layout.addWidget(self.week_label)

        self.total_label = self._make_stat_widget("总计", "0h 0m")
        summary_layout.addWidget(self.total_label)

        summary_layout.addStretch()
        layout.addLayout(summary_layout)

        layout.addStretch(2)

    def _make_stat_widget(self, title, value):
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        vbox = QVBoxLayout(w)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(4)
        vbox.setAlignment(Qt.AlignCenter)

        val = QLabel(value)
        val.setObjectName("statValue")
        val.setAlignment(Qt.AlignCenter)
        val.setStyleSheet("font-size: 24px; font-weight: 600; color: #4A90D9; background: transparent;")
        vbox.addWidget(val)

        lbl = QLabel(title)
        lbl.setObjectName("statLabel")
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet("font-size: 12px; color: #888; background: transparent;")
        vbox.addWidget(lbl)

        w._value_label = val
        return w

    def _on_start(self):
        self.startRequested.emit(self._current_task_id)

    def _on_stop(self):
        self.stopRequested.emit()

    def set_current_task(self, task):
        self._current_task_id = task["id"]
        self.task_label.setText(f"正在计时: {task['name']}")
        color = task.get("color", "#4A90D9")
        self.start_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {color};
                border: none;
                border-radius: 24px;
                color: #fff;
                font-weight: 600;
                font-size: 14px;
            }}
            QPushButton:hover {{
                opacity: 0.9;
            }}
        """)
        self.status_indicator.setStyleSheet(
            f"background-color: {color}; border-radius: 1px; border: none;"
        )
        self.start_btn.setEnabled(True)

    def clear_task(self):
        self._current_task_id = None
        self.task_label.setText("选择一个任务开始计时")
        self.start_btn.setObjectName("primaryBtn")
        self.start_btn.setStyleSheet("")
        self.start_btn.setEnabled(False)
        self.status_indicator.setStyleSheet(
            "background-color: #3a3a5c; border-radius: 1px; border: none;"
        )

    def start_timer(self, elapsed=0):
        self._initial_elapsed = elapsed
        self._start_time = datetime.now()
        self._update_timer.start()
        self.start_btn.setVisible(False)
        self.stop_btn.setVisible(True)
        self.status_indicator.setStyleSheet(
            "background-color: #50C878; border-radius: 1px; border: none;"
        )
        self._tick()

    def stop_timer(self):
        self._update_timer.stop()
        self._start_time = None
        self._initial_elapsed = 0
        self.timer_display.setText("00:00:00")
        self.start_btn.setVisible(True)
        self.stop_btn.setVisible(False)
        self.status_indicator.setStyleSheet(
            "background-color: #3a3a5c; border-radius: 1px; border: none;"
        )

    def _tick(self):
        if self._start_time is None:
            return
        total = self._initial_elapsed + int((datetime.now() - self._start_time).total_seconds())
        self.timer_display.setText(_fmt_duration(total))

    def update_summary(self, today_secs, week_secs, total_secs):
        self._update_stat(self.today_label, today_secs)
        self._update_stat(self.week_label, week_secs)
        self._update_stat(self.total_label, total_secs)

    def _update_stat(self, widget, seconds):
        h, m = seconds // 3600, (seconds % 3600) // 60
        text = f"{h}h {m}m" if h > 0 else f"{m}m"
        widget._value_label.setText(text)
