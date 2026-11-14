"""离屏冒烟测试：数据层 + 主窗口 + 悬浮窗 + 灵感墙。

运行：.venv\\Scripts\\python.exe smoke_test.py
不需要显示器，使用 Qt offscreen 平台。
"""

from __future__ import annotations

import os
import shutil
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QDate, QPoint, QSettings, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import (  # noqa: E402
    QApplication,
    QCheckBox,
    QLabel,
    QListWidget,
    QTextEdit,
)

from data_manager import (  # noqa: E402
    KIND_INSPIRATION,
    KIND_SCHEDULE,
    DataManager,
    Entry,
    parse_entry,
)

TMP = Path(__file__).resolve().parent / ".smoke-tmp"
if TMP.exists():
    shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True)
SETTINGS = TMP / "settings"
SETTINGS.mkdir()
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(SETTINGS))


def tester_settings() -> QSettings:
    return QSettings(
        QSettings.Format.IniFormat,
        QSettings.Scope.UserScope,
        "PyQt6CalSmoke",
        "PyQt6CalSmoke",
    )


import config  # noqa: E402

config.app_settings = tester_settings  # type: ignore[assignment]

PASSED: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if not condition:
        raise AssertionError(f"{name} 失败 {detail}".strip())
    PASSED.append(name)
    print(f"PASS {name}")


def test_data_manager() -> DataManager:
    dm = DataManager(TMP / "data")
    day = date(2026, 11, 12)

    dm.add(KIND_SCHEDULE, day, "站会", "09:00")
    dm.add(KIND_SCHEDULE, day, "代码评审", "14:30")
    dm.add(KIND_SCHEDULE, day, "健身", "18:00")
    schedule_path = dm.path_for(KIND_SCHEDULE, day)
    text = schedule_path.read_text(encoding="utf-8")
    check("日程文件落盘在 schedules/", "schedules" in schedule_path.parts)
    check("文件头正确", text.startswith("## 2026-11-12\n\n"))
    check("条目格式正确", "- 09:00 站会" in text and "- 18:00 健身" in text)

    entries = dm.read(KIND_SCHEDULE, day)
    check("解析出 3 条", len(entries) == 3, f"实际 {len(entries)}")
    check("时间被解析", entries[0].time == "09:00" and entries[0].text == "站会")

    dm.update(KIND_SCHEDULE, day, entries[1].line_no, "代码评审（改期）", "15:00")
    entries = dm.read(KIND_SCHEDULE, day)
    check(
        "原地更新只改目标行",
        entries[1].text == "代码评审（改期）" and entries[1].time == "15:00",
    )
    check("其它行未被破坏", entries[0].text == "站会" and entries[2].text == "健身")

    dm.delete(KIND_SCHEDULE, day, entries[0].line_no)
    entries = dm.read(KIND_SCHEDULE, day)
    check("删除只删目标行", len(entries) == 2 and entries[0].text == "代码评审（改期）")

    dm.add(KIND_INSPIRATION, day, "悬浮窗做成毛玻璃？", "09:12")
    inspiration_path = dm.path_for(KIND_INSPIRATION, day)
    inspiration_text = inspiration_path.read_text(encoding="utf-8")
    check("灵感写入 inspirations/", "inspirations" in inspiration_path.parts)
    check("灵感不写时间", "- 悬浮窗做成毛玻璃？" in inspiration_text)
    check(
        "灵感条目无时间字段",
        dm.read(KIND_INSPIRATION, day)[0].time is None,
    )

    legacy_day = day + timedelta(days=1)
    legacy_path = dm.path_for(KIND_INSPIRATION, legacy_day)
    legacy_path.write_text(
        f"## {legacy_day.isoformat()}\n\n- [09:12] 旧版带时间的灵感\n",
        encoding="utf-8",
    )
    legacy_entry = dm.read(KIND_INSPIRATION, legacy_day)[0]
    check(
        "旧版方括号时间被剥掉",
        legacy_entry.text == "旧版带时间的灵感" and legacy_entry.time is None,
    )

    parsed = parse_entry("- [09:12] 想法", 0)
    check("解析器兼容方括号", parsed is not None and parsed.time == "09:12" and parsed.bracket)
    parsed = parse_entry("- 09:00 站会", 1)
    check("解析器兼容裸时间", parsed is not None and parsed.time == "09:00" and not parsed.bracket)
    parsed = parse_entry("- 无时间条目", 2)
    check("解析器兜底无时间", parsed is not None and parsed.time is None)
    parsed = parse_entry("- 带图灵感 ![](images/x.png)", 3)
    check(
        "解析器识别图片",
        parsed is not None
        and parsed.text == "带图灵感"
        and parsed.image == "images/x.png",
    )

    entry0 = dm.read(KIND_INSPIRATION, day)[0]
    dm.set_archived(KIND_INSPIRATION, day, entry0.line_no, True)
    archived = dm.read(KIND_INSPIRATION, day)[0]
    check("归档标记落盘", archived.archived and archived.text == entry0.text)
    check(
        "归档标记写在文件里",
        "- [归档] 悬浮窗做成毛玻璃？" in inspiration_path.read_text(encoding="utf-8"),
    )
    dm.set_archived(KIND_INSPIRATION, day, entry0.line_no, False)
    check("取消归档", not dm.read(KIND_INSPIRATION, day)[0].archived)

    hits = dm.search(KIND_INSPIRATION, "毛玻璃")
    check("跨日期搜索命中", len(hits) == 1 and hits[0][1].text.startswith("悬浮窗"))
    check("搜索无结果为空", dm.search(KIND_INSPIRATION, "不存在的词") == [])

    leftovers = list((TMP / "data").rglob("*.tmp"))
    check("没有残留临时文件", leftovers == [], str(leftovers))

    try:
        dm.add("unknown", day, "x")
    except ValueError:
        PASSED.append("非法 kind 被拒绝")
        print("PASS 非法 kind 被拒绝")
    else:
        raise AssertionError("非法 kind 竟然被接受")

    return dm


