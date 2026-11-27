"""应用控制器：把数据层、主窗口、悬浮窗、托盘和设置页装配在一起。"""

from __future__ import annotations

from datetime import date

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtWidgets import QApplication, QMessageBox

from config import app_settings, get_data_root, set_data_root
from data_manager import KIND_INSPIRATION, DataManager
from floating_window import FloatingWindow
from main_window import MainWindow
from settings_dialog import SettingsDialog
from system_manager import TrayController
from themes import DEFAULT_THEME, get_theme


class AppController(QObject):
    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self.app = app
        # 关闭主窗口只是隐藏，进程必须继续活着（托盘常驻）
        self.app.setQuitOnLastWindowClosed(False)
        self.app.setApplicationName("PyQt6LocalCalendar")
        self.app.setOrganizationName("PyQt6LocalCalendar")

        self.dm = DataManager(get_data_root())
        self.main_window = MainWindow(self.dm)
        self.float_window = FloatingWindow(self.dm)

        theme_key = str(app_settings().value("ui/theme", DEFAULT_THEME) or DEFAULT_THEME)
        self.theme = get_theme(theme_key)
        self.main_window.apply_theme(self.theme)
        self.float_window.apply_theme(self.theme)
        self.float_opacity = self._read_opacity()
        self.float_window.set_opacity(self.float_opacity)

        self.main_window.settings_handler = self.open_settings
        self.main_window.dataChanged.connect(self._on_main_changed)
        self.float_window.dataChanged.connect(self._on_float_changed)
        self.float_window.openEntryRequested.connect(self._open_entry)
        self.float_window.openScheduleRequested.connect(self._open_schedule_view)
        self.float_window.openInspirationRequested.connect(self._open_inspiration_view)

        self.tray = TrayController(
            on_show_main=self.show_main,
            on_hide_main=self.hide_main,
            on_show_float=self.show_float,
            on_settings=self.open_settings,
            on_quit=self.quit,
            parent=self,
        )

        # 跨天时自动刷新，避免悬浮窗停在前一天
        self._day_timer = QTimer(self)
        self._day_timer.setInterval(60_000)
        self._day_timer.timeout.connect(self._check_day_change)
        self._day_timer.start()

    # ---------- 启动 ----------

    def start(self) -> None:
        self.tray.show()
        # 启动时只出现悬浮窗；主窗口由悬浮窗按钮或托盘打开
        self.float_window.show()
        self.main_window.hide()

    # ---------- 联动 ----------

    def _on_main_changed(self) -> None:
        self.float_window.refresh()

    def _on_float_changed(self) -> None:
        self.main_window.refresh_all()

    def _check_day_change(self) -> None:
        if self.float_window.today != date.today():
            self.float_window.refresh()
            self.main_window.refresh_all()

    def _open_entry(self, day: date, kind: str, line_no: int) -> None:
        self.show_main()
        if kind == KIND_INSPIRATION:
            self.main_window.open_inspiration(day, line_no)
        else:
            self.main_window.open_schedule(day, line_no)

    def _open_schedule_view(self) -> None:
        self.show_main()
        self.main_window.open_schedule_view()

    def _open_inspiration_view(self) -> None:
        self.show_main()
        self.main_window.open_inspiration_view()

    # ---------- 托盘 ----------

    def show_main(self) -> None:
        self.main_window.showNormal()
        self.main_window.raise_()
        self.main_window.activateWindow()

    def hide_main(self) -> None:
        self.main_window.hide_to_tray()

    def show_float(self) -> None:
        self.float_window.show()

    # ---------- 设置 ----------

    def open_settings(self) -> None:
        dialog = SettingsDialog(
            self.main_window,
            current_theme=self.theme.key,
            float_opacity=self.float_opacity,
        )
        dialog.dataRootChanged.connect(self._change_data_root)
        dialog.themeChanged.connect(self._change_theme)
        dialog.floatOpacityChanged.connect(self._change_opacity)
        dialog.exec()

    def _read_opacity(self) -> int:
        raw = app_settings().value("ui/float_opacity", 100)
        try:
            return max(30, min(100, int(raw)))
        except (TypeError, ValueError):
            return 100

    def _change_opacity(self, value: int) -> None:
        self.float_opacity = max(30, min(100, int(value)))
        app_settings().setValue("ui/float_opacity", self.float_opacity)
        self.float_window.set_opacity(self.float_opacity)

    def _change_theme(self, key: str) -> None:
        self.theme = get_theme(key)
        app_settings().setValue("ui/theme", self.theme.key)
        self.main_window.apply_theme(self.theme)
        self.float_window.apply_theme(self.theme)

    def _change_data_root(self, path: str) -> None:
        try:
            data_manager = DataManager(path)
        except OSError as exc:
            QMessageBox.warning(
                self.main_window,
                "数据目录不可用",
                f"无法使用这个目录：\n{path}\n\n{exc}",
            )
            return
        set_data_root(path)
        self.dm = data_manager
        self.main_window.set_data_manager(self.dm)
        self.float_window.set_data_manager(self.dm)

    # ---------- 退出 ----------

    def quit(self) -> None:
        self.main_window.save_state()
        self.float_window.save_state()
        self.float_window.hide()
        self.main_window.hide()
        self.tray.hide()
        self.app.quit()
