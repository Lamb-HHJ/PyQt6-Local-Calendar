"""界面主题：多套配色，供设置页切换。"""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_THEME = "ocean"


@dataclass(frozen=True)
class Theme:
    key: str
    name: str
    bg: str
    surface: str
    surface_alt: str
    text: str
    subtext: str
    border: str
    accent: str
    accent_text: str
    accent_soft: str
    today_ring: str
    weekend: str
    header: str
    header_text: str
    card_colors: tuple[str, ...]


THEMES: dict[str, Theme] = {
    "ocean": Theme(
        key="ocean",
        name="远海蓝",
        bg="#f4f7fb",
        surface="#ffffff",
        surface_alt="#eef3f9",
        text="#22303c",
        subtext="#7b8794",
        border="#d5dde6",
        accent="#1976d2",
        accent_text="#ffffff",
        accent_soft="#e3f0fb",
        today_ring="#1976d2",
        weekend="#c62828",
        header="#1976d2",
        header_text="#ffffff",
        card_colors=("#ffd54f", "#81c784", "#64b5f6", "#f06292", "#ba68c8", "#4dd0e1"),
    ),
    "forest": Theme(
        key="forest",
        name="松林绿",
        bg="#f3f8f3",
        surface="#ffffff",
        surface_alt="#e9f2e9",
        text="#223026",
        subtext="#6f7f72",
        border="#cfddd0",
        accent="#2e7d32",
        accent_text="#ffffff",
        accent_soft="#e2f1e3",
        today_ring="#2e7d32",
        weekend="#b3541e",
        header="#2e7d32",
        header_text="#ffffff",
        card_colors=("#aed581", "#81c784", "#d4e157", "#4db6ac", "#ffb74d", "#ce93d8"),
    ),
    "sand": Theme(
        key="sand",
        name="暖砂棕",
        bg="#fbf6ee",
        surface="#fffdf8",
        surface_alt="#f4ebdd",
        text="#3d332a",
        subtext="#8a7a68",
        border="#e2d5c1",
        accent="#b26a00",
        accent_text="#ffffff",
        accent_soft="#f8e9d2",
        today_ring="#b26a00",
        weekend="#b23a48",
        header="#8d5524",
        header_text="#ffffff",
        card_colors=("#ffb74d", "#ff8a65", "#aed581", "#7986cb", "#f06292", "#4db6ac"),
    ),
    "sakura": Theme(
        key="sakura",
        name="樱粉",
        bg="#fdf5f8",
        surface="#ffffff",
        surface_alt="#fbeaf1",
        text="#3b2b31",
        subtext="#8d7480",
        border="#ecd3de",
        accent="#d81b60",
        accent_text="#ffffff",
        accent_soft="#fde3ee",
        today_ring="#d81b60",
        weekend="#9c27b0",
        header="#c2185b",
        header_text="#ffffff",
        card_colors=("#f06292", "#f48fb1", "#ba68c8", "#9575cd", "#ff8a65", "#4dd0e1"),
    ),
    "ink": Theme(
        key="ink",
        name="夜墨",
        bg="#15171c",
        surface="#1e2128",
        surface_alt="#262a33",
        text="#e7eaf0",
        subtext="#98a0ad",
        border="#363b46",
        accent="#64b5f6",
        accent_text="#0d1117",
        accent_soft="#23384f",
        today_ring="#64b5f6",
        weekend="#ef9a9a",
        header="#0f1216",
        header_text="#e7eaf0",
        card_colors=("#2f5d8a", "#2f7a5f", "#6b4f8a", "#8a5f2f", "#2f7a7a", "#7a3f5a"),
    ),
    "midnight": Theme(
        key="midnight",
        name="午夜蓝墨",
        bg="#0d1117",
        surface="#161b22",
        surface_alt="#1c2430",
        text="#d6e2f0",
        subtext="#8b98a8",
        border="#2a3442",
        accent="#4dd0e1",
        accent_text="#061014",
        accent_soft="#123038",
        today_ring="#4dd0e1",
        weekend="#ff8a80",
        header="#0a0f16",
        header_text="#d6e2f0",
        card_colors=("#2b6cb0", "#2f855a", "#6b46c1", "#9b2c6b", "#975a16", "#2c7a7b"),
    ),
    "graphite": Theme(
        key="graphite",
        name="石墨夜墨",
        bg="#171717",
        surface="#202020",
        surface_alt="#2a2a2a",
        text="#e0e0e0",
        subtext="#9a9a9a",
        border="#383838",
        accent="#ffb74d",
        accent_text="#1a1205",
        accent_soft="#3a2e1c",
        today_ring="#ffb74d",
        weekend="#ef9a9a",
        header="#101010",
        header_text="#e0e0e0",
        card_colors=("#4a5568", "#2f6b4f", "#5a4a6b", "#6b4a4a", "#4a5a3a", "#3a5a6b"),
    ),
    "terracotta": Theme(
        key="terracotta",
        name="赤陶砂",
        bg="#faf1ec",
        surface="#fffaf6",
        surface_alt="#f4e3d7",
        text="#3e2b24",
        subtext="#8c6f60",
        border="#e6cdbd",
        accent="#c05621",
        accent_text="#ffffff",
        accent_soft="#f9dcc9",
        today_ring="#c05621",
        weekend="#a33a3a",
        header="#8a3f1d",
        header_text="#ffffff",
        card_colors=("#ff8a65", "#ffb74d", "#ffd54f", "#9575cd", "#f06292", "#4db6ac"),
    ),
    "olive": Theme(
        key="olive",
        name="橄榄砂",
        bg="#f6f5ec",
        surface="#fffef7",
        surface_alt="#ecead8",
        text="#33351f",
        subtext="#777a5c",
        border="#d9d7bd",
        accent="#6b7d2a",
        accent_text="#ffffff",
        accent_soft="#e8ecc9",
        today_ring="#6b7d2a",
        weekend="#9c6b1e",
        header="#55621f",
        header_text="#ffffff",
        card_colors=("#d4e157", "#aed581", "#ffb74d", "#4db6ac", "#f06292", "#b39ddb"),
    ),
}


