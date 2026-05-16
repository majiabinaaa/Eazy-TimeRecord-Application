from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QPushButton, QFrame
)
from PySide6.QtGui import QFont


class TaskListPanel(QWidget):
    taskSelected = Signal(int)
    taskEditRequested = Signal(int)
    taskDeleteRequested = Signal(int)
    addTaskRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ignore_click = False
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # Header
        header = QHBoxLayout()
        title = QLabel("任务列表")
        title.setObjectName("titleLabel")
        title.setFont(QFont("Microsoft YaHei", 18, QFont.Bold))
        header.addWidget(title)
        header.addStretch()

        add_btn = QPushButton("+ 新建")
        add_btn.setObjectName("primaryBtn")
        add_btn.setFixedSize(90, 34)
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self.addTaskRequested.emit)
        header.addWidget(add_btn)

        layout.addLayout(header)

        # Task list
        self.list_widget = QListWidget()
        self.list_widget.setCursor(Qt.PointingHandCursor)
        self.list_widget.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_widget.itemClicked.connect(self._on_item_clicked)
        self.list_widget.setStyleSheet("""
            QListWidget {
                background: transparent;
                border: none;
                outline: none;
                padding: 2px;
            }
            QListWidget::item {
                background-color: #1f1f38;
                border: 1px solid transparent;
                border-radius: 10px;
                padding: 0px;
                margin: 2px 0;
            }
            QListWidget::item:hover {
                background-color: #2a2a4a;
                border-color: #3a3a5c;
            }
            QListWidget::item:selected {
                background-color: #2a2a50;
                border-color: #4A90D9;
            }
        """)
        layout.addWidget(self.list_widget)

        # Empty state
        self.empty_label = QLabel("暂无任务\n点击「+ 新建」创建第一个任务")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setStyleSheet("color: #666; font-size: 14px; padding: 60px 0;")
        self.empty_label.setVisible(False)
        layout.addWidget(self.empty_label)

        layout.addStretch()

    def _on_item_clicked(self, item: QListWidgetItem):
        if self._ignore_click:
            return
        task_id = item.data(Qt.UserRole)
        self.taskSelected.emit(task_id)

    def _create_task_widget(self, task):
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        layout = QHBoxLayout(w)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)

        # Color dot
        color_dot = QFrame()
        color_dot.setFixedSize(12, 12)
        color_dot.setStyleSheet(
            f"background-color: {task['color']}; border-radius: 6px; border: none;"
        )
        layout.addWidget(color_dot)

        # Task info
        info_layout = QVBoxLayout()
        info_layout.setSpacing(4)
        name_label = QLabel(task["name"])
        name_label.setFont(QFont("Microsoft YaHei", 13, QFont.Medium))
        name_label.setStyleSheet("color: #e0e0e0; background: transparent; border: none;")
        info_layout.addWidget(name_label)

        # Duration display
        total_secs = task.get("total_duration", 0)
        h, m = total_secs // 3600, (total_secs % 3600) // 60
        dur_text = f"总计 {h}h {m}m" if h > 0 else f"总计 {m}m"
        dur_label = QLabel(dur_text)
        dur_label.setStyleSheet("color: #888; font-size: 12px; background: transparent; border: none;")
        info_layout.addWidget(dur_label)

        layout.addLayout(info_layout)
        layout.addStretch()

        task_id = task["id"]

        # Edit button — sets ignore flag before emitting
        edit_btn = QPushButton("✎")
        edit_btn.setFixedSize(32, 32)
        edit_btn.setCursor(Qt.PointingHandCursor)
        edit_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: 1px solid #3a3a5c;
                border-radius: 16px;
                color: #aaa;
                font-size: 14px;
            }
            QPushButton:hover {
                background: #2a2a4a;
                color: #fff;
                border-color: #5a5a8c;
            }
        """)
        edit_btn.clicked.connect(lambda checked, tid=task_id: self._on_edit_btn(tid))
        layout.addWidget(edit_btn)

        # Delete button — sets ignore flag before emitting
        del_btn = QPushButton("✕")
        del_btn.setFixedSize(32, 32)
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: 1px solid #3a3a5c;
                border-radius: 16px;
                color: #aaa;
                font-size: 14px;
            }
            QPushButton:hover {
                background: #c0392b;
                color: #fff;
                border-color: #c0392b;
            }
        """)
        del_btn.clicked.connect(lambda checked, tid=task_id: self._on_del_btn(tid))
        layout.addWidget(del_btn)

        return w

    def _on_edit_btn(self, task_id):
        self._ignore_click = True
        self.taskEditRequested.emit(task_id)
        QTimer.singleShot(200, self._clear_ignore)

    def _on_del_btn(self, task_id):
        self._ignore_click = True
        self.taskDeleteRequested.emit(task_id)
        QTimer.singleShot(200, self._clear_ignore)

    def _clear_ignore(self):
        self._ignore_click = False

    def refresh(self, tasks):
        self.list_widget.clear()
        if not tasks:
            self.empty_label.setVisible(True)
            self.list_widget.setVisible(False)
            return

        self.empty_label.setVisible(False)
        self.list_widget.setVisible(True)
        for task in tasks:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, task["id"])
            w = self._create_task_widget(task)
            item.setSizeHint(w.sizeHint())
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, w)