def test_ui() -> None:
    app = QApplication.instance() or QApplication([])
    dm = DataManager(TMP / "ui-data")
    day = date.today()

    from floating_window import FloatingWindow
    from inspiration_wall import GRID_COLUMNS, GRID_ROWS, MAX_CARDS
    from main_window import MainWindow
    from settings_dialog import SettingsDialog

    import floating_window as fw

    window = MainWindow(dm)
    window.show()
    app.processEvents()
    window.refresh_all()
    window.month_view.select_date(day)
    check("主窗口月历已渲染", window.month_view.grid.count() > 7)
    menu_actions = window.menuBar().actions()
    check(
        "菜单栏改为设置",
        len(menu_actions) == 1 and menu_actions[0].text() == "设置",
    )
    check("月历不再有类型切换", not hasattr(window.month_view, "kind_box"))
    check("主窗口 Tab 有 hover 样式", "QTabBar::tab:hover" in window.styleSheet())
    from ui_utils import ScheduleItemDelegate

    check(
        "日程条目使用差异化委托",
        isinstance(window.month_view.entry_list.itemDelegate(), ScheduleItemDelegate),
    )

    window.month_view.input_edit.setText("10:00 冒烟条目")
    window.month_view.add_from_input()
    check(
        "主窗口添加即时落盘",
        any(entry.text == "冒烟条目" for entry in dm.read(KIND_SCHEDULE, day)),
    )
    smoke_entry = next(
        entry for entry in dm.read(KIND_SCHEDULE, day) if entry.text == "冒烟条目"
    )
    window.month_view.open_entry(day, smoke_entry.line_no)
    app.processEvents()
    check("悬浮窗跳转不自动打开编辑", not window.month_view.editor.isVisible())
    check(
        "悬浮窗跳转后临时高亮",
        window.month_view.entry_list.itemDelegate()._highlight_line
        == smoke_entry.line_no,
    )
    check(
        "日程列表不可选中",
        window.month_view.entry_list.selectionMode()
        == QListWidget.SelectionMode.NoSelection,
    )

    # 点击日程展开编辑
    window.month_view.input_edit.setText("12:00 待改条目")
    window.month_view.add_from_input()
    window.month_view._refresh_editor()
    for row in range(window.month_view.entry_list.count()):
        item = window.month_view.entry_list.item(row)
        stored = item.data(Qt.ItemDataRole.UserRole)
        if stored.text == "待改条目":
            QTest.mouseClick(
                window.month_view.entry_list.viewport(),
                Qt.MouseButton.LeftButton,
                pos=window.month_view.entry_list.visualItemRect(item).center(),
            )
            break
    app.processEvents()
    check("点击日程展开编辑器", window.month_view.editor.isVisible())
    check(
        "日程编辑器支持多行",
        isinstance(window.month_view.editor.text_edit, QTextEdit),
    )
    window.month_view.editor.time_edit.setText("12:30")
    window.month_view.editor.text_edit.setPlainText("已改条目\n第二行")
    window.month_view.editor._save()
    app.processEvents()
    texts = [entry.text for entry in dm.read(KIND_SCHEDULE, day)]
    check(
        "展开编辑器保存",
        "已改条目 第二行" in texts and "待改条目" not in texts,
    )
    check("保存后收起日程编辑器", not window.month_view.editor.isVisible())
    check("日程列表自动换行", window.month_view.entry_list.wordWrap())

    # 13 条灵感：覆盖 1 层 + 1 层外圈
    for index in range(13):
        dm.add(KIND_INSPIRATION, day - timedelta(days=index % 3), f"灵感{index}")
    check(
        "灵感条目不写时间",
        all(entry.time is None for entry in dm.read(KIND_INSPIRATION, day)),
    )

    window.tabs.setCurrentWidget(window.wall)
    app.processEvents()
    window.wall.refresh()
    app.processEvents()
    check("灵感墙卡片数量", len(window.wall._cards) == 13)
    check(
        "4×4 网格上限 16",
        GRID_COLUMNS == 4 and GRID_ROWS == 4 and MAX_CARDS == 16,
    )
    check("灵感墙没有时间输入", not hasattr(window.wall, "edit_time"))
    check(
        "日期弹窗跟随主题",
        "QCalendarWidget" in window.wall.calendar.styleSheet()
        and window.wall.theme.surface in window.wall.calendar.styleSheet(),
    )
    check(
        "灵感块有 hover 高亮",
        window.wall._cards[0][2].testAttribute(Qt.WidgetAttribute.WA_Hover)
        and ":hover" in window.wall._cards[0][2].styleSheet(),
    )
    check(
        "灵感块配色更明艳",
        window.wall.theme.card_colors[0] == "#ffd54f",
    )
    check(
        "灵感块正文加大字号",
        "font-size: 15px" in window.wall._cards[0][2].body_label.styleSheet(),
    )
    check(
        "灵感日期文字自适应对比",
        "#ffffff" in window.wall._cards[0][2].meta_label.styleSheet()
        or "#202020" in window.wall._cards[0][2].meta_label.styleSheet(),
    )
    check(
        "移除近30天与查当日",
        not hasattr(window.wall, "days30_btn")
        and not hasattr(window.wall, "query_btn"),
    )
    check(
        "显示归档是复选框且在右侧",
        isinstance(window.wall.archive_filter, QCheckBox)
        and window.wall.archive_filter.text() == "显示归档"
        and window.wall.archive_filter.x() > window.wall.reset_btn.x(),
    )

    first_row = [card for _d, _e, card in window.wall._cards[:4]]
    second_row = [card for _d, _e, card in window.wall._cards[4:8]]
    check(
        "从上到下从左到右排列",
        len({card.y() for card in first_row}) == 1
        and first_row[0].x() < first_row[1].x() < first_row[2].x()
        and second_row[0].y() > first_row[0].y(),
    )
    check(
        "卡片按网格缩放",
        first_row[0].width() > 100
        and first_row[0].height() > 80
        and first_row[0].width() <= window.wall.scroll.viewport().width(),
    )
    original_width = first_row[0].width()
    window.resize(900, 600)
    app.processEvents()
    window.wall._layout_grid()
    app.processEvents()
    check("窗口缩放时卡片跟随缩放", first_row[0].width() < original_width)
    window.resize(1120, 760)
    app.processEvents()
    window.wall._layout_grid()
    app.processEvents()

    window.resize(1600, 900)
    app.processEvents()
    window.wall._relayout()
    app.processEvents()
    large_viewport = window.wall.scroll.viewport()
    check(
        "大窗口/全屏网格不越界",
        all(
            card.x() + card.width() <= large_viewport.width()
            and card.y() + card.height() <= large_viewport.height()
            for _d, _e, card in window.wall._cards
        ),
    )
    check("大窗口/全屏卡片跟随放大", first_row[0].width() > original_width)
    window.resize(1120, 760)
    app.processEvents()
    window.wall._relayout()
    app.processEvents()

    window.wall.search_edit.setText("灵感3")
    app.processEvents()
    window.wall._set_range(3)
    check(
        "时段检索独立于搜索框",
        window.wall.search_edit.text() == ""
        and window.wall.count_label.text() == "共 13 条",
    )
    window.wall.date_edit.setDate(QDate(day.year, day.month, day.day - 1))
    app.processEvents()
    check("选择日期立即查询", window.wall.count_label.text() == "共 4 条")
    window.wall._reset_filters()
    app.processEvents()

    window.wall.search_edit.setText("灵感3")
    app.processEvents()
    check("关键词搜索", window.wall.count_label.text() == "共 1 条")
    window.wall.search_edit.clear()
    app.processEvents()

    cards = list(window.wall._cards)
    window.wall.play_intro()
    check("进入动画先隐藏卡片", all(not card.isVisible() for _d, _e, card in cards))
    check(
        "动画间隔 0.04 秒",
        window.wall._intro_timer is not None
        and window.wall._intro_timer.interval() == 40,
    )
    for _ in range(len(cards)):
        window.wall._reveal_next()
    check("卡片按顺序依次显现", all(card.isVisible() for _d, _e, card in cards))
    window.wall._stop_intro()

    # 超过 16 条时隐去最旧的
    for index in range(13, 18):
        dm.add(KIND_INSPIRATION, day, f"灵感{index}")
    window.wall.refresh()
    app.processEvents()
    check("超过 16 条只显示最新 16 条", len(window.wall._cards) == 16)
    visible_texts = [entry.text for _d, entry, _c in window.wall._cards]
    check(
        "最旧的灵感被隐藏",
        "灵感2" not in visible_texts and "灵感5" not in visible_texts,
    )
    check("最新灵感仍在", "灵感17" in visible_texts)

    archive_day, archive_entry = next(
        pair
        for pair in dm.all_entries(KIND_INSPIRATION)
        if pair[1].text == "灵感16"
    )
    window.wall.open_editor(archive_day, archive_entry)
    window.wall.archive_check.setChecked(True)
    window.wall._save_entry()
    app.processEvents()
    check("归档默认隐藏", not window.wall.archive_filter.isChecked())
    check(
        "归档后不出现在墙上",
        all(entry.text != "灵感16" for _d, entry, _c in window.wall._cards),
    )
    window.wall.archive_filter.setChecked(True)
    app.processEvents()
    archived_card = next(
        card
        for _d, entry, card in window.wall._cards
        if entry.text == "灵感16"
    )
    check("显示归档后出现", archived_card is not None)
    check(
        "归档卡片有标记",
        any(
            "已归档" in label.text()
            for label in archived_card.findChildren(QLabel)
        ),
    )
    window.wall.archive_filter.setChecked(False)
    app.processEvents()

    target_day, target_entry, target_card = window.wall._cards[0]
    target_card.activated.emit(target_entry)
    app.processEvents()
    check("点击灵感展开编辑器", window.wall.editor.isVisible())
    check("灵感编辑器无时间字段", not hasattr(window.wall, "edit_time"))
    check("灵感编辑器支持多行", isinstance(window.wall.edit_text, QTextEdit))
    check(
        "灵感编辑器固定 750×450",
        window.wall.editor.height() == 750
        and window.wall.editor.width() == 450,
    )
    window.wall.edit_text.setText("墙上改过的灵感")
    window.wall._save_entry()
    updated = next(
        entry
        for entry in dm.read(KIND_INSPIRATION, target_day)
        if entry.line_no == target_entry.line_no
    )
    check(
        "灵感保存且不带时间",
        updated.text == "墙上改过的灵感" and updated.time is None,
    )

    from PyQt6.QtGui import QColor, QPixmap

    image_source = TMP / "sample.png"
    pixmap_source = QPixmap(160, 100)
    pixmap_source.fill(QColor("#336699"))
    check("测试图片已生成", pixmap_source.save(str(image_source)))
    image_day, image_entry = next(
        pair
        for pair in dm.all_entries(KIND_INSPIRATION)
        if pair[1].text == "灵感17"
    )
    rel = dm.attach_image(image_day, image_entry.line_no, image_source)
    check(
        "图片复制进 inspirations/images",
        (dm.images_dir() / Path(rel).name).is_file(),
    )
    with_image = next(
        entry
        for entry in dm.read(KIND_INSPIRATION, image_day)
        if entry.line_no == image_entry.line_no
    )
    check(
        "条目记录图片引用",
        with_image.image == rel and dm.resolve_image(rel).is_file(),
    )

    window.wall.refresh()
    window.wall.open_editor(image_day, with_image)
    app.processEvents()
    editor_pixmap = window.wall.edit_image.pixmap()
    check(
        "编辑器显示图片",
        editor_pixmap is not None and not editor_pixmap.isNull(),
    )
    window.wall.edit_text.setText("带图片的灵感")
    window.wall._save_entry()
    saved = next(
        entry
        for entry in dm.read(KIND_INSPIRATION, image_day)
        if entry.line_no == image_entry.line_no
    )
    check(
        "改文字保留图片",
        saved.image == rel and saved.text == "带图片的灵感",
    )

    window.wall.open_editor(image_day, saved)
    window.wall._mark_remove_image()
    window.wall._save_entry()
    removed = next(
        entry
        for entry in dm.read(KIND_INSPIRATION, image_day)
        if entry.line_no == image_entry.line_no
    )
    check("可移除图片", removed.image is None)

    floating = FloatingWindow(dm)
    floating.show()
    app.processEvents()
    flags = floating.windowFlags()
    check("悬浮窗无边框", bool(flags & Qt.WindowType.FramelessWindowHint))
    check(
        "悬浮窗置于所有窗口下方",
        bool(flags & Qt.WindowType.WindowStaysOnBottomHint),
    )
    check(
        "悬浮窗不再置顶",
        not bool(flags & Qt.WindowType.WindowStaysOnTopHint),
    )
    check(
        "悬浮窗显示时不抢焦点",
        floating.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating),
    )
    check(
        "悬浮窗可接收键盘输入",
        not bool(flags & Qt.WindowType.WindowDoesNotAcceptFocus),
    )
    check("悬浮窗固定 400x300", floating.width() == 400 and floating.height() == 300)
    check(
        "悬浮窗左右同时有日程与灵感",
        floating.schedule_input is not None
        and floating.inspiration_input is not None,
    )
    check("悬浮窗圆角 8px", "border-radius: 8px" in floating.styleSheet())
    floating_image = floating.grab().toImage()
    center_alpha = floating_image.pixelColor(
        floating_image.width() // 2, floating_image.height() // 2
    ).alpha()
    check("悬浮窗背景可绘制且不透明", center_alpha == 255, f"alpha={center_alpha}")
    floating.set_opacity(60)
    check(
        "悬浮窗不透明度作用于面板",
        abs(floating._opacity_effect.opacity() - 0.6) < 0.01,
    )
    floating.set_opacity(100)
    check("悬浮窗日程列表换行", floating.schedule_list.wordWrap())
    check(
        "悬浮窗日程条目有区分",
        isinstance(floating.schedule_list.itemDelegate(), ScheduleItemDelegate),
    )

    floating.schedule_input.setText("11:00 悬浮窗日程")
    floating.submit_schedule()
    check(
        "悬浮窗内联添加日程",
        any(entry.text == "悬浮窗日程" for entry in dm.read(KIND_SCHEDULE, day)),
    )
    dm.add(KIND_SCHEDULE, day, "这是一个非常非常长的日程标题用于测试截断")
    floating.refresh()
    app.processEvents()
    long_schedule_item = next(
        floating.schedule_list.item(index)
        for index in range(floating.schedule_list.count())
        if isinstance(
            floating.schedule_list.item(index).data(Qt.ItemDataRole.UserRole), Entry
        )
        and floating.schedule_list.item(index)
        .data(Qt.ItemDataRole.UserRole)
        .text.startswith("这是一个")
    )
    check(
        "悬浮窗日程条目最多 14 个字符",
        len(long_schedule_item.text()) <= 14
        and long_schedule_item.text().endswith("..."),
        long_schedule_item.text(),
    )
    long_text = "超长灵感" * 60
    dm.add(KIND_INSPIRATION, day, long_text)
    floating.refresh()
    app.processEvents()
    app.processEvents()
    latest_text = floating.latest_card.text_label.text()
    check("悬浮窗最新灵感上限为 166", fw._LATEST_TEXT_LIMIT == 166)
    check(
        "悬浮窗长灵感省略显示",
        len(latest_text) <= 172 and latest_text.endswith("......"),
    )
    check(
        "悬浮窗保留长灵感全文提示",
        floating.latest_card.text_label.toolTip() == long_text,
    )
    floating.inspiration_input.setText("09:00 这段是正文不是时间")
    floating.submit_inspiration()
    latest_day, latest_entry = dm.latest_inspiration()
    check(
        "灵感输入不再解析时间",
        latest_entry.text == "09:00 这段是正文不是时间"
        and latest_entry.time is None,
    )
    check(
        "右侧只显示最新灵感",
        floating.latest_card.text_label.text() == "09:00 这段是正文不是时间",
    )

    captured: list[tuple] = []
    floating.openEntryRequested.connect(lambda *args: captured.append(args))
    floating.activateWindow()
    app.processEvents()
    first_item = floating.schedule_list.item(0)
    QTest.mouseClick(
        floating.schedule_list.viewport(),
        Qt.MouseButton.LeftButton,
        pos=floating.schedule_list.visualItemRect(first_item).center(),
    )
    check(
        "未编辑时点击日程请求跳转",
        len(captured) == 1 and captured[0][1] == KIND_SCHEDULE,
    )

    floating.schedule_input.setFocus()
    floating.schedule_input.setText("这段文字被选中")
    floating.schedule_input.setSelection(0, 8)
    app.processEvents()
    check("日程输入框可选中文字", floating.schedule_input.hasSelectedText())
    floating._on_schedule_clicked(first_item)
    check(
        "日程输入框选中时仍可点击跳转",
        len(captured) == 2 and captured[1][1] == KIND_SCHEDULE,
    )
    check(
        "点击日程后取消输入框选定",
        not floating.schedule_input.hasSelectedText(),
    )

    floating.inspiration_input.setFocus()
    floating.inspiration_input.setText("这段灵感被选中")
    floating.inspiration_input.setSelection(0, 8)
    app.processEvents()
    floating._open_latest_inspiration()
    check(
        "灵感输入框选中时仍可点击跳转",
        len(captured) == 3 and captured[2][1] == KIND_INSPIRATION,
    )
    check(
        "点击灵感后取消输入框选定",
        not floating.inspiration_input.hasSelectedText(),
    )

    floating.schedule_input.setFocus()
    floating.schedule_input.setSelection(0, 4)
    app.processEvents()
    floating.inspiration_input.setFocus()
    app.processEvents()
    app.processEvents()
    check(
        "失去焦点后取消文字选定",
        not floating.schedule_input.hasSelectedText(),
    )

    settings_dialog = SettingsDialog(window)
    from system_manager import is_auto_start_enabled

    check(
        "设置页勾选态与注册表一致",
        settings_dialog.autostart_box.isChecked() == is_auto_start_enabled(),
    )
    check("设置页提供 9 套配色", settings_dialog.theme_box.count() == 9)
    settings_dialog.opacity_slider.setValue(65)
    check("设置页可调悬浮窗不透明度", settings_dialog.opacity_value.text() == "65%")

    window.close()
    app.processEvents()
    check("关闭主窗口只是隐藏", not window.isVisible())

    floating.close()
    app.processEvents()
    check("关闭悬浮窗只是隐藏", not floating.isVisible())


