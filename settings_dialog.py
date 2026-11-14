"""设置页：开机自启开关（从注册表反读）与数据目录配置。"""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
)

from config import get_data_root, set_data_root
from system_manager import is_auto_start_enabled, set_auto_start
from themes import DEFAULT_THEME, THEMES


class SettingsDialog(QDialog):
    dataRootChanged = pyqtSignal(str)
    themeChanged = pyqtSignal(str)
    floatOpacityChanged = pyqtSignal(int)

    def __init__(
        self,
        parent=None,
        current_theme: str = DEFAULT_THEME,
        float_opacity: int = 100,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.setMinimumWidth(520)
        # 悬浮窗始终置顶，设置页也必须压在上面，否则会被挡住
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        root = QVBoxLayout(self)

        # --- 外观 ---
        appearance_group = QGroupBox("外观")
        appearance_layout = QVBoxLayout(appearance_group)
        theme_form = QFormLayout()
        self.theme_box = QComboBox()
        for key, theme in THEMES.items():
            self.theme_box.addItem(theme.name, key)
        index = self.theme_box.findData(current_theme)
        if index >= 0:
            self.theme_box.setCurrentIndex(index)
        self.theme_box.currentIndexChanged.connect(self._on_theme_changed)
        theme_form.addRow("配色", self.theme_box)
        appearance_layout.addLayout(theme_form)
        root.addWidget(appearance_group)

        # --- 悬浮窗 ---
        float_group = QGroupBox("悬浮窗")
        float_layout = QVBoxLayout(float_group)
        opacity_row = QHBoxLayout()
        opacity_label = QLabel("不透明度")
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(30, 100)
        self.opacity_slider.setValue(max(30, min(100, float_opacity)))
        self.opacity_value = QLabel(f"{self.opacity_slider.value()}%")
        self.opacity_value.setFixedWidth(42)
        self.opacity_slider.valueChanged.connect(self._on_opacity_changed)
        opacity_row.addWidget(opacity_label)
        opacity_row.addWidget(self.opacity_slider, 1)
        opacity_row.addWidget(self.opacity_value)
        float_layout.addLayout(opacity_row)
        root.addWidget(float_group)

        # --- 启动 ---
        startup_group = QGroupBox("启动")
        startup_layout = QVBoxLayout(startup_group)
        self.autostart_box = QCheckBox("开机自动启动")
        self.autostart_box.setChecked(is_auto_start_enabled())
        self.autostart_box.toggled.connect(self._on_autostart_toggled)
        startup_layout.addWidget(self.autostart_box)
        note = QLabel(
            "开关直接写入 HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run，"
            "值名 PyQt6LocalCalendar。"
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #909399; font-size: 12px;")
        startup_layout.addWidget(note)
        root.addWidget(startup_group)

        # --- 数据目录 ---
        data_group = QGroupBox("数据")
        data_layout = QVBoxLayout(data_group)
        form = QFormLayout()
        row = QHBoxLayout()
        self.data_edit = QLineEdit(str(get_data_root()))
        self.data_edit.setReadOnly(True)
        browse_btn = QPushButton("更改…")
        browse_btn.clicked.connect(self._choose_data_root)
        row.addWidget(self.data_edit, 1)
        row.addWidget(browse_btn)
        form.addRow("数据目录", row)
        data_layout.addLayout(form)
        hint = QLabel("日程写入 schedules/，灵感写入 inspirations/；切换后立即生效。")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #909399; font-size: 12px;")
        data_layout.addWidget(hint)
        root.addWidget(data_group)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.clicked.connect(self.accept)
        root.addWidget(buttons)

    # ---------- 外观 ----------

    def _on_theme_changed(self, _index: int) -> None:
        self.themeChanged.emit(self.theme_box.currentData())

    def _on_opacity_changed(self, value: int) -> None:
        self.opacity_value.setText(f"{value}%")
        self.floatOpacityChanged.emit(value)

    # ---------- 自启 ----------

    def _on_autostart_toggled(self, checked: bool) -> None:
        ok = set_auto_start(checked)
        actual = is_auto_start_enabled()
        if not ok or actual != checked:
            self.autostart_box.blockSignals(True)
            self.autostart_box.setChecked(actual)
            self.autostart_box.blockSignals(False)
            QMessageBox.warning(
                self,
                "开机自启",
                "写入注册表失败，开关已回滚。请检查当前用户对注册表的写权限。",
            )

    # ---------- 数据目录 ----------

    def _choose_data_root(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "选择数据目录", str(get_data_root())
        )
        if not chosen:
            return
        set_data_root(chosen)
        self.data_edit.setText(chosen)
        self.dataRootChanged.emit(chosen)
