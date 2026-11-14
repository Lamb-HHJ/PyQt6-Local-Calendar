"""今日悬浮窗。

- 无边框、置于所有窗口下方、可拖动、记忆位置；固定 400×300。
- 左 6 成显示今日日程，右 4 成显示最新一条灵感，两侧都能直接输入。
- 点击条目会请求主窗口跳到对应位置；失去焦点时清空输入框里的文字选定。
"""

from __future__ import annotations

import re
from datetime import date

from PyQt6.QtCore import QEvent, QPoint, QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QGuiApplication, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from config import app_settings
from data_manager import KIND_INSPIRATION, KIND_SCHEDULE, DataManager, Entry
from themes import Theme, float_qss, get_theme
from ui_utils import ScheduleItemDelegate

_WEEKDAYS = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")
_LATEST_TEXT_LIMIT = 166  # 悬浮窗最新灵感最多展示的字符数，超出省略
_SCHEDULE_TEXT_LIMIT = 14  # 悬浮窗日程条目整行最多展示的字符数（含时间前缀）
_TIME_PREFIX = re.compile(r"^\[?(\d{1,2}:\d{2})\]?\s+(.+)$")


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


class LatestInspirationCard(QFrame):
    """右侧“最新灵感”展示块，点击可跳转到灵感墙。"""

    activated = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("latestCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(3)

        self.meta_label = QLabel("暂无灵感")
        self.meta_label.setObjectName("latestMeta")
        self.text_label = QLabel("在下方输入即可记录。")
        self.text_label.setObjectName("latestText")
        self.text_label.setWordWrap(True)
        self.image_label = QLabel("")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.hide()

        self._full_text = ""
        self._fitting = False

        layout.addWidget(self.meta_label)
        layout.addWidget(self.text_label, 1)
        layout.addWidget(self.image_label)

    def set_entry(self, day: date | None, entry: Entry | None, image_path) -> None:
        if entry is None:
            self.meta_label.setText("暂无灵感")
            self.text_label.setText("在下方输入即可记录。")
            self.text_label.setToolTip("")
            self._full_text = ""
            self.image_label.hide()
            return
        meta = day.isoformat() if day else ""
        self.meta_label.setText(meta)
        self._full_text = entry.text
        self.text_label.setToolTip(entry.text)
        self._fit_text()
        QTimer.singleShot(0, self._fit_text)
        if image_path is not None:
            pixmap = QPixmap(str(image_path))
            if not pixmap.isNull():
                self.image_label.setPixmap(
                    pixmap.scaled(
                        120,
                        80,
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


class FloatingWindow(QWidget):
    dataChanged = pyqtSignal()
    openEntryRequested = pyqtSignal(object, str, int)  # (day, kind, line_no)

    def __init__(self, data_manager: DataManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.dm = data_manager
        self.today = date.today()
        self.theme: Theme = get_theme("ocean")
        self._drag_offset: QPoint | None = None
        self._latest: tuple[date, Entry] | None = None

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
        schedule_label = QLabel("日程")
        schedule_label.setObjectName("sectionLabel")
        left.addWidget(schedule_label)

        self.schedule_list = QListWidget()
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
        inspiration_label = QLabel("最新灵感")
        inspiration_label.setObjectName("sectionLabel")
        right.addWidget(inspiration_label)

        self.latest_card = LatestInspirationCard()
        self.latest_card.activated.connect(self._open_latest_inspiration)
        right.addWidget(self.latest_card, 1)

        self.inspiration_input = QLineEdit()
        self.inspiration_input.setObjectName("floatInput")
        self.inspiration_input.setPlaceholderText("记录灵感…")
        self.inspiration_input.returnPressed.connect(self.submit_inspiration)
        self.inspiration_input.installEventFilter(self)
        right.addWidget(self.inspiration_input)
        body.addLayout(right, 4)

        root.addLayout(body, 1)

    def apply_theme(self, theme: Theme) -> None:
        self.theme = theme
        self.setStyleSheet(float_qss(theme))
        delegate = self.schedule_list.itemDelegate()
        if isinstance(delegate, ScheduleItemDelegate):
            delegate.set_theme(theme)
        self.schedule_list.viewport().update()

    def set_opacity(self, percent: int) -> None:
        """0–100 的界面不透明度；用图形效果保证 Windows 半透明窗口也生效。"""
        self._opacity_effect.setOpacity(max(0.3, min(1.0, percent / 100)))

    # ---------- 数据 ----------

    def set_data_manager(self, data_manager: DataManager) -> None:
        self.dm = data_manager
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

    def submit_inspiration(self) -> None:
        text = self.inspiration_input.text().strip()
        if not text:
            return
        try:
            self.dm.add(KIND_INSPIRATION, self.today, text)
        except ValueError:
            return
        self.inspiration_input.clear()
        self.inspiration_input.clearFocus()
        self.refresh()
        self.dataChanged.emit()

    # ---------- 点击行为 ----------

    def _clear_input_selections(self) -> None:
        """只取消文字选定，不清内容；失去焦点时调用。"""
        for editor in (self.schedule_input, self.inspiration_input):
            editor.deselect()

    def _blur_inputs(self) -> None:
        """点击条目/跳转前，主动收走输入框焦点并取消选定。"""
        for editor in (self.schedule_input, self.inspiration_input):
            editor.deselect()
            editor.clearFocus()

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
        if (
            obj in (self.schedule_input, self.inspiration_input)
            and event.type() == QEvent.Type.FocusOut
        ):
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
            self.inspiration_input.clear()
            self.inspiration_input.clearFocus()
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
