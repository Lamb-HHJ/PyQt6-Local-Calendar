"""程序入口。

启动时只显示悬浮窗与托盘；主窗口不自动弹出。
`--autostart` 仍由注册表自启使用，行为与普通启动一致。
"""

from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication

from app_controller import AppController


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("PyQt6LocalCalendar")
    app.setOrganizationName("PyQt6LocalCalendar")

    controller = AppController(app)
    controller.start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
