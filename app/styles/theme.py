DARK_THEME = """
/* ========== Global ========== */
QWidget {
    background-color: #1a1a2e;
    color: #e0e0e0;
    font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 14px;
}

/* ========== ScrollBar ========== */
QScrollBar:vertical {
    background: #1a1a2e;
    width: 6px;
    margin: 0;
    border-radius: 3px;
}
QScrollBar::handle:vertical {
    background: #3a3a5c;
    min-height: 30px;
    border-radius: 3px;
}
QScrollBar::handle:vertical:hover {
    background: #5a5a8c;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

QScrollBar:horizontal {
    background: #1a1a2e;
    height: 6px;
    margin: 0;
    border-radius: 3px;
}
QScrollBar::handle:horizontal {
    background: #3a3a5c;
    min-width: 30px;
    border-radius: 3px;
}
QScrollBar::handle:horizontal:hover {
    background: #5a5a8c;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}

/* ========== PushButton ========== */
QPushButton {
    background-color: #2a2a4a;
    border: 1px solid #3a3a5c;
    border-radius: 8px;
    padding: 10px 20px;
    color: #e0e0e0;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #3a3a5c;
    border-color: #5a5a8c;
}
QPushButton:pressed {
    background-color: #252545;
}
QPushButton:disabled {
    background-color: #1f1f35;
    color: #555;
    border-color: #2a2a40;
}

QPushButton#primaryBtn {
    background-color: #4A90D9;
    border: none;
    color: #fff;
    font-weight: 600;
}
QPushButton#primaryBtn:hover {
    background-color: #5aa0e9;
}
QPushButton#primaryBtn:pressed {
    background-color: #3a80c9;
}

QPushButton#dangerBtn {
    background-color: #c0392b;
    border: none;
    color: #fff;
}
QPushButton#dangerBtn:hover {
    background-color: #e74c3c;
}

/* ========== LineEdit / TextEdit ========== */
QLineEdit, QTextEdit {
    background-color: #12121f;
    border: 1px solid #3a3a5c;
    border-radius: 6px;
    padding: 8px 12px;
    color: #e0e0e0;
    selection-background-color: #4A90D9;
}
QLineEdit:focus, QTextEdit:focus {
    border-color: #4A90D9;
}

/* ========== Label ========== */
QLabel#titleLabel {
    font-size: 22px;
    font-weight: 700;
    color: #ffffff;
}
QLabel#subtitleLabel {
    font-size: 13px;
    color: #888;
}
QLabel#timerDisplay {
    font-size: 64px;
    font-weight: 200;
    color: #ffffff;
    font-family: "Consolas", "Courier New", monospace;
}
QLabel#statValue {
    font-size: 28px;
    font-weight: 600;
    color: #4A90D9;
}
QLabel#statLabel {
    font-size: 12px;
    color: #888;
}

/* ========== ListWidget ========== */
QListWidget {
    background: transparent;
    border: none;
    outline: none;
    padding: 4px;
}
QListWidget::item {
    background-color: #1f1f38;
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 12px;
    margin: 3px 0;
    color: #e0e0e0;
}
QListWidget::item:hover {
    background-color: #2a2a4a;
    border-color: #3a3a5c;
}
QListWidget::item:selected {
    background-color: #2a2a50;
    border-color: #4A90D9;
}

/* ========== StackedWidget ========== */
QStackedWidget {
    background: transparent;
}

/* ========== ToolTip ========== */
QToolTip {
    background-color: #2a2a4a;
    color: #e0e0e0;
    border: 1px solid #4A90D9;
    border-radius: 4px;
    padding: 4px 8px;
}
"""

LIGHT_THEME = """
QWidget {
    background-color: #f5f5f5;
    color: #333;
    font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 14px;
}

QScrollBar:vertical {
    background: #f5f5f5;
    width: 6px;
    margin: 0;
    border-radius: 3px;
}
QScrollBar::handle:vertical {
    background: #ccc;
    min-height: 30px;
    border-radius: 3px;
}
QScrollBar::handle:vertical:hover {
    background: #999;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

QPushButton {
    background-color: #e8e8e8;
    border: 1px solid #ddd;
    border-radius: 8px;
    padding: 10px 20px;
    color: #333;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #ddd;
}
QPushButton:pressed {
    background-color: #ccc;
}

QPushButton#primaryBtn {
    background-color: #4A90D9;
    border: none;
    color: #fff;
    font-weight: 600;
}
QPushButton#primaryBtn:hover {
    background-color: #5aa0e9;
}

QPushButton#dangerBtn {
    background-color: #c0392b;
    border: none;
    color: #fff;
}

QLineEdit, QTextEdit {
    background-color: #fff;
    border: 1px solid #ddd;
    border-radius: 6px;
    padding: 8px 12px;
    color: #333;
    selection-background-color: #4A90D9;
}
QLineEdit:focus, QTextEdit:focus {
    border-color: #4A90D9;
}

QLabel#titleLabel {
    font-size: 22px;
    font-weight: 700;
    color: #222;
}
QLabel#subtitleLabel {
    font-size: 13px;
    color: #999;
}
QLabel#timerDisplay {
    font-size: 64px;
    font-weight: 200;
    color: #222;
    font-family: "Consolas", "Courier New", monospace;
}

QListWidget {
    background: transparent;
    border: none;
    outline: none;
    padding: 4px;
}
QListWidget::item {
    background-color: #fff;
    border: 1px solid #eee;
    border-radius: 10px;
    padding: 12px;
    margin: 3px 0;
}
QListWidget::item:hover {
    background-color: #f0f0f0;
    border-color: #ddd;
}
QListWidget::item:selected {
    background-color: #e8f0fe;
    border-color: #4A90D9;
}

QToolTip {
    background-color: #fff;
    color: #333;
    border: 1px solid #4A90D9;
    border-radius: 4px;
    padding: 4px 8px;
}
"""


def get_theme(dark=True):
    return DARK_THEME if dark else LIGHT_THEME