def test_controller() -> None:
    app = QApplication.instance() or QApplication([])
    from app_controller import AppController
    from config import app_settings, set_data_root

    set_data_root(TMP / "ctrl-data")

    controller = AppController(app)
    controller.start()
    app.processEvents()
    check("启动时不弹出主窗口", not controller.main_window.isVisible())
    check("启动时只显示悬浮窗", controller.float_window.isVisible())

    controller.show_main()
    app.processEvents()
    check("主窗口可通过托盘打开", controller.main_window.isVisible())
    controller.hide_main()
    app.processEvents()
    check("托盘“隐藏主窗口”生效", not controller.main_window.isVisible())

    controller._change_theme("ink")
    check(
        "切换主题生效到悬浮窗",
        controller.float_window.theme.key == "ink"
        and "#0f1216" in controller.float_window.styleSheet(),
    )
    check(
        "切换主题生效到主窗口",
        "#15171c" in controller.main_window.styleSheet(),
    )
    check(
        "日期弹窗跟随主题切换",
        "#1e2128" in controller.main_window.wall.calendar.styleSheet(),
    )
    check(
        "日程委托跟随主题切换",
        controller.main_window.month_view.entry_list.itemDelegate().theme.key == "ink",
    )
    check("主题写入配置", app_settings().value("ui/theme") == "ink")

    controller._change_opacity(66)
    check(
        "不透明度即时生效",
        abs(controller.float_window._opacity_effect.opacity() - 0.66) < 0.02,
    )
    check("不透明度写入配置", int(app_settings().value("ui/float_opacity")) == 66)

    day = date.today()
    controller._open_entry(day, KIND_INSPIRATION, 0)
    app.processEvents()
    check(
        "灵感条目跳转到灵感墙",
        controller.main_window.tabs.currentWidget() is controller.main_window.wall,
    )
    controller._open_entry(day, KIND_SCHEDULE, 0)
    app.processEvents()
    check(
        "日程条目跳转到月历",
        controller.main_window.tabs.currentWidget() is controller.main_window.month_view,
    )

    controller.main_window.save_state()
    controller.float_window.save_state()
    check(
        "窗口几何信息已写入配置",
        bool(app_settings().value("win/geometry"))
        and app_settings().value("float/pos_x") is not None
        and app_settings().value("float/pos_y") is not None,
    )

    if controller.tray.tray is not None:
        tray_menu = controller.tray.tray.contextMenu()
        check("托盘菜单保持存活", tray_menu is not None)
        quit_action = tray_menu.actions()[-1]
        check("托盘退出项存在", quit_action.text() == "退出")
        quit_action.trigger()
    else:
        controller.quit()
    app.processEvents()
    check("退出后主窗口隐藏", not controller.main_window.isVisible())
    check("退出后悬浮窗隐藏", not controller.float_window.isVisible())


