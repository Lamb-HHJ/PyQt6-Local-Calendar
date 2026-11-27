"""灵感便签墙：自适应 4×4 网格，支持日期筛选与展开编辑。"""

from __future__ import annotations

from datetime import date, timedelta

from PyQt6.QtCore import (
    QDate,
    QParallelAnimationGroup,
    QPropertyAnimation,
    QRect,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QPixmap, QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import (
    QCalendarWidget,
    QCheckBox,
    QDateEdit,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from data_manager import (
    DEFAULT_INSPIRATION_TITLE,
    KEEP_IMAGE,
    KIND_INSPIRATION,
    DataManager,
    Entry,
)
from themes import Theme, calendar_qss, get_theme


def _readable_text_color(background: str) -> str:
    """按背景亮度选深色或白色文字，保证明艳卡片上的日期清晰。"""
    value = background.lstrip("#")
    red = int(value[0:2], 16)
    green = int(value[2:4], 16)
    blue = int(value[4:6], 16)
    brightness = 0.299 * red + 0.587 * green + 0.114 * blue
    return "#202020" if brightness >= 160 else "#ffffff"


def _divider_style(text_color: str) -> str:
    color = QColor(text_color)
    return (
        f"background: rgba({color.red()}, {color.green()}, {color.blue()}, 25%);"
    )

GRID_COLUMNS = 4
GRID_ROWS = 4
MAX_CARDS = GRID_COLUMNS * GRID_ROWS  # 16
CARD_GAP = 10

# 4×4 配色模板：同一行/列不重复，所有相邻（含对角）块也不重复。
COLOR_PATTERN = (
    (0, 1, 2, 3),
    (2, 3, 0, 1),
    (1, 4, 5, 2),
    (3, 0, 1, 4),
)


class InspirationCard(QFrame):
    activated = pyqtSignal(object)

    def __init__(
        self,
        day: date,
        entry: Entry,
        theme: Theme,
        image_path,
        highlighted: bool = False,
        color_index: int = 0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.day = day
        self.entry = entry
        self.setObjectName("inspirationCard")
        pattern_row = (color_index // GRID_COLUMNS) % GRID_ROWS
        pattern_col = color_index % GRID_COLUMNS
        pattern = COLOR_PATTERN[pattern_row][pattern_col]
        background = theme.card_colors[pattern % len(theme.card_colors)]
        self.background = background
        card_text = _readable_text_color(background)
        border = theme.accent if highlighted else theme.border
        width = 2 if highlighted else 1
        self.setStyleSheet(
            f"#inspirationCard {{ background: {background}; border: {width}px solid"
            f" {border}; border-radius: 8px; }}"
            f"#inspirationCard:hover {{ border: 2px solid {theme.accent}; }}"
        )
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(90, 70)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(3)

        meta = QLabel(
            ("已归档 · " if entry.archived else "") + day.isoformat()
        )
        meta.setStyleSheet(f"color: {card_text}; font-size: 11px;")
        layout.addWidget(meta)
        self.meta_label = meta

        title = QLabel(entry.title or DEFAULT_INSPIRATION_TITLE)
        title.setWordWrap(True)
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setStyleSheet(
            f"color: {card_text}; font-size: 14px; font-weight: bold;"
        )
        layout.addWidget(title)
        self.title_label = title

        divider = QFrame()
        divider.setObjectName("cardDivider")
        divider.setFixedHeight(1)
        divider.setStyleSheet(
            f"QFrame#cardDivider {{ {_divider_style(card_text)} border: none; }}"
        )
        layout.addWidget(divider)
        self.divider = divider

        body = QLabel(entry.text)
        body.setWordWrap(True)
        body.setTextFormat(Qt.TextFormat.PlainText)
        body.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        body.setStyleSheet(f"color: {card_text}; font-size: 13px;")
        layout.addWidget(body, 1)
        self.body_label = body

        self._image_pixmap = QPixmap(str(image_path)) if image_path else QPixmap()
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.image_label)
        self._update_image()

        self.setToolTip(
            f"{day.isoformat()} · {entry.title or DEFAULT_INSPIRATION_TITLE}\n"
            f"{entry.text}\n点击展开编辑"
        )

    def resizeEvent(self, event) -> None:  # noqa: D102 - Qt override
        super().resizeEvent(event)
        self._update_image()

    def _update_image(self) -> None:
        if self._image_pixmap.isNull():
            self.image_label.hide()
            return
        target_width = max(40, self.width() - 24)
        target_height = max(30, self.height() // 3)
        self.image_label.setPixmap(
            self._image_pixmap.scaled(
                target_width,
                target_height,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        self.image_label.show()

    def mousePressEvent(self, event) -> None:  # noqa: D102 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit(self.entry)
        super().mousePressEvent(event)


class InspirationWall(QWidget):
    dataChanged = pyqtSignal()

    def __init__(self, data_manager: DataManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.dm = data_manager
        self.theme: Theme = get_theme("ocean")
        self._cards: list[tuple[date, Entry, InspirationCard]] = []
        self._highlight: tuple[date, int] | None = None
        self._single_day: date | None = None
        self._range: tuple[date, date] | None = None
        self._edit_day: date | None = None
        self._edit_entry: Entry | None = None
        self._new_mode = False
        self._pending_image: str | None = None
        self._remove_image = False
        self._intro_group: QParallelAnimationGroup | None = None
        self._layout_timer = QTimer(self)
        self._layout_timer.setSingleShot(True)
        self._layout_timer.timeout.connect(self._relayout)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)

        top = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索全部灵感：关键词、日期…")
        self.search_edit.setClearButtonEnabled(True)
        self.count_label = QLabel("")
        self.count_label.setObjectName("hint")
        top.addWidget(self.search_edit, 1)
        top.addWidget(self.count_label)
        root.addLayout(top)

        filters = QHBoxLayout()
        filters.setSpacing(6)
        self.today_btn = QPushButton("今日")
        self.days3_btn = QPushButton("近3天")
        self.days7_btn = QPushButton("近7天")
        for button in (self.today_btn, self.days3_btn, self.days7_btn):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        self.date_edit.setFixedWidth(120)
        self.calendar = self.date_edit.calendarWidget()
        if self.calendar is None:
            self.calendar = QCalendarWidget(self)
            self.date_edit.setCalendarWidget(self.calendar)
        self.calendar.setVerticalHeaderFormat(
            QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader
        )
        self.calendar.setGridVisible(False)
        self.calendar.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        self._style_calendar(self.theme)
        self.archive_filter = QCheckBox("显示归档")
        self.archive_filter.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_btn = QPushButton("重置")
        self.reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        filters.addWidget(self.today_btn)
        filters.addWidget(self.days3_btn)
        filters.addWidget(self.days7_btn)
        filters.addSpacing(10)
        filters.addWidget(self.date_edit)
        filters.addWidget(self.reset_btn)
        filters.addStretch(1)
        filters.addWidget(self.archive_filter)
        root.addLayout(filters)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.canvas = QWidget()
        self.canvas.setObjectName("wallCanvas")
        self.scroll.setWidget(self.canvas)
        root.addWidget(self.scroll, 1)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        self.new_btn = QPushButton("有新想法")
        self.new_btn.setObjectName("newIdeaBtn")
        self.new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_btn.setFixedHeight(26)
        bottom.addWidget(self.new_btn)
        root.addLayout(bottom)

        self._build_editor()
        self.search_edit.textChanged.connect(self._on_search_changed)
        self.today_btn.clicked.connect(lambda: self._set_range(1))
        self.days3_btn.clicked.connect(lambda: self._set_range(3))
        self.days7_btn.clicked.connect(lambda: self._set_range(7))
        self.date_edit.dateChanged.connect(self._on_date_changed)
        self.archive_filter.toggled.connect(lambda _checked: self.refresh())
        self.reset_btn.clicked.connect(self._reset_filters)
        self.new_btn.clicked.connect(lambda: self.open_new())
        self.refresh()

    # ---------- 展开编辑层 ----------

    def _build_editor(self) -> None:
        self.editor = QFrame(self)
        self.editor.setObjectName("editorPanel")
        self.editor.hide()

        layout = QVBoxLayout(self.editor)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        title = QLabel("编辑灵感")
        title.setObjectName("editorTitle")
        self.editor_title = title
        layout.addWidget(title)

        self.edit_title = QLineEdit()
        self.edit_title.setPlaceholderText("标题（可留空，默认：新想法）")
        layout.addWidget(self.edit_title)

        self.edit_text = QTextEdit()
        self.edit_text.setPlaceholderText("灵感内容（支持换行）")
        self.edit_text.setAcceptRichText(False)
        self.edit_text.setMinimumHeight(160)
        layout.addWidget(self.edit_text, 6)

        self.edit_image = QLabel("暂无图片")
        self.edit_image.setObjectName("editorImage")
        self.edit_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.edit_image, 4)

        image_row = QHBoxLayout()
        choose_btn = QPushButton("选择图片…")
        remove_btn = QPushButton("移除图片")
        choose_btn.clicked.connect(self._choose_image)
        remove_btn.clicked.connect(self._mark_remove_image)
        image_row.addWidget(choose_btn)
        image_row.addWidget(remove_btn)
        image_row.addStretch(1)
        layout.addLayout(image_row)

        self.archive_check = QCheckBox("归档（默认不在墙上显示）")
        layout.addWidget(self.archive_check)

        buttons = QHBoxLayout()
        self.editor_error = QLabel("")
        self.editor_error.setObjectName("hint")
        delete_btn = QPushButton("删除")
        cancel_btn = QPushButton("取消")
        save_btn = QPushButton("保存")
        self.delete_btn = delete_btn
        delete_btn.clicked.connect(self._delete_entry)
        cancel_btn.clicked.connect(self.close_editor)
        save_btn.clicked.connect(self._save_entry)
        buttons.addWidget(self.editor_error, 1)
        buttons.addWidget(delete_btn)
        buttons.addWidget(cancel_btn)
        buttons.addWidget(save_btn)
        layout.addLayout(buttons)

    def open_editor(self, day: date, entry: Entry) -> None:
        window = self.window()
        if window is not None and self.editor.parentWidget() is not window:
            self.editor.setParent(window)
        self._edit_day = day
        self._edit_entry = entry
        self._new_mode = False
        self._pending_image = None
        self._remove_image = False
        self.editor_error.setText("")
        self.editor_title.setText("编辑灵感")
        self.delete_btn.show()
        self.edit_title.setText(entry.title or "")
        self.edit_text.setPlainText(entry.text)
        self.archive_check.setChecked(entry.archived)
        self._position_editor()
        self._show_editor_image(self._resolve(entry))
        self.editor.show()
        self.editor.raise_()
        self.edit_text.setFocus()
        self.edit_text.moveCursor(QTextCursor.MoveOperation.End)

    def open_new(self, day: date | None = None) -> None:
        """从“有新想法”按钮打开空白编辑层。"""
        window = self.window()
        if window is not None and self.editor.parentWidget() is not window:
            self.editor.setParent(window)
        self._edit_day = day or date.today()
        self._edit_entry = None
        self._new_mode = True
        self._pending_image = None
        self._remove_image = False
        self.editor_error.setText("")
        self.editor_title.setText("新建灵感")
        self.delete_btn.hide()
        self.edit_title.clear()
        self.edit_text.clear()
        self.archive_check.setChecked(False)
        self._position_editor()
        self._show_editor_image(None)
        self.editor.show()
        self.editor.raise_()
        self.edit_title.setFocus()

    def close_editor(self) -> None:
        self.editor.hide()
        self._edit_day = None
        self._edit_entry = None
        self._new_mode = False
        self._pending_image = None
        self._remove_image = False

    def _position_editor(self) -> None:
        # 固定 750 高、450 宽（高的 0.6 倍）；挂到主窗口上居中，避免被灵感墙高度裁切
        width = 450
        height = 750
        parent = self.editor.parentWidget()
        if parent is None:
            return
        x = max(0, (parent.width() - width) // 2)
        y = max(0, (parent.height() - height) // 2)
        self.editor.setGeometry(x, y, width, height)

    def _resolve(self, entry: Entry):
        if not entry.image:
            return None
        try:
            return self.dm.resolve_image(entry.image)
        except ValueError:
            return None

    def _show_editor_image(self, path) -> None:
        if path is None:
            self.edit_image.setPixmap(QPixmap())
            self.edit_image.setText("暂无图片")
            return
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            self.edit_image.setPixmap(QPixmap())
            self.edit_image.setText("图片缺失")
            return
        self.edit_image.setText("")
        self.edit_image.setPixmap(
            pixmap.scaled(
                self.editor.width() - 40,
                max(120, int(self.editor.height() * 0.32)),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _choose_image(self) -> None:
        chosen, _filter = QFileDialog.getOpenFileName(
            self,
            "选择灵感图片",
            "",
            "图片 (*.png *.jpg *.jpeg *.webp *.gif *.bmp)",
        )
        if not chosen:
            return
        self._pending_image = chosen
        self._remove_image = False
        self._show_editor_image(chosen)

    def _mark_remove_image(self) -> None:
        self._pending_image = None
        self._remove_image = True
        self._show_editor_image(None)

    def _save_entry(self) -> None:
        if self._edit_day is None:
            return
        text = self.edit_text.toPlainText().strip()
        if not text:
            self.editor_error.setText("内容不能为空")
            return
        title = self.edit_title.text().strip() or DEFAULT_INSPIRATION_TITLE
        was_new = self._new_mode
        try:
            if self._new_mode:
                entry = self.dm.add(
                    KIND_INSPIRATION,
                    self._edit_day,
                    text,
                    title=title,
                )
                if self._pending_image:
                    self.dm.attach_image(
                        self._edit_day,
                        entry.line_no,
                        self._pending_image,
                    )
            else:
                if self._edit_entry is None:
                    return
                self.dm.update(
                    KIND_INSPIRATION,
                    self._edit_day,
                    self._edit_entry.line_no,
                    text,
                    None,
                    image=None if self._remove_image else KEEP_IMAGE,
                    archived=self.archive_check.isChecked(),
                    title=title,
                )
                if self._pending_image:
                    self.dm.attach_image(
                        self._edit_day,
                        self._edit_entry.line_no,
                        self._pending_image,
                    )
        except (ValueError, IndexError, OSError) as exc:
            self.editor_error.setText(str(exc))
            return
        self.close_editor()
        self.refresh()
        if was_new:
            self.play_intro()
        self.dataChanged.emit()

    def _delete_entry(self) -> None:
        if self._edit_day is None or self._edit_entry is None:
            return
        try:
            self.dm.delete(
                KIND_INSPIRATION, self._edit_day, self._edit_entry.line_no
            )
        except IndexError as exc:
            self.editor_error.setText(str(exc))
            return
        self.close_editor()
        self.refresh()
        self.dataChanged.emit()

    # ---------- 日期筛选 ----------

    def _set_range(self, days: int) -> None:
        today = date.today()
        self._range = (today - timedelta(days=days - 1), today)
        self._single_day = None
        self._clear_search()
        self.refresh()
        self.play_intro()

    def _query_single_day(self) -> None:
        self._single_day = self.date_edit.date().toPyDate()
        self._range = None
        self._clear_search()
        self.refresh()
        self.play_intro()

    def _on_date_changed(self, _date) -> None:
        # 选择日期即时生效，不再需要“查当日”按钮
        self._query_single_day()

    def _reset_filters(self) -> None:
        self._single_day = None
        self._range = None
        self._clear_search()
        self.refresh()
        self.play_intro()

    def _clear_search(self) -> None:
        self.search_edit.blockSignals(True)
        self.search_edit.clear()
        self.search_edit.blockSignals(False)

    def _on_search_changed(self, text: str) -> None:
        if text.strip():
            self._single_day = None
            self._range = None
        self.refresh()

    # ---------- 数据 ----------

    def _style_calendar(self, theme: Theme) -> None:
        self.calendar.setStyleSheet(calendar_qss(theme))
        neutral = QTextCharFormat()
        neutral.setForeground(QColor(theme.text))
        self.calendar.setHeaderTextFormat(neutral)
        for weekday in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
            self.calendar.setWeekdayTextFormat(weekday, neutral)

    def apply_theme(self, theme: Theme) -> None:
        self.theme = theme
        self._style_calendar(theme)
        self.refresh()

    def set_data_manager(self, data_manager: DataManager) -> None:
        self.dm = data_manager
        self.refresh()

    def focus_entry(self, day: date, line_no: int) -> None:
        self._highlight = (day, line_no)
        self._single_day = None
        self._range = None
        entry = next(
            (
                item
                for item in self.dm.read(KIND_INSPIRATION, day)
                if item.line_no == line_no
            ),
            None,
        )
        if (
            entry is not None
            and entry.archived
            and not self.archive_filter.isChecked()
        ):
            self.archive_filter.blockSignals(True)
            self.archive_filter.setChecked(True)
            self.archive_filter.blockSignals(False)
        self.search_edit.blockSignals(True)
        self.search_edit.clear()
        self.search_edit.blockSignals(False)
        self.refresh()

    def _filtered_entries(self) -> list[tuple[date, Entry]]:
        if self._single_day is not None:
            matches = [
                pair
                for pair in self.dm.all_entries(KIND_INSPIRATION)
                if pair[0] == self._single_day
            ]
        elif self._range is not None:
            low, high = self._range
            matches = [
                pair
                for pair in self.dm.all_entries(KIND_INSPIRATION)
                if low <= pair[0] <= high
            ]
        else:
            matches = self.dm.search(KIND_INSPIRATION, self.search_edit.text())
        if self.archive_filter is not None and not self.archive_filter.isChecked():
            matches = [pair for pair in matches if not pair[1].archived]
        matches.sort(key=lambda pair: (pair[0], pair[1].line_no))
        return matches

    def refresh(self) -> None:
        self._stop_intro()
        self.close_editor()
        self._clear_cards()
        matches = self._filtered_entries()
        self.count_label.setText(f"共 {len(matches)} 条")

        if not matches:
            hint = QLabel(
                "这个范围里还没有灵感。\n点击右下角“有新想法”，或换一个日期/关键词。"
            )
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hint.setStyleSheet(f"color: {self.theme.subtext}; padding: 40px;")
            hint.setParent(self.canvas)
            hint.setGeometry(20, 20, 500, 120)
            hint.show()
            self._cards = []
            return

        for color_index, (day, entry) in enumerate(matches):
            highlighted = self._highlight == (day, entry.line_no)
            card = InspirationCard(
                day,
                entry,
                self.theme,
                self._resolve(entry),
                highlighted,
                color_index,
                self.canvas,
            )
            card.activated.connect(
                lambda selected_entry, d=day: self.open_editor(d, selected_entry)
            )
            card.show()
            self._cards.append((day, entry, card))

        self._layout_grid()
        QTimer.singleShot(0, self._layout_grid)
        self._highlight = None

    # ---------- 4×4 自适应网格 ----------

    def _layout_grid(self) -> None:
        viewport = self.scroll.viewport()
        width = max(viewport.width(), 320)
        height = max(viewport.height(), 240)
        count = len(self._cards)
        rows = max(GRID_ROWS, (count + GRID_COLUMNS - 1) // GRID_COLUMNS)

        cell_width = max(80, (width - CARD_GAP * (GRID_COLUMNS + 1)) // GRID_COLUMNS)
        cell_height = max(70, (height - CARD_GAP * (GRID_ROWS + 1)) // GRID_ROWS)
        canvas_height = max(
            height, CARD_GAP + rows * (cell_height + CARD_GAP)
        )
        self.canvas.setMinimumHeight(canvas_height)
        self.canvas.resize(width, canvas_height)

        for index, (_day, _entry, card) in enumerate(self._cards):
            row = index // GRID_COLUMNS
            column = index % GRID_COLUMNS
            card.setFixedSize(cell_width, cell_height)
            card.move(
                CARD_GAP + column * (cell_width + CARD_GAP),
                CARD_GAP + row * (cell_height + CARD_GAP),
            )
            card.raise_()

    # ---------- 进入动画 ----------

    def play_intro(self) -> None:
        self._stop_intro()
        if not self._cards:
            return
        group = QParallelAnimationGroup(self)
        for _day, _entry, card in self._cards:
            effect = QGraphicsOpacityEffect(card)
            effect.setOpacity(0.0)
            card.setGraphicsEffect(effect)
            card.show()
            card.raise_()
            animation = QPropertyAnimation(effect, b"opacity", group)
            animation.setDuration(400)  # 0.4 秒，整体不超过 0.5 秒
            animation.setStartValue(0.0)
            animation.setEndValue(1.0)
            group.addAnimation(animation)
        self._intro_group = group
        group.start()

    def _stop_intro(self) -> None:
        if self._intro_group is not None:
            self._intro_group.stop()
            self._intro_group.deleteLater()
            self._intro_group = None
        for _day, _entry, card in self._cards:
            effect = card.graphicsEffect()
            if isinstance(effect, QGraphicsOpacityEffect):
                effect.setOpacity(1.0)

    # ---------- 清理 / 事件 ----------

    def _clear_cards(self) -> None:
        for _day, _entry, card in self._cards:
            card.hide()
            card.setParent(None)
            card.deleteLater()
        self._cards = []
        for child in self.canvas.findChildren(QLabel):
            child.hide()
            child.setParent(None)
            child.deleteLater()

    def _schedule_layout(self) -> None:
        if self._cards:
            self._layout_timer.start(0)

    def _relayout(self) -> None:
        if self._cards and self.isVisible():
            self._layout_grid()

    def showEvent(self, event) -> None:  # noqa: D102 - Qt override
        super().showEvent(event)
        self._schedule_layout()

    def resizeEvent(self, event) -> None:  # noqa: D102 - Qt override
        super().resizeEvent(event)
        if self.editor.isVisible():
            self._position_editor()
        self._schedule_layout()
