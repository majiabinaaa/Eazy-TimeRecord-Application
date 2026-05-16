from PySide6.QtCore import Qt, Signal, QPoint
from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QPushButton
from PySide6.QtGui import QFont, QMouseEvent


class TitleBar(QWidget):
    """Custom frameless title bar with drag support."""

    minimizeClicked = Signal()
    maximizeClicked = Signal()
    closeClicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(40)
        self._drag_pos = None
        self._is_maximized = False
        self._setup_ui()

    def _setup_ui(self):
        self.setStyleSheet("""
            TitleBar {
                background-color: #12121f;
                border-bottom: 1px solid #2a2a4a;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 4, 0)
        layout.setSpacing(0)

        # App icon and title
        icon_label = QLabel("⏱")
        icon_label.setFont(QFont("Segoe UI", 14))
        icon_label.setStyleSheet("background: transparent; border: none;")
        layout.addWidget(icon_label)

        title_label = QLabel("  TimeRecord")
        title_label.setFont(QFont("Microsoft YaHei", 11, QFont.Medium))
        title_label.setStyleSheet(
            "color: #ccc; background: transparent; border: none; font-weight: 500;"
        )
        layout.addWidget(title_label)

        layout.addStretch()

        # Window control buttons
        btn_style = """
            QPushButton {
                background: transparent;
                border: none;
                border-radius: 0px;
                color: #aaa;
                font-size: 16px;
                padding: 0px;
                font-family: "Segoe UI";
                min-width: 36px;
                min-height: 28px;
            }
            QPushButton:hover {
                background-color: #2a2a4a;
                color: #fff;
            }
        """

        for text, slot, extra in [
            ("─", self._on_minimize, ""),
            ("□", self._on_maximize, ""),
            ("✕", self._on_close, "QPushButton:hover { background-color: #c0392b; color: #fff; }"),
        ]:
            btn = QPushButton(text)
            btn.setStyleSheet(btn_style + extra)
            btn.clicked.connect(slot)
            layout.addWidget(btn)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._drag_pos is not None and event.buttons() & Qt.LeftButton:
            if self._is_maximized:
                self.maximizeClicked.emit()
            delta = event.globalPosition().toPoint() - self._drag_pos
            window = self.window()
            window.move(window.pos() + delta)
            self._drag_pos = event.globalPosition().toPoint()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            self.maximizeClicked.emit()
        super().mouseDoubleClickEvent(event)

    def _on_minimize(self):
        self.minimizeClicked.emit()

    def _on_maximize(self):
        self._is_maximized = not self._is_maximized
        self.maximizeClicked.emit()

    def _on_close(self):
        self.closeClicked.emit()
