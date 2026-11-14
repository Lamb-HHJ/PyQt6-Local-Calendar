"""界面小工具：列表条目换行、日程条目差异化绘制。"""

from __future__ import annotations

from PyQt6.QtCore import QRect, QSize, Qt
from PyQt6.QtGui import QColor, QPainter, QPalette
from PyQt6.QtWidgets import (
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
)

from themes import Theme


class WrappingItemDelegate(QStyledItemDelegate):
    """列表项按视口宽度换行，并据此计算行高。"""

    def sizeHint(self, option, index) -> QSize:  # noqa: D102 - Qt override
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        view = self.parent()
        width = option.rect.width()
        if hasattr(view, "viewport"):
            width = view.viewport().width()
        width = max(80, width - 12)
        metrics = option.fontMetrics
        rect = metrics.boundingRect(
            QRect(0, 0, width, 10000),
            Qt.TextFlag.TextWordWrap,
            str(text),
        )
        return QSize(width, max(26, rect.height() + 10))


class ScheduleItemDelegate(WrappingItemDelegate):
    """日程条目：左侧彩色竖条 + 圆角底色，区分不同条目。"""

    _ACCENTS = ("#1976d2", "#2e7d32", "#c05621", "#7b1fa2", "#00838f", "#ad1457")

    def __init__(self, view, theme: Theme) -> None:
        super().__init__(view)
        self.theme = theme
        self._highlight_line: int | None = None

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme

    def set_highlight(self, line_no: int | None) -> None:
        self._highlight_line = line_no

    def paint(self, painter, option, index) -> None:  # noqa: D102 - Qt override
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = self.theme
        rect = option.rect.adjusted(4, 2, -4, -2)
        entry = index.data(Qt.ItemDataRole.UserRole)
        highlighted = (
            self._highlight_line is not None
            and entry is not None
            and getattr(entry, "line_no", None) == self._highlight_line
        )
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if highlighted or hovered:
            background = QColor(theme.accent_soft)
        elif index.row() % 2 == 0:
            background = QColor(theme.surface)
        else:
            background = QColor(theme.surface_alt)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(background)
        painter.drawRoundedRect(rect, 6, 6)

        stripe = QRect(rect.left() + 2, rect.top() + 4, 4, rect.height() - 8)
        painter.setBrush(QColor(self._ACCENTS[index.row() % len(self._ACCENTS)]))
        painter.drawRoundedRect(stripe, 2, 2)

        text_option = QStyleOptionViewItem(option)
        text_option.rect = rect.adjusted(12, 0, -4, 0)
        text_option.state &= ~QStyle.StateFlag.State_Selected
        text_option.state &= ~QStyle.StateFlag.State_MouseOver
        text_option.state &= ~QStyle.StateFlag.State_HasFocus
        palette = QPalette(text_option.palette)
        palette.setColor(QPalette.ColorRole.Text, QColor(theme.text))
        text_option.palette = palette
        super().paint(painter, text_option, index)
        painter.restore()
