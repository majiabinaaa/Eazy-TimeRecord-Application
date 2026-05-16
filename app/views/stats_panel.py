from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame
from PySide6.QtGui import QPainter, QColor, QLinearGradient, QPen, QFont


class BarChart(QWidget):
    """Custom bar chart drawn with QPainter."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(200)
        self._data = []
        self._max_value = 1

    def set_data(self, data):
        """data: list of (name, color, value) tuples"""
        self._data = data
        self._max_value = max((v for _, _, v in data), default=1) or 1
        self.update()

    def paintEvent(self, event):
        if not self._data:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        margin_left = 8
        margin_right = 8
        margin_top = 10
        margin_bottom = 30

        chart_w = w - margin_left - margin_right
        chart_h = h - margin_top - margin_bottom
        n = len(self._data)
        if n == 0:
            painter.end()
            return

        bar_spacing = 16
        bar_width = max(20, (chart_w - bar_spacing * (n + 1)) // n)
        bar_area_w = bar_width + bar_spacing
        start_x = margin_left + bar_spacing

        for i, (name, color, value) in enumerate(self._data):
            bar_h = int((value / self._max_value) * chart_h) if self._max_value > 0 else 0
            bar_h = max(bar_h, 2) if value > 0 else 0
            x = start_x + i * bar_area_w
            y = margin_top + chart_h - bar_h

            # Gradient fill
            grad = QLinearGradient(x, y, x, y + bar_h)
            base_color = QColor(color)
            lighter = base_color.lighter(140)
            darker = base_color.darker(120)
            grad.setColorAt(0.0, lighter)
            grad.setColorAt(0.5, base_color)
            grad.setColorAt(1.0, darker)

            painter.setPen(Qt.NoPen)
            painter.setBrush(grad)

            # Rounded top corners
            radius = min(6, bar_width // 2)
            painter.drawRoundedRect(x, y, bar_width, bar_h, radius, radius)

            # Label below bar
            painter.setPen(QColor("#aaa"))
            painter.setFont(QFont("Microsoft YaHei", 10))
            display_name = name if len(name) <= 6 else name[:5] + ".."
            painter.drawText(
                x - 4, margin_top + chart_h + 16,
                bar_width + 8, 16,
                Qt.AlignCenter, display_name
            )

            # Value on top of bar
            if value > 0:
                h_val = value // 3600
                m_val = (value % 3600) // 60
                val_text = f"{h_val}h{m_val}m" if h_val > 0 else f"{m_val}m"
                painter.setPen(QColor("#ccc"))
                painter.setFont(QFont("Microsoft YaHei", 10))
                painter.drawText(
                    x - 4, y - 20, bar_width + 8, 16,
                    Qt.AlignCenter, val_text
                )

        painter.end()


class StatsPanel(QWidget):
    segmentChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        # Header
        title = QLabel("统计")
        title.setObjectName("titleLabel")
        title.setFont(QFont("Microsoft YaHei", 18, QFont.Bold))
        layout.addWidget(title)

        # Segment switcher
        seg_layout = QHBoxLayout()
        seg_layout.setSpacing(0)

        self._seg_buttons = []
        for text, key in [("今日", "daily"), ("本周", "weekly"), ("总计", "total")]:
            btn = QLabel(text)
            btn.setAlignment(Qt.AlignCenter)
            btn.setFixedHeight(36)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet("""
                color: #888; background: #1f1f38; border: none;
                font-size: 13px; padding: 0 24px;
            """)
            btn.mousePressEvent = lambda e, k=key: self._switch_segment(k)
            seg_layout.addWidget(btn)
            self._seg_buttons.append((btn, key))

        # Add rounded corners via a wrapper
        seg_wrapper = QFrame()
        seg_wrapper.setStyleSheet("""
            QFrame {
                background-color: #1f1f38;
                border: 1px solid #3a3a5c;
                border-radius: 10px;
            }
        """)
        seg_inner = QHBoxLayout(seg_wrapper)
        seg_inner.setContentsMargins(0, 0, 0, 0)
        seg_inner.setSpacing(0)
        for btn, _ in self._seg_buttons:
            seg_inner.addWidget(btn)
        seg_layout.addWidget(seg_wrapper)
        seg_layout.addStretch()
        layout.addLayout(seg_layout)

        # Bar chart
        self.chart = BarChart()
        self.chart.setStyleSheet("background: transparent;")
        layout.addWidget(self.chart)

        # Detail list placeholder
        self.detail_container = QVBoxLayout()
        self.detail_container.setSpacing(6)
        layout.addLayout(self.detail_container)

        layout.addStretch()

        self._current_segment = "daily"
        self._update_segment_style()

    def _switch_segment(self, key):
        self._current_segment = key
        self._update_segment_style()
        self.segmentChanged.emit(key)

    def _update_segment_style(self):
        for btn, key in self._seg_buttons:
            if key == self._current_segment:
                btn.setStyleSheet("""
                    color: #fff; background: #4A90D9; border-radius: 10px;
                    font-size: 13px; padding: 0 24px; font-weight: 600;
                """)
            else:
                btn.setStyleSheet("""
                    color: #888; background: transparent; border: none;
                    font-size: 13px; padding: 0 24px;
                """)

    def get_current_segment(self):
        return self._current_segment

    def set_data(self, stats):
        """stats: list of dicts with id, name, color, total"""
        chart_data = [(s["name"], s["color"], s["total"]) for s in stats]
        self.chart.set_data(chart_data)

        # Clear old detail items
        while self.detail_container.count():
            item = self.detail_container.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        for s in stats[:6]:  # Top 6
            if s["total"] == 0:
                continue
            row = self._make_detail_row(s)
            self.detail_container.addWidget(row)

    def _make_detail_row(self, stat):
        w = QWidget()
        w.setStyleSheet("background: #1f1f38; border-radius: 8px;")
        w.setFixedHeight(48)
        layout = QHBoxLayout(w)
        layout.setContentsMargins(14, 0, 14, 0)

        dot = QFrame()
        dot.setFixedSize(10, 10)
        dot.setStyleSheet(
            f"background-color: {stat['color']}; border-radius: 5px; border: none;"
        )
        layout.addWidget(dot)

        name = QLabel(stat["name"])
        name.setStyleSheet("color: #e0e0e0; font-size: 13px; background: transparent;")
        layout.addWidget(name)
        layout.addStretch()

        total = stat["total"]
        h, m = total // 3600, (total % 3600) // 60
        dur = f"{h}h {m}m" if h > 0 else f"{m}m"
        dur_label = QLabel(dur)
        dur_label.setStyleSheet("color: #aaa; font-size: 13px; background: transparent;")
        layout.addWidget(dur_label)

        return w