def get_theme(key: str | None) -> Theme:
    return THEMES.get(key or "", THEMES[DEFAULT_THEME])


def main_qss(theme: Theme) -> str:
    t = theme
    return f"""
QMainWindow, QDialog {{ background: {t.bg}; color: {t.text}; }}
QWidget {{ color: {t.text}; }}
QLabel {{ color: {t.text}; }}
QLabel#monthTitle {{ font-size: 20px; font-weight: bold; }}
QLabel#panelTitle {{ font-size: 15px; font-weight: bold; }}
QLabel#hint {{ color: {t.subtext}; font-size: 12px; }}
QLabel#weekdayLabel {{ color: {t.subtext}; font-weight: bold; }}
QTabWidget::pane {{ border: 1px solid {t.border}; background: {t.surface}; border-radius: 8px; }}
QTabBar::tab {{ background: {t.surface_alt}; color: {t.text}; padding: 6px 16px; border: 1px solid {t.border}; border-bottom: none; border-top-left-radius: 6px; border-top-right-radius: 6px; }}
QTabBar::tab:selected {{ background: {t.surface}; color: {t.accent}; font-weight: bold; }}
QTabBar::tab:hover {{ background: {t.accent_soft}; color: {t.text}; }}
QPushButton {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border}; border-radius: 6px; padding: 4px 10px; }}
QPushButton:hover {{ border-color: {t.accent}; }}
QPushButton:pressed {{ background: {t.accent_soft}; }}
QPushButton:disabled {{ color: {t.subtext}; }}
QPushButton#newIdeaBtn {{ background: {t.accent}; color: {t.accent_text}; border: none; border-radius: 6px; padding: 3px 12px; font-size: 12px; }}
QPushButton#newIdeaBtn:hover {{ background: {t.accent_soft}; color: {t.text}; border: 1px solid {t.accent}; }}
QPushButton#dayCell {{ text-align: left; padding: 4px 6px; border: 1px solid {t.border}; border-radius: 6px; background: {t.surface}; color: {t.text}; font-size: 12px; }}
QPushButton#dayCell:hover {{ background: {t.accent_soft}; border-color: {t.accent}; }}
QPushButton#dayCell[weekend="true"] {{ color: {t.weekend}; }}
QPushButton#dayCell[today="true"] {{ border: 2px solid {t.today_ring}; font-weight: bold; }}
QPushButton#dayCell[selected="true"] {{ background: {t.accent_soft}; }}
QLineEdit, QComboBox, QDateEdit, QTextEdit, QListWidget {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border}; border-radius: 6px; padding: 4px; selection-background-color: {t.accent}; selection-color: {t.accent_text}; }}
QListWidget {{ alternate-background-color: {t.surface_alt}; }}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QTextEdit:focus, QListWidget:focus {{ border-color: {t.accent}; }}
QListWidget::item:selected {{ background: {t.accent_soft}; color: {t.text}; }}
QListWidget::item:hover {{ background: {t.surface_alt}; }}
QComboBox QAbstractItemView {{ background: {t.surface}; color: {t.text}; selection-background-color: {t.accent_soft}; selection-color: {t.text}; }}
QMenuBar {{ background: {t.surface}; color: {t.text}; }}
QMenuBar::item:selected {{ background: {t.accent_soft}; }}
QMenu {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border}; }}
QMenu::item:selected {{ background: {t.accent_soft}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {t.border}; border-radius: 5px; min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: {t.subtext}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QGroupBox {{ border: 1px solid {t.border}; border-radius: 8px; margin-top: 10px; padding: 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {t.accent}; }}
QCheckBox {{ color: {t.text}; }}
QWidget#wallCanvas {{ background: transparent; }}
QFrame#editorPanel {{ background: {t.surface}; border: 2px solid {t.accent}; border-radius: 10px; }}
QLabel#editorTitle {{ font-size: 15px; font-weight: bold; color: {t.accent}; }}
QLabel#editorImage {{ background: {t.surface_alt}; border: 1px dashed {t.border}; border-radius: 6px; color: {t.subtext}; }}
"""


