"""今日悬浮窗。

- 无边框、置于所有窗口下方、可拖动、记忆位置；固定 400×300。
- 左 6 成显示今日日程，右 4 成显示最新一条灵感；日程可内联新增，灵感通过“有新想法”按钮新建。
- 点击条目会请求主窗口跳到对应位置；失去焦点时清空输入框里的文字选定。
"""

from __future__ import annotations

import re
from datetime import date

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPropertyAnimation,
    QRect,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QGuiApplication, QPixmap
from PyQt6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config import app_settings
from data_manager import KIND_INSPIRATION, KIND_SCHEDULE, DataManager, Entry
from themes import Theme, float_qss, get_theme
from ui_utils import ScheduleItemDelegate, ScheduleListWidget

_WEEKDAYS = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")
_LATEST_TEXT_LIMIT = 166  # 悬浮窗最新灵感最多展示的字符数，超出省略
_SCHEDULE_TEXT_LIMIT = 14  # 悬浮窗日程条目整行最多展示的字符数（含时间前缀）
_TIME_PREFIX = re.compile(r"^\[?(\d{1,2}:\d{2})\]?\s+(.+)$")


def _divider_style(text_color: str) -> str:
    color = QColor(text_color)
    return f"background: rgba({color.red()}, {color.green()}, {color.blue()}, 25%);"


def _format_schedule_item(entry: Entry) -> str:
    """悬浮窗里的单行日程：整行最多 14 个字符（时间/归档前缀也计入）。"""
    prefix = ""
    if entry.archived:
        prefix += "[归档] "
    if entry.time:
        prefix += f"{entry.time} "
    remaining = _SCHEDULE_TEXT_LIMIT - len(prefix)
    text = entry.text
    if remaining <= 0:
        return prefix[:_SCHEDULE_TEXT_LIMIT]
    if len(text) > remaining:
        cut = max(0, remaining - 3)
        text = text[:cut] + "..."
    return prefix + text


