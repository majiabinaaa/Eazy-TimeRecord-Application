from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QGridLayout, QFrame
)
from PySide6.QtGui import QFont

from app.models.task import PRESET_COLORS


class TaskDialog(QDialog):
    def __init__(self, parent=None, task=None):
        super().__init__(parent)
        self.task = task
        is_edit = task is not None
        task_name = task.get("name", "") if isinstance(task, dict) else (
            task.name if task else ""
        )
        task_color = task.get("color", PRESET_COLORS[0]) if isinstance(task, dict) else (
            task.color if task else PRESET_COLORS[0]
        )
        self.selected_color = task_color
        self.setWindowTitle("编辑任务" if is_edit else "新建任务")
        self.setFixedSize(400, 320)
        self.setModal(True)
        self.setStyleSheet("""
            QDialog {
                background-color: #1f1f38;
                border-radius: 12px;
            }
        """)
        self._setup_ui(task_name)

    def _setup_ui(self, task_name=""):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        # Title
        is_edit = bool(task_name)
        title = QLabel("编辑任务" if is_edit else "新建任务")
        title.setObjectName("titleLabel")
        title.setFont(QFont("Microsoft YaHei", 18, QFont.Bold))
        layout.addWidget(title)

        # Name input
        name_label = QLabel("任务名称")
        name_label.setStyleSheet("color: #aaa; font-size: 13px;")
        layout.addWidget(name_label)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("输入任务名称...")
        self.name_input.setFixedHeight(40)
        self.name_input.setStyleSheet("""
            QLineEdit {
                background-color: #12121f;
                border: 1px solid #3a3a5c;
                border-radius: 8px;
                padding: 8px 14px;
                font-size: 15px;
                color: #e0e0e0;
            }
            QLineEdit:focus {
                border-color: #4A90D9;
            }
        """)
        if task_name:
            self.name_input.setText(task_name)
        layout.addWidget(self.name_input)

        # Color picker
        color_label = QLabel("标签颜色")
        color_label.setStyleSheet("color: #aaa; font-size: 13px;")
        layout.addWidget(color_label)

        color_grid = QGridLayout()
        color_grid.setSpacing(6)
        self.color_buttons = []
        for i, color in enumerate(PRESET_COLORS):
            btn = QPushButton()
            btn.setFixedSize(32, 32)
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {color};
                    border: 2px solid transparent;
                    border-radius: 16px;
                }}
                QPushButton:hover {{
                    border-color: #fff;
                }}
            """)
            btn.clicked.connect(lambda checked, c=color: self._select_color(c))
            color_grid.addWidget(btn, i // 5, i % 5)
            self.color_buttons.append(btn)
        layout.addLayout(color_grid)

        # Color preview
        self.color_preview = QFrame()
        self.color_preview.setFixedHeight(4)
        self._update_color_preview()
        layout.addWidget(self.color_preview)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        cancel_btn = QPushButton("取消")
        cancel_btn.setFixedSize(80, 36)
        cancel_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: 1px solid #555;
                border-radius: 8px;
                color: #ccc;
            }
            QPushButton:hover {
                background-color: #2a2a4a;
                border-color: #777;
            }
        """)
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        save_btn = QPushButton("保存")
        save_btn.setObjectName("primaryBtn")
        save_btn.setFixedSize(80, 36)
        save_btn.clicked.connect(self._on_save)
        btn_layout.addWidget(save_btn)

        layout.addLayout(btn_layout)

    def _select_color(self, color):
        self.selected_color = color
        self._update_color_preview()

    def _update_color_preview(self):
        self.color_preview.setStyleSheet(
            f"background-color: {self.selected_color}; border-radius: 2px;"
        )

    def _on_save(self):
        name = self.name_input.text().strip()
        if not name:
            self.name_input.setStyleSheet("""
                QLineEdit {
                    background-color: #12121f;
                    border: 1px solid #e74c3c;
                    border-radius: 8px;
                    padding: 8px 14px;
                    font-size: 15px;
                    color: #e0e0e0;
                }
            """)
            return
        self.accept()

    def get_data(self):
        return {
            "name": self.name_input.text().strip(),
            "color": self.selected_color,
        }