def calendar_qss(theme: Theme) -> str:
    """日期选择弹窗（QCalendarWidget）跟随当前主题。"""
    t = theme
    return f"""
QCalendarWidget QWidget {{ background: {t.surface}; color: {t.text}; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {t.header}; }}
QCalendarWidget QToolButton {{ color: {t.header_text}; background: transparent; border: none; padding: 4px 8px; font-size: 13px; }}
QCalendarWidget QToolButton:hover {{ background: {t.accent_soft}; color: {t.text}; border-radius: 4px; }}
QCalendarWidget QSpinBox {{ background: {t.surface}; color: {t.text}; selection-background-color: {t.accent}; selection-color: {t.accent_text}; }}
QCalendarWidget QMenu {{ background: {t.surface}; color: {t.text}; }}
QCalendarWidget QAbstractItemView:enabled {{ background: {t.surface}; color: {t.text}; selection-background-color: {t.accent}; selection-color: {t.accent_text}; outline: 0; }}
QCalendarWidget QAbstractItemView:disabled {{ color: {t.subtext}; }}
QCalendarWidget QTableView {{ gridline-color: {t.border}; }}
"""


def float_qss(theme: Theme) -> str:
    t = theme
    return f"""
QWidget#floatRoot {{ background: transparent; }}
QFrame#floatSurface {{ background: {t.surface}; border: 1px solid {t.border}; border-radius: 8px; }}
QFrame#floatHeader {{ background: {t.header}; border-top-left-radius: 8px; border-top-right-radius: 8px; }}
QLabel#floatTitle {{ color: {t.header_text}; font-size: 14px; font-weight: bold; }}
QLabel#floatDate {{ color: {t.header_text}; font-size: 11px; }}
QPushButton#floatHeaderBtn {{ color: {t.header_text}; background: transparent; border: none; padding: 2px 7px; border-radius: 5px; font-size: 12px; }}
QPushButton#floatHeaderBtn:hover {{ background: rgba(255,255,255,0.18); }}
QPushButton#kindBtn {{ background: {t.surface_alt}; color: {t.text}; border: 1px solid {t.border}; border-radius: 5px; padding: 2px 10px; font-size: 12px; }}
QPushButton#kindBtn:checked {{ background: {t.accent}; color: {t.accent_text}; border-color: {t.accent}; }}
QLabel#sectionLabel {{ color: {t.subtext}; font-size: 11px; font-weight: bold; padding: 2px 4px; border-radius: 4px; }}
QLabel#sectionLabel:hover {{ background: {t.accent_soft}; color: {t.accent}; }}
QLabel#popupTitle {{ color: {t.text}; font-size: 14px; font-weight: bold; }}
QLabel#popupHint {{ color: {t.subtext}; font-size: 11px; }}
QTextEdit#floatText {{ background: {t.surface_alt}; color: {t.text}; border: 1px solid {t.border}; border-radius: 6px; padding: 4px; font-size: 12px; }}
QTextEdit#floatText:focus {{ border-color: {t.accent}; background: {t.surface}; }}
QFrame#latestCard {{ background: {t.surface_alt}; border: 1px solid {t.border}; border-radius: 6px; }}
QLabel#latestMeta {{ color: {t.subtext}; font-size: 10px; }}
QLabel#latestTitle {{ color: {t.text}; font-size: 12px; font-weight: bold; }}
QLabel#latestText {{ color: {t.text}; font-size: 12px; }}
QListWidget#floatList {{ background: {t.surface}; alternate-background-color: {t.surface_alt}; color: {t.text}; border: 1px solid {t.border}; border-radius: 6px; font-size: 12px; }}
QListWidget#floatList::item {{ padding: 3px 4px; }}
QListWidget#floatList::item:selected {{ background: {t.accent_soft}; color: {t.text}; }}
QLineEdit#floatInput {{ background: {t.surface_alt}; color: {t.text}; border: 1px solid {t.border}; border-radius: 6px; padding: 4px; font-size: 12px; }}
QLineEdit#floatInput:focus {{ border-color: {t.accent}; background: {t.surface}; }}
QPushButton#floatAdd {{ background: {t.accent}; color: {t.accent_text}; border: none; border-radius: 6px; padding: 4px 10px; font-size: 12px; }}
QPushButton#floatAdd:hover {{ background: {t.accent_soft}; color: {t.text}; }}
QLabel#floatHint {{ color: {t.subtext}; font-size: 11px; }}
"""
