"""系统集成：注册表开机自启 + 系统托盘。"""

from __future__ import annotations

import sys
import winreg
from pathlib import Path

from PyQt6.QtCore import QObject, Qt
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "PyQt6LocalCalendar"


# ---------- 开机自启（只写 HKCU，值名固定） ----------


def target_command() -> str:
    """打包后指向 exe，开发期指向解释器 + 脚本；路径带引号。"""
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        return f'"{exe}" --autostart'
    script = Path(sys.argv[0])
    if script.suffix.lower() not in {".py", ".pyw"}:
        script = Path(__file__).resolve().with_name("main.py")
    script = script.resolve()
    return f'"{Path(sys.executable).resolve()}" "{script}" --autostart'


def is_auto_start_enabled() -> bool:
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ
        ) as key:
            value, _kind = winreg.QueryValueEx(key, APP_NAME)
            return bool(value)
    except FileNotFoundError:
        return False
    except OSError:
        return False


def set_auto_start(enabled: bool) -> bool:
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, target_command())
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass  # 已经关闭，保持幂等
        return True
    except OSError:
        return False


# ---------- 托盘 ----------


def _make_tray_icon() -> QIcon:
    """不依赖资源文件画一个日历图标，资源缺失也不会崩。"""
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#1976d2"))
    painter.drawRoundedRect(4, 4, 56, 56, 12, 12)

    painter.setBrush(QColor("#ffffff"))
    painter.drawRoundedRect(12, 18, 40, 32, 4, 4)

    painter.setPen(QColor("#1976d2"))
    painter.drawLine(12, 27, 52, 27)
    painter.setPen(QColor("#90a4ae"))
    font = QFont()
    font.setPixelSize(12)
    painter.setFont(font)
    painter.drawText(16, 41, "12")
    painter.end()
    return QIcon(pixmap)


class TrayController(QObject):
    """托盘菜单：显示 / 隐藏主窗口、显示悬浮窗、设置、退出。"""

    def __init__(
        self,
        on_show_main,
        on_hide_main,
        on_show_float,
        on_settings,
        on_quit,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_show_main = on_show_main
        self._on_hide_main = on_hide_main
        self.tray: QSystemTrayIcon | None = None

        if not QSystemTrayIcon.isSystemTrayAvailable():
            return  # 无托盘环境降级，不崩溃

        self.tray = QSystemTrayIcon(_make_tray_icon(), self)
        self.tray.setToolTip("本地台历 · PyQt6 Local Calendar")

        menu = QMenu()
        menu.addAction("显示主窗口").triggered.connect(on_show_main)
        menu.addAction("隐藏主窗口").triggered.connect(on_hide_main)
        menu.addAction("显示悬浮窗").triggered.connect(on_show_float)
        menu.addSeparator()
        menu.addAction("设置…").triggered.connect(on_settings)
        menu.addSeparator()
        menu.addAction("退出").triggered.connect(on_quit)
        # 必须持有菜单引用：QSystemTrayIcon 不接管 QMenu 的所有权，
        # 局部变量被回收会导致托盘菜单（包括“退出”）失效。
        self.menu = menu
        self.tray.setContextMenu(menu)

        self.tray.activated.connect(self._on_activated)

    def show(self) -> None:
        if self.tray is not None:
            self.tray.show()

    def hide(self) -> None:
        if self.tray is not None:
            self.tray.hide()

    def _on_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._on_show_main()