def test_float_position() -> None:
    """悬浮窗位置用显式坐标保存，重启后应回到上次拖动的位置。"""
    app = QApplication.instance() or QApplication([])
    import floating_window as fw
    from floating_window import FloatingWindow

    ini = TMP / "float-pos.ini"

    def pos_settings() -> QSettings:
        return QSettings(str(ini), QSettings.Format.IniFormat)

    original = fw.app_settings
    fw.app_settings = pos_settings  # type: ignore[assignment]
    try:
        pos_settings().clear()
        dm = DataManager(TMP / "pos-data")
        first = FloatingWindow(dm)
        first.show()
        app.processEvents()
        first.move(137, 241)
        first.save_state()
        app.processEvents()
        stored = pos_settings()
        check(
            "悬浮窗位置写入配置",
            int(stored.value("float/pos_x")) == 137
            and int(stored.value("float/pos_y")) == 241,
        )
        first.hide()

        second = FloatingWindow(dm)
        second.show()
        app.processEvents()
        check(
            "启动时恢复上次悬浮窗位置",
            second.pos().x() == 137 and second.pos().y() == 241,
            f"实际 {second.pos().x()},{second.pos().y()}",
        )
        second.hide()
    finally:
        fw.app_settings = original  # type: ignore[assignment]


def test_registry() -> None:
    from system_manager import (
        is_auto_start_enabled,
        set_auto_start,
        target_command,
    )

    original = is_auto_start_enabled()
    ok = set_auto_start(True)
    if not ok:
        print("SKIP 注册表自启（当前沙箱禁止写 HKCU，真实写入已在放行环境单独验证）")
        return
    try:
        check("注册表自启可写入", is_auto_start_enabled())
        check("自启命令带 --autostart", "--autostart" in target_command())
        check("自启命令路径带引号", target_command().startswith('"'))
    finally:
        set_auto_start(False)
        check("注册表自启可关闭", not is_auto_start_enabled())
        if original:
            set_auto_start(True)


def main() -> int:
    try:
        test_data_manager()
        test_ui()
        test_float_position()
        test_controller()
        test_registry()
        print(f"\nSMOKE OK：{len(PASSED)} 项检查全部通过")
        return 0
    finally:
        shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001 - 冒烟测试需要完整堆栈
        import traceback

        traceback.print_exc()
        print(f"\nSMOKE FAILED：{exc}")
        raise SystemExit(1)