class ClickableLabel(QLabel):
    """可点击的栏目标题；悬停高亮由 float_qss 控制。"""

    clicked = pyqtSignal()

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def mousePressEvent(self, event) -> None:  # noqa: D102 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: D102 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class LatestInspirationCard(QFrame):
    """右侧“最新灵感”展示块，点击可跳转到灵感墙。"""

    activated = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("latestCard")
        self.theme: Theme = get_theme("ocean")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 3, 8, 4)
        layout.setSpacing(1)

        self.meta_label = QLabel("暂无灵感")
        self.meta_label.setObjectName("latestMeta")
        self.title_label = QLabel("")
        self.title_label.setObjectName("latestTitle")
        self.title_label.setWordWrap(True)
        self.title_label.setMaximumHeight(28)
        self.title_label.setTextFormat(Qt.TextFormat.PlainText)
        self.title_label.hide()
        self.divider = QFrame()
        self.divider.setObjectName("latestDivider")
        self.divider.setFixedHeight(1)
        self.divider.hide()
        self.text_label = QLabel("点击“有新想法”记录。")
        self.text_label.setObjectName("latestText")
        self.text_label.setWordWrap(True)
        self.text_label.setTextFormat(Qt.TextFormat.PlainText)
        self.text_label.setMinimumHeight(70)
        self.image_label = QLabel("")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.hide()

        self._full_text = ""
        self._fitting = False

        layout.addWidget(self.meta_label)
        layout.addWidget(self.title_label)
        layout.addWidget(self.divider)
        layout.addWidget(self.text_label, 1)
        layout.addWidget(self.image_label)

    def set_entry(self, day: date | None, entry: Entry | None, image_path) -> None:
        if entry is None:
            self.meta_label.setText("暂无灵感")
            self.title_label.clear()
            self.title_label.hide()
            self.divider.hide()
            self.text_label.setText("点击“有新想法”记录。")
            self.text_label.setToolTip("")
            self._full_text = ""
            self.image_label.hide()
            return
        meta = day.isoformat() if day else ""
        self.meta_label.setText(meta)
        self.title_label.setText(entry.title or "新想法")
        self.title_label.show()
        self.divider.setStyleSheet(
            f"QFrame#latestDivider {{ {_divider_style(self.theme.text)}"
            f" border: none; }}"
        )
        self.divider.show()
        self._full_text = entry.text
        self.text_label.setToolTip(f"{entry.title}\n{entry.text}")
        self._fit_text()
        QTimer.singleShot(0, self._fit_text)
        if image_path is not None:
            pixmap = QPixmap(str(image_path))
            if not pixmap.isNull():
                self.image_label.setPixmap(
                    pixmap.scaled(
                        100,
                        70,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
                self.image_label.show()
                return
            self.image_label.setText("图片缺失")
            self.image_label.show()
            return
        self.image_label.hide()

    def _fit_text(self) -> None:
        """超过 166 字符时截断，并保证文末的 ...... 在可视区域内。"""
        full = self._full_text
        if not full or self._fitting:
            return
        width = self.text_label.width()
        height = self.text_label.height()
        if width <= 20 or height <= 10:
            return
        if len(full) <= _LATEST_TEXT_LIMIT:
            self._fitting = True
            self.text_label.setText(full)
            self._fitting = False
            return

        base = full[:_LATEST_TEXT_LIMIT]
        metrics = self.text_label.fontMetrics()
        available = QRect(0, 0, width, height)

        def fits(text: str) -> bool:
            rect = metrics.boundingRect(
                available, Qt.TextFlag.TextWordWrap, text
            )
            return rect.height() <= height

        marker = "......"
        if fits(base + marker):
            display = base + marker
        else:
            low, high, best = 0, len(base), 0
            while low <= high:
                middle = (low + high) // 2
                if fits(base[:middle] + marker):
                    best = middle
                    low = middle + 1
                else:
                    high = middle - 1
            display = base[:best] + marker
        self._fitting = True
        self.text_label.setText(display)
        self._fitting = False

    def resizeEvent(self, event) -> None:  # noqa: D102 - Qt override
        super().resizeEvent(event)
        if self._full_text:
            QTimer.singleShot(0, self._fit_text)

    def mousePressEvent(self, event) -> None:  # noqa: D102 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit()
        super().mousePressEvent(event)


class NewInspirationPopup(QFrame):
    """悬浮窗下方滑出的新建灵感面板。"""

    saved = pyqtSignal()

    def __init__(
        self, data_manager: DataManager, theme: Theme, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.dm = data_manager
        self.theme = theme
        self._day = date.today()
        self._image: str | None = None
        self._anchor: QWidget | None = None
        self._anchor_pos: QPoint | None = None
        self._anim: QPropertyAnimation | None = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(400, 320)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.surface = QFrame()
        self.surface.setObjectName("floatSurface")
        self.surface.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer.addWidget(self.surface)

        layout = QVBoxLayout(self.surface)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        self.title_label = QLabel("新建灵感")
        self.title_label.setObjectName("popupTitle")
        layout.addWidget(self.title_label)

        self.title_edit = QLineEdit()
        self.title_edit.setObjectName("floatInput")
        self.title_edit.setPlaceholderText("标题（可留空，默认：新想法）")
        layout.addWidget(self.title_edit)

        self.content_edit = QTextEdit()
        self.content_edit.setObjectName("floatText")
        self.content_edit.setAcceptRichText(False)
        self.content_edit.setPlaceholderText("灵感内容（支持换行）")
        layout.addWidget(self.content_edit, 1)

        image_row = QHBoxLayout()
        self.image_label = QLabel("无图片")
        self.image_label.setObjectName("popupHint")
        choose_btn = QPushButton("选择图片…")
        remove_btn = QPushButton("移除图片")
        choose_btn.clicked.connect(self._choose_image)
        remove_btn.clicked.connect(self._remove_image)
        image_row.addWidget(self.image_label, 1)
        image_row.addWidget(choose_btn)
        image_row.addWidget(remove_btn)
        layout.addLayout(image_row)

        self.error_label = QLabel("")
        self.error_label.setObjectName("popupHint")
        layout.addWidget(self.error_label)

        buttons = QHBoxLayout()
        cancel_btn = QPushButton("取消")
        save_btn = QPushButton("保存")
        cancel_btn.clicked.connect(self.close_panel)
        save_btn.clicked.connect(self._save)
        buttons.addStretch(1)
        buttons.addWidget(cancel_btn)
        buttons.addWidget(save_btn)
        layout.addLayout(buttons)

        self.apply_theme(theme)

    def apply_theme(self, theme: Theme) -> None:
        self.theme = theme
        self.setStyleSheet(float_qss(theme))

    def open_for(
        self, day: date, anchor: QWidget, data_manager: DataManager
    ) -> None:
        self.dm = data_manager
        self._day = day
        self._anchor = anchor
        self._anchor_pos = anchor.pos()
        self._image = None
        self.title_edit.clear()
        self.content_edit.clear()
        self.error_label.clear()
        self.image_label.setText("无图片")
        self._ensure_space_below(anchor)

        target = QPoint(anchor.x(), anchor.frameGeometry().bottom() + 8)
        screen = anchor.screen().availableGeometry()
        target.setX(
            max(screen.left(), min(target.x(), screen.right() - self.width() + 1))
        )
        target.setY(
            max(
                screen.top(),
                min(target.y(), screen.bottom() - self.height() + 1),
            )
        )
        start = QPoint(target.x(), anchor.frameGeometry().bottom())
        self.move(start)
        self.show()
        self.raise_()
        self.activateWindow()
        self.title_edit.setFocus()
        if self._anim is not None:
            self._anim.stop()
        self._anim = QPropertyAnimation(self, b"pos", self)
        self._anim.setDuration(180)
        self._anim.setStartValue(start)
        self._anim.setEndValue(target)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.start()

    def _ensure_space_below(self, anchor: QWidget) -> None:
        """默认悬浮窗在屏幕底部，先上移它，给面板腾出正下方空间。"""
        screen = anchor.screen().availableGeometry()
        overflow = (
            anchor.frameGeometry().bottom() + 8 + self.height()
            - screen.bottom()
        )
        if overflow > 0:
            new_y = max(screen.top(), anchor.y() - overflow)
            anchor.move(anchor.x(), new_y)

    def close_panel(self) -> None:
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        self.hide()
        if self._anchor is not None and self._anchor_pos is not None:
            # 面板关闭后把为腾空间而抬起的悬浮窗放回原处
            self._anchor.move(self._anchor_pos)
        self._anchor = None
        self._anchor_pos = None

    def _choose_image(self) -> None:
        chosen, _filter = QFileDialog.getOpenFileName(
            self,
            "选择灵感图片",
            "",
            "图片 (*.png *.jpg *.jpeg *.webp *.gif *.bmp)",
        )
        if chosen:
            self._image = chosen
            self.image_label.setText(chosen)

    def _remove_image(self) -> None:
        self._image = None
        self.image_label.setText("无图片")

    def _save(self) -> None:
        text = self.content_edit.toPlainText().strip()
        if not text:
            self.error_label.setText("内容不能为空")
            return
        try:
            entry = self.dm.add(
                KIND_INSPIRATION,
                self._day,
                text,
                title=self.title_edit.text().strip() or None,
            )
            if self._image:
                self.dm.attach_image(self._day, entry.line_no, self._image)
        except (ValueError, IndexError, OSError) as exc:
            self.error_label.setText(str(exc))
            return
        self.close_panel()
        self.saved.emit()

    def keyPressEvent(self, event) -> None:  # noqa: D102 - Qt override
        if event.key() == Qt.Key.Key_Escape:
            self.close_panel()
            return
        super().keyPressEvent(event)


class FloatingWindow(QWidget):
    dataChanged = pyqtSignal()
    openEntryRequested = pyqtSignal(object, str, int)  # (day, kind, line_no)
    openScheduleRequested = pyqtSignal()
    openInspirationRequested = pyqtSignal()

    def __init__(self, data_manager: DataManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.dm = data_manager
        self.today = date.today()
        self.theme: Theme = get_theme("ocean")
        self._drag_offset: QPoint | None = None
        self._latest: tuple[date, Entry] | None = None
        self._new_popup: NewInspirationPopup | None = None

        self.setObjectName("floatRoot")
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnBottomHint
            | Qt.WindowType.Tool
        )
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle("今日 · 本地台历")
        self.setFixedSize(400, 300)

        self._build_ui()
        self.apply_theme(self.theme)
        self.set_opacity(100)
        self._restore_state()
        self.refresh()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 真正的背景画在这个内层面板上；顶层窗口只负责透明圆角
        self.surface = QFrame(self)
        self.surface.setObjectName("floatSurface")
        self.surface.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer.addWidget(self.surface)
        self._opacity_effect = QGraphicsOpacityEffect(self.surface)
        self._opacity_effect.setOpacity(1.0)
        self.surface.setGraphicsEffect(self._opacity_effect)

        root = QVBoxLayout(self.surface)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = QFrame()
        self.header.setObjectName("floatHeader")
        self.header.setFixedHeight(40)
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(10, 4, 6, 4)

        self.title_label = QLabel("今日")
        self.title_label.setObjectName("floatTitle")
        self.date_label = QLabel("")
        self.date_label.setObjectName("floatDate")
        header_layout.addWidget(self.title_label)
        header_layout.addWidget(self.date_label)
        header_layout.addStretch(1)

        self.close_btn = QPushButton("×")
        self.close_btn.setObjectName("floatHeaderBtn")
        self.close_btn.setFixedWidth(24)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self._hide_and_save)
        header_layout.addWidget(self.close_btn)
        root.addWidget(self.header)

        body = QHBoxLayout()
        body.setContentsMargins(8, 6, 8, 8)
        body.setSpacing(8)

        # --- 左：日程（6 成）---
        left = QVBoxLayout()
        left.setSpacing(4)
        schedule_label = ClickableLabel("日程")
        schedule_label.setObjectName("sectionLabel")
        schedule_label.clicked.connect(self.openScheduleRequested.emit)
        self.schedule_label = schedule_label
        left.addWidget(schedule_label)

        self.schedule_list = ScheduleListWidget()
        self.schedule_list.setObjectName("floatList")
        self.schedule_list.setAlternatingRowColors(True)
        self.schedule_list.setWordWrap(True)
        self.schedule_list.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.schedule_list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.schedule_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.schedule_list.setItemDelegate(
            ScheduleItemDelegate(self.schedule_list, self.theme)
        )
        self.schedule_list.itemClicked.connect(self._on_schedule_clicked)
        self.schedule_list.checkToggled.connect(self._toggle_schedule_done)
        left.addWidget(self.schedule_list, 1)

        self.schedule_input = QLineEdit()
        self.schedule_input.setObjectName("floatInput")
        self.schedule_input.setPlaceholderText("新增日程，可写 09:00 站会")
        self.schedule_input.returnPressed.connect(self.submit_schedule)
        self.schedule_input.installEventFilter(self)
        left.addWidget(self.schedule_input)
        body.addLayout(left, 6)

        # --- 右：最新灵感（4 成）---
        right = QVBoxLayout()
        right.setSpacing(4)
        inspiration_label = ClickableLabel("最新灵感")
        inspiration_label.setObjectName("sectionLabel")
        inspiration_label.clicked.connect(self.openInspirationRequested.emit)
        self.inspiration_label = inspiration_label
        right.addWidget(inspiration_label)

        self.latest_card = LatestInspirationCard()
        self.latest_card.activated.connect(self._open_latest_inspiration)
        right.addWidget(self.latest_card, 1)

        self.new_idea_btn = QPushButton("有新想法")
        self.new_idea_btn.setObjectName("floatAdd")
        self.new_idea_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_idea_btn.setFixedHeight(26)
        self.new_idea_btn.clicked.connect(self.toggle_new_inspiration)
        right.addWidget(self.new_idea_btn)
        body.addLayout(right, 4)

        root.addLayout(body, 1)

    def apply_theme(self, theme: Theme) -> None:
        self.theme = theme
        self.setStyleSheet(float_qss(theme))
        self.latest_card.theme = theme
        self.latest_card.divider.setStyleSheet(
            f"QFrame#latestDivider {{ {_divider_style(theme.text)} border: none; }}"
        )
        delegate = self.schedule_list.itemDelegate()
        if isinstance(delegate, ScheduleItemDelegate):
            delegate.set_theme(theme)
        self.schedule_list.viewport().update()
        if self._new_popup is not None:
            self._new_popup.apply_theme(theme)

    def set_opacity(self, percent: int) -> None:
        """0–100 的界面不透明度；用图形效果保证 Windows 半透明窗口也生效。"""
        self._opacity_effect.setOpacity(max(0.3, min(1.0, percent / 100)))

    # ---------- 数据 ----------

    def set_data_manager(self, data_manager: DataManager) -> None:
        self.dm = data_manager
        if self._new_popup is not None:
            self._new_popup.dm = data_manager
        self.refresh()

    def refresh(self) -> None:
        self.today = date.today()
        self.date_label.setText(
            f"  {self.today.isoformat()} {_WEEKDAYS[self.today.weekday()]}"
        )

        self.schedule_list.clear()
        schedules = self.dm.read(KIND_SCHEDULE, self.today)
        if not schedules:
            placeholder = QListWidgetItem("今天还没有日程")
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            self.schedule_list.addItem(placeholder)
        else:
            for entry in schedules:
                item = QListWidgetItem(_format_schedule_item(entry))
                item.setData(Qt.ItemDataRole.UserRole, entry)
                item.setToolTip(entry.text)
                self.schedule_list.addItem(item)

        self._latest = self.dm.latest_inspiration()
        if self._latest is None:
            self.latest_card.set_entry(None, None, None)
        else:
            day, entry = self._latest
            image_path = None
            if entry.image:
                try:
                    image_path = self.dm.resolve_image(entry.image)
                except ValueError:
                    image_path = None
            self.latest_card.set_entry(day, entry, image_path)

    # ---------- 输入 ----------

    def _parse_input(self, raw: str) -> tuple[str | None, str]:
        raw = raw.strip()
        match = _TIME_PREFIX.match(raw)
        if match:
            return match.group(1), match.group(2).strip()
        return None, raw

    def submit_schedule(self) -> None:
        when, text = self._parse_input(self.schedule_input.text())
        if not text:
            return
        try:
            self.dm.add(KIND_SCHEDULE, self.today, text, when)
        except ValueError:
            return
        self.schedule_input.clear()
        self.schedule_input.clearFocus()
        self.refresh()
        self.dataChanged.emit()

    def _toggle_schedule_done(self, entry: object) -> None:
        if not isinstance(entry, Entry):
            return
        self._blur_inputs()
        try:
            self.dm.set_done(self.today, entry.line_no, not entry.done)
        except (ValueError, IndexError):
            return
        self.refresh()
        self.dataChanged.emit()

    def toggle_new_inspiration(self) -> None:
        if self._new_popup is None:
            self._new_popup = NewInspirationPopup(self.dm, self.theme)
            self._new_popup.saved.connect(self._on_new_inspiration_saved)
        if self._new_popup.isVisible():
            self._new_popup.close_panel()
            return
        self._new_popup.open_for(self.today, self, self.dm)

    def _on_new_inspiration_saved(self) -> None:
        self.refresh()
        self.dataChanged.emit()

    # ---------- 点击行为 ----------

    def _clear_input_selections(self) -> None:
        """只取消文字选定，不清内容；失去焦点时调用。"""
        self.schedule_input.deselect()

    def _blur_inputs(self) -> None:
        """点击条目/跳转前，主动收走输入框焦点并取消选定。"""
        self.schedule_input.deselect()
        self.schedule_input.clearFocus()

    def _on_schedule_clicked(self, item: QListWidgetItem) -> None:
        entry = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(entry, Entry):
            return
        # 即使日程输入框里选中了文字，也允许点击跳转
        self._blur_inputs()
        self.openEntryRequested.emit(self.today, KIND_SCHEDULE, entry.line_no)

    def _open_latest_inspiration(self) -> None:
        self._blur_inputs()
        if self._latest is None:
            return
        day, entry = self._latest
        self.openEntryRequested.emit(day, KIND_INSPIRATION, entry.line_no)

    def eventFilter(self, obj, event) -> bool:  # noqa: D102 - Qt override
        if obj is self.schedule_input and event.type() == QEvent.Type.FocusOut:
            # 等焦点落定后再清，避免焦点在同侧切换时误伤
            QTimer.singleShot(0, self._clear_input_selections)
        return super().eventFilter(obj, event)

    # ---------- 位置记忆 ----------

    def _restore_state(self) -> None:
        settings = app_settings()
        restored = False
        x = settings.value("float/pos_x")
        y = settings.value("float/pos_y")
        if x is not None and y is not None:
            try:
                self.move(int(x), int(y))
                restored = True
            except (TypeError, ValueError):
                restored = False
        if not restored:
            # 兼容旧版本只保存 saveGeometry() 的情况
            geometry = settings.value("float/geometry")
            if geometry:
                restored = bool(self.restoreGeometry(geometry))
        self.setFixedSize(400, 300)
        if restored:
            self._ensure_on_screen()
        else:
            self._move_to_default()

    def _move_to_default(self) -> None:
        screens = QGuiApplication.screens()
        if not screens:
            return
        rect = screens[0].availableGeometry()
        self.move(
            rect.right() - self.width() - 24,
            rect.bottom() - self.height() - 24,
        )

    def _ensure_on_screen(self) -> None:
        screens = QGuiApplication.screens()
        if screens and any(
            screen.availableGeometry().intersects(self.frameGeometry())
            for screen in screens
        ):
            return
        self._move_to_default()

    def save_state(self) -> None:
        """保存当前左上角坐标。

        不再用 saveGeometry()：拖动结束时窗口管理器可能还没把最终坐标同步进
        normalGeometry()，会存到上一帧的位置；self.pos() 是即时值。
        """
        settings = app_settings()
        position = self.pos()
        settings.setValue("float/pos_x", position.x())
        settings.setValue("float/pos_y", position.y())
        settings.sync()

    def _hide_and_save(self) -> None:
        self.save_state()
        self.hide()

    # ---------- 事件 ----------

    def closeEvent(self, event) -> None:  # noqa: D102 - Qt override
        self.save_state()
        self.hide()
        event.ignore()

    def hideEvent(self, event) -> None:  # noqa: D102 - Qt override
        if self._new_popup is not None:
            self._new_popup.close_panel()
        super().hideEvent(event)

    def showEvent(self, event) -> None:  # noqa: D102 - Qt override
        self.refresh()
        self.schedule_list.doItemsLayout()
        super().showEvent(event)
        QTimer.singleShot(0, self._pin_to_bottom)

    def changeEvent(self, event) -> None:  # noqa: D102 - Qt override
        if event.type() == QEvent.Type.ActivationChange:
            if not self.isActiveWindow():
                self._clear_input_selections()
            else:
                # 点击悬浮窗会让 Windows 把它抬到前面，延迟压回最底层
                QTimer.singleShot(0, self._pin_to_bottom)
        super().changeEvent(event)

    def _pin_to_bottom(self) -> None:
        """Windows 上把窗口压到所有普通窗口下面。

        WindowStaysOnBottomHint 负责初始层级；用户点击窗口时系统仍可能把它
        提到前景，因此激活后再用 SetWindowPos(HWND_BOTTOM) 压回去。
        """
        if QGuiApplication.platformName() != "windows":
            return
        try:
            import ctypes

            hwnd = int(self.winId())
            if not hwnd:
                return
            # HWND_BOTTOM=1；NOSIZE|NOMOVE|NOACTIVATE，不改变激活状态
            ctypes.windll.user32.SetWindowPos(
                hwnd, 1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010
            )
        except (AttributeError, OSError, ValueError):
            return

    def keyPressEvent(self, event) -> None:  # noqa: D102 - Qt override
        if event.key() == Qt.Key.Key_Escape:
            self.schedule_input.clear()
            self.schedule_input.clearFocus()
            return
        super().keyPressEvent(event)

    def _drag_surface(self, widget: QWidget | None) -> bool:
        if widget is None or widget is self or widget is self.surface:
            return True
        return widget is self.header or widget is self.title_label or widget is self.date_label

    def mousePressEvent(self, event) -> None:  # noqa: D102 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if self._drag_surface(child):
                self._drag_offset = (
                    event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                )
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: D102 - Qt override
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: D102 - Qt override
        if self._drag_offset is not None:
            self._drag_offset = None
            self.save_state()
        super().mouseReleaseEvent(event)
