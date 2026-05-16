from PySide6.QtCore import (
    QPropertyAnimation, QEasingCurve, QParallelAnimationGroup,
    QSequentialAnimationGroup, QPoint, QSize, QAbstractAnimation
)
from PySide6.QtWidgets import QWidget, QGraphicsOpacityEffect


class Animator:
    DURATION_FAST = 150
    DURATION_NORMAL = 300
    DURATION_SLOW = 500
    DURATION_GLACIAL = 800

    @staticmethod
    def fade_in(widget: QWidget, duration=None):
        if duration is None:
            duration = Animator.DURATION_NORMAL
        effect = widget.graphicsEffect()
        if not isinstance(effect, QGraphicsOpacityEffect):
            effect = QGraphicsOpacityEffect(widget)
            widget.setGraphicsEffect(effect)
        effect.setOpacity(0.0)
        widget.setVisible(True)
        anim = QPropertyAnimation(effect, b"opacity")
        anim.setDuration(duration)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.start()
        return anim

    @staticmethod
    def fade_out(widget: QWidget, duration=None):
        if duration is None:
            duration = Animator.DURATION_NORMAL
        effect = widget.graphicsEffect()
        if not isinstance(effect, QGraphicsOpacityEffect):
            effect = QGraphicsOpacityEffect(widget)
            widget.setGraphicsEffect(effect)
        effect.setOpacity(1.0)
        anim = QPropertyAnimation(effect, b"opacity")
        anim.setDuration(duration)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.InCubic)
        anim.finished.connect(widget.hide)
        anim.start()
        return anim

    @staticmethod
    def cross_fade(old_widget: QWidget, new_widget: QWidget, duration=None):
        if duration is None:
            duration = Animator.DURATION_NORMAL
        # Fade out old
        old_effect = old_widget.graphicsEffect()
        if not isinstance(old_effect, QGraphicsOpacityEffect):
            old_effect = QGraphicsOpacityEffect(old_widget)
            old_widget.setGraphicsEffect(old_effect)
        old_effect.setOpacity(1.0)

        # Fade in new
        new_effect = new_widget.graphicsEffect()
        if not isinstance(new_effect, QGraphicsOpacityEffect):
            new_effect = QGraphicsOpacityEffect(new_widget)
            new_widget.setGraphicsEffect(new_effect)
        new_effect.setOpacity(0.0)
        new_widget.setVisible(True)

        old_anim = QPropertyAnimation(old_effect, b"opacity")
        old_anim.setDuration(duration)
        old_anim.setStartValue(1.0)
        old_anim.setEndValue(0.0)
        old_anim.setEasingCurve(QEasingCurve.InOutCubic)

        new_anim = QPropertyAnimation(new_effect, b"opacity")
        new_anim.setDuration(duration)
        new_anim.setStartValue(0.0)
        new_anim.setEndValue(1.0)
        new_anim.setEasingCurve(QEasingCurve.InOutCubic)

        group = QParallelAnimationGroup()
        group.addAnimation(old_anim)
        group.addAnimation(new_anim)
        group.finished.connect(old_widget.hide)
        group.start()
        return group

    @staticmethod
    def slide_in_right(widget: QWidget, duration=None):
        if duration is None:
            duration = Animator.DURATION_NORMAL
        widget.setVisible(True)
        target_x = widget.x()
        widget.move(widget.x() + 80, widget.y())
        anim = QPropertyAnimation(widget, b"pos")
        anim.setDuration(duration)
        anim.setStartValue(widget.pos())
        anim.setEndValue(QPoint(target_x, widget.y()))
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.start()
        return anim

    @staticmethod
    def pulse(widget: QWidget, scale=1.05, duration=None):
        if duration is None:
            duration = 600
        # Grow
        grow = QPropertyAnimation(widget, b"geometry")
        grow.setDuration(duration // 2)
        geom = widget.geometry()
        dw = int(geom.width() * (scale - 1))
        dh = int(geom.height() * (scale - 1))
        grow.setStartValue(geom)
        grow.setEndValue(geom.adjusted(-dw//2, -dh//2, dw//2, dh//2))
        grow.setEasingCurve(QEasingCurve.OutQuad)

        # Shrink back
        shrink = QPropertyAnimation(widget, b"geometry")
        shrink.setDuration(duration // 2)
        shrink.setStartValue(geom.adjusted(-dw//2, -dh//2, dw//2, dh//2))
        shrink.setEndValue(geom)
        shrink.setEasingCurve(QEasingCurve.InQuad)

        seq = QSequentialAnimationGroup()
        seq.addAnimation(grow)
        seq.addAnimation(shrink)
        seq.start()
        return seq

    @staticmethod
    def breathing(widget: QWidget, loop=True):
        """Continuous breathing pulse for active timer."""
        effect = widget.graphicsEffect()
        if isinstance(effect, QGraphicsOpacityEffect):
            pass
        else:
            effect = QGraphicsOpacityEffect(widget)
            widget.setGraphicsEffect(effect)
        effect.setOpacity(0.85)

        anim = QPropertyAnimation(effect, b"opacity")
        anim.setDuration(1200)
        anim.setStartValue(0.85)
        anim.setKeyValueAt(0.5, 0.4)
        anim.setEndValue(0.85)
        anim.setEasingCurve(QEasingCurve.InOutSine)
        if loop:
            anim.setLoopCount(-1)
        anim.start()
        return anim

    @staticmethod
    def expand_height(widget: QWidget, target_height: int, duration=None):
        if duration is None:
            duration = Animator.DURATION_FAST
        anim = QPropertyAnimation(widget, b"maximumHeight")
        anim.setDuration(duration)
        anim.setStartValue(widget.height())
        anim.setEndValue(target_height)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.start()
        return anim

    @staticmethod
    def number_roll(target_label, new_text: str, duration=None):
        if duration is None:
            duration = Animator.DURATION_FAST
        target_label.setText(new_text)
        # Simple version: just set text with a subtle scale pulse
        font = target_label.font()
        orig_size = font.pixelSize()
        if orig_size < 0:
            orig_size = font.pointSize()

        # Use the geometry pulse approach
        return Animator.pulse(target_label, scale=1.02, duration=duration)
