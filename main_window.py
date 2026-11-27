"""主窗口：月历网格 + 日程编辑区 + 灵感墙 Tab。"""

from __future__ import annotations

import calendar
import re
from datetime import date

from PyQt6.QtCore import QRect, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QAction, QFont, QFontMetrics, QPainter, QPalette, QTextCursor
from PyQt6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config import app_settings
from data_manager import KIND_SCHEDULE, DataManager, Entry
from inspiration_wall import InspirationWall
from themes import Theme, get_theme, main_qss
from ui_utils import ScheduleItemDelegate, ScheduleListWidget

_WEEKDAYS = ("一", "二", "三", "四", "五", "六", "日")
_WEEKDAY_NAMES = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")
_TIME_PREFIX = re.compile(r"^\[?(\d{1,2}:\d{2})\]?\s+(.+)$")

_INPUT_PLACEHOLDER = "输入日程，可写成 “09:00 站会”"
_HINT_DEFAULT = "回车或“添加”立即写入磁盘；点击条目会展开编辑。"


class DayCell(QPushButton):
    """月历中的一天：日期固定在左上角，摘要画在下方。"""

    def __init__(self, day: date, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.day = day
        self._summaries: list[str] = []
        self.setObjectName("dayCell")
        self.setFlat(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(62)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setText("")

    def set_content(
        self,
        summaries: list[str],
        is_today: bool,
        is_selected: bool,
    ) -> None:
        self._summaries = list(summaries)
        self.setProperty("today", is_today)
        self.setProperty("selected", is_selected)
        self.setProperty("weekend", self.day.weekday() >= 5)
        self.setToolTip(f"{self.day.isoformat()}（{_WEEKDAY_NAMES[self.day.weekday()]}）")
        self.setAccessibleName(f"{self.day.isoformat()} {_WEEKDAY_NAMES[self.day.weekday()]}")
        self.setAccessibleDescription("；".join(summaries))
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: D102 - Qt override
        # 先让 QSS 画背景/边框，再用文字绘制保证日期始终在左上角
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        color = self.palette().color(QPalette.ColorRole.ButtonText)
        painter.setPen(color)

        date_font = QFont(self.font())
        painter.setFont(date_font)
        metrics = QFontMetrics(date_font)
        date_height = metrics.height()
        painter.drawText(
            QRect(7, 4, max(0, self.width() - 14), date_height),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
            str(self.day.day),
        )

        if not self._summaries:
            return
        summary_font = QFont(self.font())
        size = summary_font.pointSizeF()
        if size > 0:
            summary_font.setPointSizeF(max(7.0, size - 1.0))
        painter.setFont(summary_font)
        painter.drawText(
            QRect(
                7,
                4 + date_height + 2,
                max(0, self.width() - 14),
                max(0, self.height() - date_height - 8),
            ),
            Qt.AlignmentFlag.AlignLeft
            | Qt.AlignmentFlag.AlignTop
            | Qt.TextFlag.TextWordWrap,
            "\n".join(self._summaries),
        )


class ScheduleEditor(QFrame):
    """展开的日程编辑层，复刻灵感墙的展开交互。"""

    changed = pyqtSignal()

    def __init__(self, data_manager: DataManager, parent: QWidget) -> None:
        super().__init__(parent)
        self.dm = data_manager
        self._day: date | None = None
        self._entry: Entry | None = None
        self.setObjectName("editorPanel")
        self.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        title = QLabel("编辑日程")
        title.setObjectName("editorTitle")
        layout.addWidget(title)

        row = QHBoxLayout()
        self.done_check = QCheckBox("已完成")
        row.addWidget(self.done_check)
        self.time_edit = QLineEdit()
        self.time_edit.setPlaceholderText("HH:MM")
        self.time_edit.setFixedWidth(80)
        row.addWidget(self.time_edit)
        row.addStretch(1)
        layout.addLayout(row)

        self.text_edit = QTextEdit()
        self.text_edit.setPlaceholderText("日程内容（支持换行）")
        self.text_edit.setAcceptRichText(False)
        self.text_edit.setMinimumHeight(110)
        layout.addWidget(self.text_edit, 1)

        self.error_label = QLabel("")
        self.error_label.setObjectName("hint")
        layout.addWidget(self.error_label)

        buttons = QHBoxLayout()
        delete_btn = QPushButton("删除")
        cancel_btn = QPushButton("取消")
        save_btn = QPushButton("保存")
        delete_btn.clicked.connect(self._delete)
        cancel_btn.clicked.connect(self.close_editor)
        save_btn.clicked.connect(self._save)
        buttons.addWidget(delete_btn)
        buttons.addStretch(1)
        buttons.addWidget(cancel_btn)
        buttons.addWidget(save_btn)
        layout.addLayout(buttons)

    def open_editor(self, day: date, entry: Entry) -> None:
        self._day = day
        self._entry = entry
        self.error_label.setText("")
        self.time_edit.setText(entry.time or "")
        self.done_check.setChecked(entry.done)
        self.text_edit.setPlainText(entry.text)
        self._position()
        self.show()
        self.raise_()
        self.text_edit.setFocus()
        self.text_edit.moveCursor(QTextCursor.MoveOperation.End)

    def close_editor(self) -> None:
        self.hide()
        self._day = None
        self._entry = None

    def _position(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        width = min(520, max(340, parent.width() - 60))
        height = min(300, max(220, parent.height() - 80))
        self.resize(width, height)
        self.move(
            (parent.width() - width) // 2,
            (parent.height() - height) // 2,
        )

    def _save(self) -> None:
        if self._day is None or self._entry is None:
            return
        text = self.text_edit.toPlainText().strip()
        if not text:
            self.error_label.setText("内容不能为空")
            return
        when = self.time_edit.text().strip() or None
        try:
            self.dm.update(
                KIND_SCHEDULE,
                self._day,
                self._entry.line_no,
                text,
                when,
                done=self.done_check.isChecked(),
            )
        except (ValueError, IndexError) as exc:
            self.error_label.setText(str(exc))
            return
        self.close_editor()
        self.changed.emit()

    def _delete(self) -> None:
        if self._day is None or self._entry is None:
            return
        try:
            self.dm.delete(KIND_SCHEDULE, self._day, self._entry.line_no)
        except IndexError as exc:
            self.error_label.setText(str(exc))
            return
        self.close_editor()
        self.changed.emit()

    def keyPressEvent(self, event) -> None:  # noqa: D102 - Qt override
        if event.key() == Qt.Key.Key_Escape:
            self.close_editor()
            return
        super().keyPressEvent(event)


class MonthView(QWidget):
    """月历 + 日程编辑区（始终显示日程）。"""

    dataChanged = pyqtSignal()
    dateSelected = pyqtSignal(object)

    def __init__(self, data_manager: DataManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.dm = data_manager
        today = date.today()
        self._year = today.year
        self._month = today.month
        self.selected_day = today
        self.theme: Theme = get_theme("ocean")

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)

        # --- 顶部导航 ---
        nav = QHBoxLayout()
        self.prev_btn = QPushButton("◀")
        self.next_btn = QPushButton("▶")
        self.today_btn = QPushButton("今天")
        self.month_title = QLabel("")
        self.month_title.setObjectName("monthTitle")
        for button in (self.prev_btn, self.next_btn, self.today_btn):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFixedHeight(30)
        nav.addWidget(self.prev_btn)
        nav.addWidget(self.next_btn)
        nav.addSpacing(12)
        nav.addWidget(self.month_title)
        nav.addStretch(1)
        nav.addWidget(self.today_btn)
        root.addLayout(nav)

        body = QHBoxLayout()
        body.setSpacing(12)
        root.addLayout(body, 1)

        # --- 左侧月历网格 ---
        grid_wrap = QVBoxLayout()
        self.grid = QGridLayout()
        self.grid.setSpacing(4)
        for column, name in enumerate(_WEEKDAYS):
            label = QLabel(name)
            label.setObjectName("weekdayLabel")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.grid.addWidget(label, 0, column)
        self.grid.setRowStretch(0, 0)
        for column in range(len(_WEEKDAYS)):
            self.grid.setColumnStretch(column, 1)
        grid_wrap.addLayout(self.grid, 1)
        body.addLayout(grid_wrap, 3)

        # --- 右侧日程区 ---
        panel = QVBoxLayout()
        panel.setSpacing(6)
        self.panel_title = QLabel("")
        self.panel_title.setObjectName("panelTitle")
        panel.addWidget(self.panel_title)

        self.entry_list = ScheduleListWidget()
        self.entry_list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.entry_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.entry_list.setAlternatingRowColors(True)
        self.entry_list.setWordWrap(True)
        self.entry_list.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.entry_list.setMouseTracking(True)
        self.entry_list.viewport().setMouseTracking(True)
        self.entry_list.setItemDelegate(
            ScheduleItemDelegate(self.entry_list, get_theme("ocean"))
        )
        self.entry_list.itemClicked.connect(self._on_item_clicked)
        self.entry_list.itemDoubleClicked.connect(self._on_item_clicked)
        self.entry_list.checkToggled.connect(self._toggle_done)
        panel.addWidget(self.entry_list, 1)

        input_row = QHBoxLayout()
        self.input_edit = QLineEdit()
        self.input_edit.setPlaceholderText(_INPUT_PLACEHOLDER)
        self.add_btn = QPushButton("添加")
        input_row.addWidget(self.input_edit, 1)
        input_row.addWidget(self.add_btn)
        panel.addLayout(input_row)

        hint = QLabel(_HINT_DEFAULT)
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        panel.addWidget(hint)

        panel_wrap = QWidget()
        panel_wrap.setLayout(panel)
        panel_wrap.setMinimumWidth(300)
        body.addWidget(panel_wrap, 2)

        self.editor = ScheduleEditor(self.dm, self)
        self.editor.changed.connect(self._after_change)
        self._highlight_timer = QTimer(self)
        self._highlight_timer.setSingleShot(True)
        self._highlight_timer.timeout.connect(self._clear_highlight)

        self.prev_btn.clicked.connect(lambda: self._shift_month(-1))
        self.next_btn.clicked.connect(lambda: self._shift_month(1))
        self.today_btn.clicked.connect(self.go_today)
        self.add_btn.clicked.connect(self.add_from_input)
        self.input_edit.returnPressed.connect(self.add_from_input)

        self.refresh()

    # ---------- 数据源 ----------

    def set_data_manager(self, data_manager: DataManager) -> None:
        self.dm = data_manager
        self.editor.dm = data_manager
        self.refresh()

    def apply_theme(self, theme: Theme) -> None:
        self.theme = theme
        delegate = self.entry_list.itemDelegate()
        if isinstance(delegate, ScheduleItemDelegate):
            delegate.set_theme(theme)
        self.entry_list.viewport().update()

    # ---------- 月历 ----------

    def refresh(self) -> None:
        self._refresh_grid()
        self._refresh_editor()

    def _shift_month(self, delta: int) -> None:
        self.editor.close_editor()
        month = self._month + delta
        year = self._year
        if month < 1:
            month = 12
            year -= 1
        elif month > 12:
            month = 1
            year += 1
        self._year, self._month = year, month
        self._refresh_grid()

    def go_today(self) -> None:
        today = date.today()
        self._year, self._month = today.year, today.month
        self.select_date(today)

    def select_date(self, day: date) -> None:
        self.editor.close_editor()
        self.selected_day = day
        self._year, self._month = day.year, day.month
        self.refresh()
        self.dateSelected.emit(day)

    def open_entry(self, day: date, line_no: int) -> None:
        """从悬浮窗跳转：只定位并高亮，不打开编辑层，也不进入选中态。"""
        self.select_date(day)
        entry = next(
            (
                item
                for item in self.dm.read(KIND_SCHEDULE, day)
                if item.line_no == line_no
            ),
            None,
        )
        if entry is not None:
            self._highlight_entry(entry.line_no)

    def _highlight_entry(self, line_no: int) -> None:
        delegate = self.entry_list.itemDelegate()
        if isinstance(delegate, ScheduleItemDelegate):
            delegate.set_highlight(line_no)
            self.entry_list.viewport().update()
            self._highlight_timer.start(2500)

    def _clear_highlight(self) -> None:
        delegate = self.entry_list.itemDelegate()
        if isinstance(delegate, ScheduleItemDelegate):
            delegate.set_highlight(None)
            self.entry_list.viewport().update()

    def _refresh_grid(self) -> None:
        self.month_title.setText(f"{self._year} 年 {self._month} 月")
        self._clear_cells()

        weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(
            self._year, self._month
        )
        for row in range(1, 7):
            self.grid.setRowStretch(row, 0)
        today = date.today()
        for row, week in enumerate(weeks, start=1):
            self.grid.setRowStretch(row, 1)
            for column, day_number in enumerate(week):
                if day_number == 0:
                    blank = QLabel("")
                    blank.setMinimumHeight(62)
                    self.grid.addWidget(blank, row, column)
                    continue
                day = date(self._year, self._month, day_number)
                entries = self.dm.read(KIND_SCHEDULE, day)
                summaries = [self._summary(entry) for entry in entries[:2]]
                if len(entries) > 2:
                    summaries.append(f"…共 {len(entries)} 条")
                cell = DayCell(day)
                cell.set_content(summaries, day == today, day == self.selected_day)
                cell.clicked.connect(lambda _checked=False, d=day: self.select_date(d))
                self.grid.addWidget(cell, row, column)

    def _clear_cells(self) -> None:
        for index in range(self.grid.count() - 1, -1, -1):
            item = self.grid.itemAt(index)
            if item is None:
                continue
            row, _column, _rowspan, _colspan = self.grid.getItemPosition(index)
            if row >= 1:
                widget = item.widget()
                if widget is not None:
                    self.grid.removeWidget(widget)
                    widget.deleteLater()
                else:
                    self.grid.removeItem(item)

    @staticmethod
    def _summary(entry: Entry) -> str:
        mark = "✓ " if entry.done else "○ "
        prefix = f"{entry.time} " if entry.time else ""
        text = f"{mark}{prefix}{entry.text}"
        return text if len(text) <= 12 else text[:11] + "…"

    # ---------- 编辑区 ----------

    def _refresh_editor(self) -> None:
        day = self.selected_day
        weekday = _WEEKDAY_NAMES[day.weekday()]
        self.panel_title.setText(f"{day.isoformat()} {weekday}")
        self.entry_list.clear()
        for entry in self.dm.read(KIND_SCHEDULE, day):
            label = f"{entry.time} {entry.text}" if entry.time else entry.text
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, entry)
            self.entry_list.addItem(item)

    def _selected_entry(self) -> Entry | None:
        item = self.entry_list.currentItem()
        if item is None:
            return None
        entry = item.data(Qt.ItemDataRole.UserRole)
        return entry if isinstance(entry, Entry) else None

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        entry = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(entry, Entry):
            self.editor.open_editor(self.selected_day, entry)

    def _toggle_done(self, entry: object) -> None:
        if not isinstance(entry, Entry):
            return
        try:
            self.dm.set_done(self.selected_day, entry.line_no, not entry.done)
        except (ValueError, IndexError):
            return
        self._after_change()

    def add_from_input(self) -> None:
        raw = self.input_edit.text().strip()
        if not raw:
            return
        when = None
        match = _TIME_PREFIX.match(raw)
        if match:
            when, raw = match.group(1), match.group(2)
        try:
            self.dm.add(KIND_SCHEDULE, self.selected_day, raw, when)
        except ValueError:
            return
        self.input_edit.clear()
        self._after_change()

    def _after_change(self) -> None:
        self._clear_highlight()
        self._refresh_grid()
        self._refresh_editor()
        self.dataChanged.emit()

    def resizeEvent(self, event) -> None:  # noqa: D102 - Qt override
        super().resizeEvent(event)
        if self.editor.isVisible():
            self.editor._position()


class MainWindow(QMainWindow):
    """主窗口：月历 / 灵感墙两个 Tab。"""

    dataChanged = pyqtSignal()

    def __init__(self, data_manager: DataManager) -> None:
        super().__init__()
        self.dm = data_manager
        self.settings_handler = None

        self.setWindowTitle("本地台历 · PyQt6 Local Calendar")
        self.resize(1120, 760)

        self.tabs = QTabWidget()
        self.month_view = MonthView(self.dm)
        self.wall = InspirationWall(self.dm)
        self.tabs.addTab(self.month_view, "月历")
        self.tabs.addTab(self.wall, "灵感墙")
        self.setCentralWidget(self.tabs)

        self.month_view.dataChanged.connect(self.dataChanged.emit)
        self.wall.dataChanged.connect(self.dataChanged.emit)
        self.tabs.currentChanged.connect(self._on_tab_changed)

        self._build_menu()
        self.apply_theme(get_theme("ocean"))
        self._restore_geometry()

    # ---------- 菜单 / 设置 ----------

    def _build_menu(self) -> None:
        settings_action = QAction("设置", self)
        settings_action.setShortcut("Ctrl+,")
        settings_action.triggered.connect(self._open_settings)
        self.menuBar().addAction(settings_action)

    def _open_settings(self) -> None:
        if callable(self.settings_handler):
            self.settings_handler()

    # ---------- 对外 ----------

    def refresh_all(self) -> None:
        self.month_view.refresh()
        self.wall.refresh()

    def apply_theme(self, theme: Theme) -> None:
        self.theme = theme
        self.setStyleSheet(main_qss(theme))
        self.month_view.apply_theme(theme)
        self.wall.apply_theme(theme)

    def open_schedule(self, day: date, line_no: int) -> None:
        self.tabs.setCurrentWidget(self.month_view)
        self.month_view.open_entry(day, line_no)

    def open_schedule_view(self) -> None:
        """悬浮窗“日程”栏目标题：打开月历并回到今天。"""
        self.tabs.setCurrentWidget(self.month_view)
        self.month_view.go_today()

    def open_inspiration(self, day: date, line_no: int) -> None:
        self.tabs.setCurrentWidget(self.wall)
        self.wall.focus_entry(day, line_no)

    def open_inspiration_view(self) -> None:
        """悬浮窗“最新灵感”栏目标题：打开灵感墙。"""
        self.tabs.setCurrentWidget(self.wall)
        self.wall.refresh()
        self.wall.play_intro()

    def set_data_manager(self, data_manager: DataManager) -> None:
        self.dm = data_manager
        self.month_view.set_data_manager(data_manager)
        self.wall.set_data_manager(data_manager)

    def save_state(self) -> None:
        app_settings().setValue("win/geometry", self.saveGeometry())

    def hide_to_tray(self) -> None:
        self.save_state()
        self.hide()

    def _restore_geometry(self) -> None:
        geometry = app_settings().value("win/geometry")
        if geometry:
            self.restoreGeometry(geometry)

    # ---------- 生命周期 ----------

    def _on_tab_changed(self, index: int) -> None:
        if self.tabs.widget(index) is self.wall:
            self.wall.play_intro()

    def closeEvent(self, event) -> None:  # noqa: D102 - Qt override
        self.save_state()
        self.hide()
        event.ignore()
