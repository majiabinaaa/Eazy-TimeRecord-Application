from PySide6.QtCore import Qt, QSize, Signal
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QStackedWidget,
    QLabel, QPushButton, QFrame, QSystemTrayIcon, QMenu
)
from PySide6.QtGui import QFont, QIcon, QAction

from app.views.title_bar import TitleBar
from app.views.timer_panel import TimerPanel
from app.views.task_list import TaskListPanel
from app.views.stats_panel import StatsPanel
class MainWindow(QMainWindow):
    quitRequested = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle("TimeRecord")
        self.setMinimumSize(900, 620)
        self.resize(960, 660)
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, False)

        self._current_page = 0
        self._nav_buttons = []

        # Central widget
        central = QWidget()
        central.setObjectName("centralWidget")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Title bar
        self.title_bar = TitleBar(self)
        self.title_bar.closeClicked.connect(self._on_close)
        self.title_bar.minimizeClicked.connect(self.showMinimized)
        self.title_bar.maximizeClicked.connect(self._toggle_maximize)
        root.addWidget(self.title_bar)

        # Body: sidebar + content
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        # Sidebar
        self.sidebar = self._create_sidebar()
        body.addWidget(self.sidebar)

        # Content with stacked widget
        content_wrapper = QWidget()
        content_wrapper.setStyleSheet("background-color: #1a1a2e;")
        content_layout = QVBoxLayout(content_wrapper)
        content_layout.setContentsMargins(32, 24, 32, 24)
        content_layout.setSpacing(0)

        self.stacked = QStackedWidget()
        self.stacked.setStyleSheet("background: transparent;")

        self.timer_panel = TimerPanel()
        self.task_panel = TaskListPanel()
        self.stats_panel = StatsPanel()

        self.stacked.addWidget(self.timer_panel)   # index 0
        self.stacked.addWidget(self.task_panel)     # index 1
        self.stacked.addWidget(self.stats_panel)    # index 2

        content_layout.addWidget(self.stacked)
        body.addWidget(content_wrapper, 1)

        root.addLayout(body, 1)

        # System tray
        self._setup_tray()

    def _create_sidebar(self):
        sidebar = QFrame()
        sidebar.setFixedWidth(200)
        sidebar.setStyleSheet("""
            QFrame {
                background-color: #16162b;
                border-right: 1px solid #2a2a4a;
            }
        """)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 16, 12, 16)
        layout.setSpacing(4)

        # Logo area
        logo = QLabel("⏱  TimeRecord")
        logo.setFont(QFont("Microsoft YaHei", 13, QFont.Bold))
        logo.setStyleSheet("color: #e0e0e0; padding: 8px 12px; border: none;")
        layout.addWidget(logo)

        # Separator
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background: #2a2a4a; border: none;")
        layout.addWidget(sep)
        layout.addSpacing(8)

        # Nav items
        nav_items = [
            ("⏱", "计时器", 0),
            ("📋", "任务", 1),
            ("📊", "统计", 2),
        ]

        for icon, text, page_idx in nav_items:
            btn = QPushButton(f"  {icon}  {text}")
            btn.setFont(QFont("Microsoft YaHei", 12))
            btn.setCursor(Qt.PointingHandCursor)
            btn.setCheckable(True)
            btn.setFixedHeight(42)
            btn.setStyleSheet("""
                QPushButton {
                    text-align: left;
                    padding-left: 12px;
                    background: transparent;
                    border: none;
                    border-radius: 8px;
                    color: #aaa;
                    font-weight: 500;
                }
                QPushButton:hover {
                    background: #1f1f38;
                    color: #e0e0e0;
                }
                QPushButton:checked {
                    background: #1f1f38;
                    color: #4A90D9;
                    font-weight: 600;
                }
            """)
            btn.clicked.connect(lambda checked, idx=page_idx: self._switch_page(idx))
            layout.addWidget(btn)
            self._nav_buttons.append(btn)

        layout.addStretch()

        # Version info at bottom
        version = QLabel("v1.0.0")
        version.setStyleSheet("color: #555; font-size: 11px; padding: 8px 12px;")
        version.setAlignment(Qt.AlignCenter)
        layout.addWidget(version)

        return sidebar

    def _switch_page(self, index):
        if index == self._current_page:
            return

        for i, btn in enumerate(self._nav_buttons):
            btn.setChecked(i == index)

        self.stacked.setCurrentIndex(index)
        self._current_page = index

    def set_initial_page(self, index=0):
        self.stacked.setCurrentIndex(index)
        self._current_page = index
        if index < len(self._nav_buttons):
            self._nav_buttons[index].setChecked(True)

    def _toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _setup_tray(self):
        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setToolTip("TimeRecord")
        # Use a simple colored icon programmatically
        tray_menu = QMenu()

        show_action = QAction("显示主窗口", self)
        show_action.triggered.connect(self._show_from_tray)
        tray_menu.addAction(show_action)

        tray_menu.addSeparator()

        quit_action = QAction("退出", self)
        quit_action.triggered.connect(self._quit_app)
        tray_menu.addAction(quit_action)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)

        # Create a simple icon programmatically
        self._create_tray_icon()

    def _create_tray_icon(self):
        from PySide6.QtGui import QPixmap, QPainter, QColor
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor("#4A90D9"))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(4, 4, 24, 24)
        painter.setBrush(QColor("#1a1a2e"))
        painter.drawEllipse(8, 8, 16, 16)
        painter.setBrush(QColor("#4A90D9"))
        painter.drawEllipse(12, 12, 8, 8)
        painter.end()
        self.tray_icon.setIcon(QIcon(pixmap))
        self.tray_icon.show()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self._show_from_tray()

    def _show_from_tray(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def _on_close(self):
        self.hide()
        self.tray_icon.showMessage(
            "TimeRecord",
            "应用已最小化到系统托盘",
            QSystemTrayIcon.Information,
            2000
        )

    def _quit_app(self):
        self.quitRequested.emit()
        self.tray_icon.hide()
        from PySide6.QtWidgets import QApplication
        QApplication.quit()

    def closeEvent(self, event):
        self._on_close()
        event.ignore()
