"""Dark queue tab bar with pulse, red, and green states."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QRect, QVariantAnimation, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QTabBar

from hrvatko.ui.styles import BG, BORDER, MUTED, PANEL_ALT, TEXT

STATE_COLORS = {
    "ongoing": ("#0e7490", "#22d3ee"),
    "stopped": ("#991b1b", "#ef4444"),
    "done": ("#166534", "#22c55e"),
}


class StatusTabBar(QTabBar):
    close_requested = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._states: dict[int, str] = {}
        self._pulse = 0.0
        self._hover = -1
        self.setExpanding(False)
        self.setDrawBase(False)
        self.setMouseTracking(True)
        self.setElideMode(Qt.TextElideMode.ElideRight)
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(1100)
        self._anim.setLoopCount(-1)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._anim.valueChanged.connect(self._on_pulse)

    def set_tab_state(self, index: int, state: str) -> None:
        self._states[index] = state
        self._sync_animation()
        self.update()

    def tab_state(self, index: int) -> str:
        return self._states.get(index, "idle")

    def _on_pulse(self, value: object) -> None:
        try:
            self._pulse = float(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            self._pulse = 0.0
        if any(state == "ongoing" for state in self._states.values()):
            self.update()

    def _sync_animation(self) -> None:
        ongoing = any(self._states.get(i) == "ongoing" for i in range(self.count()))
        if ongoing and self._anim.state() != QVariantAnimation.State.Running:
            self._anim.start()
        elif not ongoing and self._anim.state() == QVariantAnimation.State.Running:
            self._anim.stop()
            self._pulse = 0.0

    def tabSizeHint(self, index: int):  # noqa: N802
        size = super().tabSizeHint(index)
        size.setHeight(max(size.height(), 32))
        size.setWidth(size.width() + 28)
        return size

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(BG))
        for index in range(self.count()):
            rect = self.tabRect(index).adjusted(2, 3, -2, -2)
            state = self._states.get(index, "idle")
            fill, border, text = self._colors(index, state)
            painter.setBrush(fill)
            painter.setPen(QPen(border, 1.4))
            painter.drawRoundedRect(rect, 6, 6)
            painter.setPen(text)
            text_rect = QRect(rect)
            if index != 0:
                text_rect.adjust(8, 0, -22, 0)
            else:
                text_rect.adjust(8, 0, -8, 0)
            painter.drawText(
                text_rect,
                int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                self.tabText(index),
            )
            if index != 0 and index == self._hover:
                painter.setPen(QColor("#e8eaef"))
                painter.drawText(self._close_rect(index), int(Qt.AlignmentFlag.AlignCenter), "×")
        painter.end()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._hover = self.tabAt(event.position().toPoint())
        self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = -1
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            index = self.tabAt(event.position().toPoint())
            if index > 0 and self._close_rect(index).contains(event.position().toPoint()):
                self.close_requested.emit(index)
                return
        super().mousePressEvent(event)

    def _close_rect(self, index: int) -> QRect:
        rect = self.tabRect(index).adjusted(2, 3, -2, -2)
        return QRect(rect.right() - 20, rect.top(), 18, rect.height())

    def _colors(self, index: int, state: str) -> tuple[QColor, QColor, QColor]:
        selected = index == self.currentIndex()
        if state == "ongoing":
            mix = 0.35 + 0.65 * abs(self._pulse * 2 - 1)
            fill = _blend(QColor("#083344"), QColor("#0e7490"), mix)
            border = _blend(QColor("#155e75"), QColor("#67e8f9"), mix)
            return fill, border, QColor("#ecfeff")
        if state in STATE_COLORS:
            fill_hex, border_hex = STATE_COLORS[state]
            return QColor(fill_hex), QColor(border_hex), QColor("#ffffff")
        fill = QColor(PANEL_ALT if selected else "#141821")
        border = QColor("#4a5570" if selected else BORDER)
        text = QColor(TEXT if selected else MUTED)
        return fill, border, text


def _blend(a: QColor, b: QColor, amount: float) -> QColor:
    amount = max(0.0, min(1.0, amount))
    return QColor(
        int(a.red() + (b.red() - a.red()) * amount),
        int(a.green() + (b.green() - a.green()) * amount),
        int(a.blue() + (b.blue() - a.blue()) * amount),
    )
