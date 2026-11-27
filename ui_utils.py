"""界面小工具：列表条目换行、日程条目差异化绘制与完成勾选。"""

from __future__ import annotations

from PyQt6.QtCore import QRect, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPalette, QPen
from PyQt6.QtWidgets import (
    QListWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
)

from themes import Theme


class ScheduleListWidget(QListWidget):
    """日程列表：点击左侧方框切换完成状态，其它位置仍触发展开编辑。"""

    checkToggled = pyqtSignal(object)

    def mouseReleaseEvent(self, event) -> None:  # noqa: D102 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            item = self.itemAt(event.position().toPoint())
            delegate = self.itemDelegate()
            if item is not None and isinstance(delegate, ScheduleItemDelegate):
                entry = item.data(Qt.ItemDataRole.UserRole)
                rect = self.visualItemRect(item).adjusted(4, 2, -4, -2)
                if delegate.check_rect(rect).contains(event.position().toPoint()):
                    self.checkToggled.emit(entry)
                    event.accept()
                    return
        super().mouseReleaseEvent(event)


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
    """日程条目：完成勾选 + 左侧彩色竖条 + 圆角底色，区分不同条目。"""

    _ACCENTS = ("#1976d2", "#2e7d32", "#c05621", "#7b1fa2", "#00838f", "#ad1457")
    CHECK_SIZE = 14
    CHECK_LEFT = 18

    def __init__(self, view, theme: Theme) -> None:
        super().__init__(view)
        self.theme = theme
        self._highlight_line: int | None = None

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme

    def set_highlight(self, line_no: int | None) -> None:
        self._highlight_line = line_no

    @classmethod
    def check_rect(cls, rect: QRect) -> QRect:
        return QRect(
            rect.left() + cls.CHECK_LEFT,
            rect.top() + (rect.height() - cls.CHECK_SIZE) // 2,
            cls.CHECK_SIZE,
            cls.CHECK_SIZE,
        )

    def sizeHint(self, option, index) -> QSize:  # noqa: D102 - Qt override
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        view = self.parent()
        width = option.rect.width()
        if hasattr(view, "viewport"):
            width = view.viewport().width()
        width = max(80, width - 44)
        rect = option.fontMetrics.boundingRect(
            QRect(0, 0, width, 10000),
            Qt.TextFlag.TextWordWrap,
            str(text),
        )
        return QSize(width, max(26, rect.height() + 10))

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

        check = self.check_rect(rect)
        if entry is not None and getattr(entry, "done", False):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.accent))
            painter.drawRoundedRect(check, 3, 3)
            painter.setPen(QPen(QColor(theme.accent_text), 2))
            painter.drawLine(
                check.left() + 3, check.center().y(), check.left() + 6, check.bottom() - 3
            )
            painter.drawLine(
                check.left() + 6, check.bottom() - 3, check.right() - 2, check.top() + 4
            )
        else:
            painter.setBrush(QColor(theme.surface))
            painter.setPen(QPen(QColor(theme.subtext), 1))
            painter.drawRoundedRect(check, 3, 3)

        text_option = QStyleOptionViewItem(option)
        text_option.rect = rect.adjusted(38, 0, -4, 0)
        text_option.state &= ~QStyle.StateFlag.State_Selected
        text_option.state &= ~QStyle.StateFlag.State_MouseOver
        text_option.state &= ~QStyle.StateFlag.State_HasFocus
        palette = QPalette(text_option.palette)
        palette.setColor(
            QPalette.ColorRole.Text,
            QColor(theme.subtext if getattr(entry, "done", False) else theme.text),
        )
        text_option.palette = palette
        super().paint(painter, text_option, index)
        painter.restore()
