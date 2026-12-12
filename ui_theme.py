"""Light and dark palettes plus QSS stylesheets for the PySide6 desktop UI."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from PySide6 import QtCore, QtGui, QtSvg


_ICON_PATHS = {
    "folder": "M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z",
    "browse": "M3 17V7a2 2 0 0 1 2-2h5l2 2h6a2 2 0 0 1 2 2v1M5 19h13a2 2 0 0 0 2-1.5l1.4-5A1.2 1.2 0 0 0 20.3 11H7a2 2 0 0 0-1.9 1.4L3.5 17A1.5 1.5 0 0 0 5 19Z",
    "folder-drop": (
        "M3 9V7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-3 "
        "M12 9v7m-3-3 3 3 3-3"
    ),
    "reload": "M20 4v5h-5M20 9a8 8 0 1 0 .1 6",
    "moon": "M20 15A8 8 0 0 1 9 4 8.5 8.5 0 1 0 20 15Z",
    "sun": "M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19 M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z",
    "replace": "M4 8h15m-4-4 4 4-4 4m5 4H5m4-4-4 4 4 4",
    "rename": "M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5M8 15l.7-3.4L17 3.3a1.9 1.9 0 0 1 2.7 2.7l-8.3 8.3Z",
    "preset-save": "M6 3h12a2 2 0 0 1 2 2v16l-8-5-8 5V5a2 2 0 0 1 2-2ZM12 6v6M9 9h6",
    "trash": "M3 6h18M9 6V4h6v2M5 6l1 13a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2l1-13M10 10v7m4-7v7",
    "warning": "M10.3 4.9 2.8 18a1.6 1.6 0 0 0 1.4 2.4h15.6a1.6 1.6 0 0 0 1.4-2.4L13.7 4.9a2 2 0 0 0-3.4 0ZM12 9v4m0 3.5v.2",
    "error": "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 8v5m0 3v.2",
    "prefix": "M4 12h8m-4-4v8m7-7h5m-5 6h5",
    "suffix": "M4 9h5m-5 6h5m3-3h8m-4-4v8",
    "number": "M10 4 8 20m8-16-2 16M5 9h15M4 15h15",
    "calendar": "M8 3v4m8-4v4M4 10h16M6 5h12a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Z",
    "remove": "M9 6H7l-5 6 5 6h12a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2H9Zm2 3 6 6m0-6-6 6",
    "sparkle": "M12 3l2.4 6.6L21 12l-6.6 2.4L12 21l-2.4-6.6L3 12l6.6-2.4Z",
    "up": "M12 19V5m-5 5 5-5 5 5",
    "down": "M12 5v14m-5-5 5 5 5-5",
}


@lru_cache(maxsize=64)
def themed_icon(name: str, foreground: str, disabled: str, size: int = 16) -> QtGui.QIcon:
    icon = QtGui.QIcon()
    for mode, color in ((QtGui.QIcon.Mode.Normal, foreground), (QtGui.QIcon.Mode.Disabled, disabled)):
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
            f'<path d="{_ICON_PATHS[name]}" fill="none" stroke="{color}" '
            f'stroke-width="{36 / size}" stroke-linecap="round" stroke-linejoin="round"/>'
            '</svg>'
        )
        renderer = QtSvg.QSvgRenderer(QtCore.QByteArray(svg.encode("utf-8")))
        for ratio in (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 3.0):
            pixels = round(size * ratio)
            pixmap = QtGui.QPixmap(pixels, pixels)
            pixmap.fill(QtCore.Qt.GlobalColor.transparent)
            with QtGui.QPainter(pixmap) as painter:
                painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                renderer.render(painter, QtCore.QRectF(0, 0, pixels, pixels))
            pixmap.setDevicePixelRatio(ratio)
            icon.addPixmap(pixmap, mode)
    return icon


@dataclass(frozen=True)
class ThemePalette:
    name: str
    window_bg: str
    sidebar_bg: str
    canvas_bg: str
    header_bg: str
    header_border: str
    text_primary: str
    text_secondary: str
    text_muted: str
    input_bg: str
    input_readonly_bg: str
    input_border: str
    input_hover_border: str
    input_focus_border: str
    segment_hover_bg: str
    segment_active_bg: str
    segment_active_border: str
    segment_active_text: str
    primary_bg: str
    primary_border: str
    primary_hover: str
    primary_pressed: str
    primary_text: str
    primary_disabled_bg: str
    primary_disabled_text: str
    primary_disabled_border: str
    secondary_bg: str
    secondary_hover: str
    secondary_pressed: str
    secondary_border: str
    secondary_text: str
    secondary_disabled_bg: str
    secondary_disabled_border: str
    secondary_disabled_text: str
    table_alt_bg: str
    table_grid: str
    table_header_bg: str
    table_header_text: str
    table_hover_bg: str
    table_selected_bg: str
    table_selected_text: str
    scrollbar_handle: str
    scrollbar_handle_hover: str
    drop_bg: str
    drop_border: str
    status_ready_fg: str
    status_ready_bg: str
    status_problem_fg: str
    status_problem_bg: str
    status_same_fg: str
    status_same_bg: str
    status_same_selected_bg: str
    checkbox_border: str
    checkbox_bg: str


LIGHT_THEME = ThemePalette(
    name="light",
    window_bg="#f5f5f7",
    sidebar_bg="#f3f3f5",
    canvas_bg="#ffffff",
    header_bg="#f5f5f7",
    header_border="#e1e1e3",
    text_primary="#1d1d1f",
    text_secondary="#515156",
    text_muted="#6e6e73",
    input_bg="#ffffff",
    input_readonly_bg="#f5f5f7",
    input_border="#d4d4d8",
    input_hover_border="#a4a4ab",
    input_focus_border="#007aff",
    segment_hover_bg="#e7e7ea",
    segment_active_bg="#ffffff",
    segment_active_border="#d8d8dd",
    segment_active_text="#1d1d1f",
    primary_bg="#0066d6",
    primary_border="#0066d6",
    primary_hover="#005dc4",
    primary_pressed="#0050ac",
    primary_text="#ffffff",
    primary_disabled_bg="#e8e8ec",
    primary_disabled_text="#7b7b82",
    primary_disabled_border="#e0e0e4",
    secondary_bg="#ffffff",
    secondary_hover="#f3f3f5",
    secondary_pressed="#e9e9ed",
    secondary_border="#d6d6da",
    secondary_text="#1d1d1f",
    secondary_disabled_bg="#f6f6f8",
    secondary_disabled_border="#e6e6ea",
    secondary_disabled_text="#808087",
    table_alt_bg="#f8f8fa",
    table_grid="#e8e8eb",
    table_header_bg="#f5f5f7",
    table_header_text="#515156",
    table_hover_bg="#eeeef2",
    table_selected_bg="#e2edfb",
    table_selected_text="#1d1d1f",
    scrollbar_handle="#a6a6ad",
    scrollbar_handle_hover="#77777f",
    drop_bg="#edf5ff",
    drop_border="#007aff",
    status_ready_fg="#23633e",
    status_ready_bg="#eaf4ec",
    status_problem_fg="#9d272c",
    status_problem_bg="#fbedee",
    status_same_fg="#606065",
    status_same_bg="#f1f1f3",
    status_same_selected_bg="#ffffff",
    checkbox_border="#85858d",
    checkbox_bg="#ffffff",
)


DARK_THEME = ThemePalette(
    name="dark",
    window_bg="#1c1c1e",
    sidebar_bg="#232325",
    canvas_bg="#1c1c1e",
    header_bg="#1c1c1e",
    header_border="#333335",
    text_primary="#f5f5f7",
    text_secondary="#c4c4ca",
    text_muted="#98989d",
    input_bg="#242426",
    input_readonly_bg="#28282a",
    input_border="#505054",
    input_hover_border="#74747a",
    input_focus_border="#0a84ff",
    segment_hover_bg="#353538",
    segment_active_bg="#49494c",
    segment_active_border="#656569",
    segment_active_text="#f5f5f7",
    primary_bg="#2865ba",
    primary_border="#5691df",
    primary_hover="#3273c8",
    primary_pressed="#24579f",
    primary_text="#ffffff",
    primary_disabled_bg="#363638",
    primary_disabled_text="#8a8a91",
    primary_disabled_border="#49494d",
    secondary_bg="#343436",
    secondary_hover="#3e3e42",
    secondary_pressed="#4a4a4d",
    secondary_border="#505055",
    secondary_text="#f5f5f7",
    secondary_disabled_bg="#2c2c2e",
    secondary_disabled_border="#414145",
    secondary_disabled_text="#86868c",
    table_alt_bg="#242426",
    table_grid="#414143",
    table_header_bg="#343436",
    table_header_text="#c4c4ca",
    table_hover_bg="#3a3a3d",
    table_selected_bg="#293e56",
    table_selected_text="#f5f5f7",
    scrollbar_handle="#727278",
    scrollbar_handle_hover="#a1a1a8",
    drop_bg="#263649",
    drop_border="#0a84ff",
    status_ready_fg="#a6dab4",
    status_ready_bg="#27382e",
    status_problem_fg="#ffb3b5",
    status_problem_bg="#452c2e",
    status_same_fg="#b5b5bb",
    status_same_bg="#38383a",
    status_same_selected_bg="#3a5069",
    checkbox_border="#85858c",
    checkbox_bg="#242426",
)


def get_theme(dark: bool) -> ThemePalette:
    return DARK_THEME if dark else LIGHT_THEME


def thumbnail_stylesheet(theme: ThemePalette) -> str:
    return f"""
QFrame#ThumbnailSurface {{
    background-color: {theme.canvas_bg};
    border: 1px solid {theme.input_hover_border};
    border-radius: 8px;
}}
QLabel#ThumbnailName {{
    color: {theme.text_primary};
    font-size: 10pt;
}}
QLabel#ThumbnailDetails {{
    color: {theme.text_muted};
    font-size: 9pt;
}}
"""


def build_stylesheet(theme: ThemePalette) -> str:
    return f"""
QMainWindow, QWidget#CentralRoot, QDialog#AiSettingsDialog {{
    background-color: {theme.window_bg};
    color: {theme.text_primary};
}}

QFrame[dialogSurface="true"] {{
    background-color: {theme.input_bg};
    border: 1px solid {theme.input_hover_border};
    border-radius: 12px;
}}

QLabel[dialogTitle="true"] {{
    color: {theme.text_primary};
    font-size: 14pt;
    font-weight: 600;
}}

QPlainTextEdit#DialogDetails {{
    background-color: {theme.input_readonly_bg};
    color: {theme.text_primary};
    border: 1px solid {theme.input_border};
    border-radius: 8px;
    padding: 8px;
    selection-background-color: {theme.table_selected_bg};
    selection-color: {theme.table_selected_text};
}}

QLabel#ConfirmRenameNotice {{
    color: {theme.text_secondary};
    background-color: {theme.drop_bg};
    border-radius: 6px;
    padding: 8px 12px;
    font-size: 10pt;
}}

QFrame#ConfirmRenameCard {{
    background-color: {theme.input_readonly_bg};
    border: 1px solid {theme.header_border};
    border-radius: 8px;
}}

QTableWidget#ConfirmRenamePreview {{
    background-color: transparent;
    color: {theme.text_primary};
    border: none;
    font-size: 10pt;
    outline: 0;
}}

QTableWidget#ConfirmRenamePreview::item {{
    padding: 0 4px;
}}

QFrame#HeaderBar {{
    background-color: {theme.header_bg};
    border-bottom: 1px solid {theme.header_border};
}}

QFrame#Card[workspaceRole="toolbar"] {{
    background: transparent;
    border: none;
}}

QFrame#RuleSidebar {{
    background-color: {theme.sidebar_bg};
    border-right: 1px solid {theme.header_border};
}}

QFrame#RuleDivider {{
    background-color: {theme.header_border};
    border: none;
}}

QScrollArea#RuleScroll, QWidget#RuleViewport, QFrame#Card[workspaceRole="rules"] {{
    background: transparent;
    border: none;
}}

QWidget#Canvas, QFrame#Card[workspaceRole="preview"], QFrame#PreviewFrame {{
    background-color: {theme.canvas_bg};
    border: none;
}}

QWidget#PreviewToolbar {{
    border-bottom: 1px solid {theme.header_border};
}}

QFrame#CanvasActions {{
    border-top: 1px solid {theme.header_border};
}}

QLabel#SectionTitle {{
    color: {theme.text_primary};
    font-size: 11pt;
    font-weight: 600;
    background: transparent;
}}

QLabel#FieldLabel {{
    color: {theme.text_secondary};
    background: transparent;
}}

QLabel#MutedText {{
    color: {theme.text_muted};
    font-size: 10pt;
    background: transparent;
}}

QLabel#AiSettingsFeedback {{
    color: {theme.text_secondary};
    background: transparent;
}}

QLabel#AiSettingsFeedback[error="true"] {{
    color: {theme.status_problem_fg};
}}

QScrollArea#AiErrorArea {{
    background-color: {theme.status_problem_bg};
    border: 0;
    border-radius: 6px;
}}

QLabel#AiErrorSummary {{
    background-color: {theme.status_problem_bg};
    color: {theme.status_problem_fg};
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 10pt;
}}

QLabel#SummaryBadge {{
    color: {theme.text_secondary};
    font-size: 10pt;
    background: transparent;
}}

QLabel#SummaryBadge[state="problem"] {{
    color: {theme.status_problem_fg};
}}

QLabel#SummaryBadge[state="ready"] {{
    color: {theme.status_ready_fg};
}}

QLineEdit, QPlainTextEdit#AiPrompt {{
    background-color: {theme.input_bg};
    color: {theme.text_primary};
    border: 1px solid {theme.input_border};
    border-radius: 8px;
    padding: 4px 8px;
    min-height: 22px;
    selection-background-color: {theme.table_selected_bg};
    selection-color: {theme.table_selected_text};
    placeholder-text-color: {theme.text_muted};
}}

QLineEdit[readOnly="true"] {{
    background-color: {theme.input_readonly_bg};
}}

QLineEdit:enabled:hover, QPlainTextEdit#AiPrompt:enabled:hover {{
    border-color: {theme.input_hover_border};
}}

QComboBox, QPushButton#ExtensionFilter {{
    background-color: {theme.input_bg};
    color: {theme.text_primary};
    border: 1px solid {theme.input_border};
    border-radius: 8px;
    padding: 4px 24px 4px 8px;
    min-height: 22px;
}}

QPushButton#ExtensionFilter {{
    text-align: left;
}}

QComboBox:enabled:hover, QPushButton#ExtensionFilter:enabled:hover {{
    border-color: {theme.input_hover_border};
}}

QComboBox:disabled, QPushButton#ExtensionFilter:disabled, QLineEdit:disabled, QPlainTextEdit#AiPrompt:disabled {{
    background-color: {theme.secondary_disabled_bg};
    color: {theme.secondary_disabled_text};
    border-color: {theme.secondary_disabled_border};
}}

QComboBox QLineEdit {{
    background: transparent;
    color: {theme.text_primary};
    border: none;
    padding: 0;
    min-height: 0;
}}

QComboBox QLineEdit:disabled {{
    color: {theme.secondary_disabled_text};
}}

QComboBox::drop-down {{
    subcontrol-origin: border;
    subcontrol-position: center right;
    width: 24px;
    border: none;
}}

QComboBox[previewFilter="true"] {{
    padding-right: 8px;
}}

QComboBox[previewFilter="true"]::drop-down {{
    width: 20px;
}}

QComboBox::down-arrow {{
    image: none;
    width: 0;
    height: 0;
}}

QAbstractItemView#ComboBoxOptions {{
    background: transparent;
    color: {theme.text_primary};
    border: none;
    outline: 0;
    alternate-background-color: {theme.segment_hover_bg};
    selection-background-color: {theme.table_selected_bg};
    selection-color: {theme.table_selected_text};
}}

QFrame#ExtensionFilterSurface, QFrame#ComboBoxSurface, QFrame#FolderPathCompletionSurface,
QFrame#PreviewFileMenuSurface {{
    background-color: {theme.input_bg};
    border: 1px solid {theme.input_hover_border};
    border-radius: 8px;
}}

QPushButton#PreviewFileAction {{
    background: transparent;
    border: none;
    border-radius: 6px;
    min-height: 28px;
    min-width: 144px;
    padding: 0 10px;
    text-align: left;
    color: {theme.text_primary};
}}

QPushButton#PreviewFileAction:enabled:hover, QPushButton#PreviewFileAction:focus {{
    background-color: {theme.segment_hover_bg};
}}

QPushButton#PreviewFileAction:enabled:pressed {{
    background-color: {theme.secondary_pressed};
}}

QPushButton#PreviewFileAction:disabled {{
    color: {theme.secondary_disabled_text};
}}

QScrollArea#ExtensionFilterScroll, QWidget#ExtensionFilterViewport, QWidget#ExtensionFilterOptions {{
    background: transparent;
    border: none;
}}

QFrame#StepperBox {{
    background-color: {theme.input_bg};
    border: 1px solid {theme.input_border};
    border-radius: 8px;
}}

QFrame#StepperBox:hover {{
    border-color: {theme.input_hover_border};
}}

QFrame#StepperBox[focused="true"] {{
    border-color: {theme.input_focus_border};
}}

QSpinBox#StepperSpin, QSpinBox#StepperSpin QLineEdit {{
    background-color: transparent;
    color: {theme.text_primary};
    border: none;
    padding: 0;
    min-height: 0;
    selection-background-color: {theme.table_selected_bg};
    selection-color: {theme.table_selected_text};
}}

QSpinBox#StepperSpin:disabled, QSpinBox#StepperSpin QLineEdit:disabled {{
    color: {theme.secondary_disabled_text};
}}

QToolButton#StepperButton {{
    background: transparent;
    color: {theme.text_secondary};
    border: none;
    border-radius: 6px;
    font-size: 11pt;
    font-weight: 700;
}}

QToolButton#StepperButton:enabled:hover {{
    background-color: {theme.segment_hover_bg};
    color: {theme.text_primary};
}}

QToolButton#StepperButton:pressed {{
    background-color: {theme.secondary_pressed};
}}

QToolButton#StepperButton:disabled {{
    color: {theme.secondary_disabled_text};
    background: transparent;
}}

QFrame#SegmentBar {{
    background: transparent;
    border: none;
}}

QPushButton[segment="true"] {{
    background-color: transparent;
    color: {theme.text_secondary};
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 0 8px;
    text-align: left;
}}

QPushButton[segment="true"]:enabled:hover {{
    background-color: {theme.segment_hover_bg};
    color: {theme.text_primary};
}}

QPushButton[segment="true"]:checked {{
    background-color: {theme.segment_active_bg};
    border: 1px solid {theme.segment_active_border};
    color: {theme.segment_active_text};
    font-weight: 600;
}}

QPushButton[segment="true"]:checked:enabled:hover {{
    border-color: {theme.input_hover_border};
}}

QPushButton[segment="true"]:disabled {{
    color: {theme.secondary_disabled_text};
}}

QPushButton[segment="true"][aiRule="true"]:enabled {{
    color: {theme.text_primary};
    font-weight: 600;
}}

QPushButton#SecondaryButton {{
    background-color: {theme.secondary_bg};
    color: {theme.secondary_text};
    border: 1px solid {theme.secondary_border};
    border-radius: 6px;
    padding: 4px 12px;
    min-height: 22px;
}}

QPushButton#SecondaryButton:enabled:hover {{
    background-color: {theme.secondary_hover};
    border-color: {theme.input_hover_border};
}}

QPushButton#SecondaryButton:pressed {{
    background-color: {theme.secondary_pressed};
}}

QPushButton#SecondaryButton:disabled {{
    background-color: {theme.secondary_disabled_bg};
    color: {theme.secondary_disabled_text};
    border-color: {theme.secondary_disabled_border};
}}

QPushButton#SecondaryButton[compact="true"] {{
    padding: 4px 8px;
}}

QPushButton[ghost="true"], QPushButton#SecondaryButton[ghost="true"] {{
    color: {theme.text_secondary};
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 0 8px;
    min-height: 26px;
}}

QPushButton[ghost="true"][iconOnly="true"],
QPushButton#SecondaryButton[ghost="true"][iconOnly="true"] {{
    padding: 0;
}}

QPushButton[ghost="true"]:enabled:hover,
QPushButton#SecondaryButton[ghost="true"]:enabled:hover {{
    background-color: {theme.segment_hover_bg};
    border-color: transparent;
    color: {theme.text_primary};
}}

QPushButton[ghost="true"]:enabled:pressed,
QPushButton#SecondaryButton[ghost="true"]:enabled:pressed {{
    background-color: {theme.secondary_pressed};
}}

QPushButton[ghost="true"]:disabled, QPushButton#SecondaryButton[ghost="true"]:disabled {{
    background: transparent;
    color: {theme.secondary_disabled_text};
    border-color: transparent;
}}

QFrame[pathCapsule="true"] {{
    background-color: {theme.input_readonly_bg};
    border: 1px solid {theme.input_border};
    border-radius: 8px;
}}

QFrame[pathCapsule="true"]:enabled:hover {{
    border-color: {theme.input_hover_border};
}}

QFrame[pathCapsule="true"][pathFocused="true"]:enabled {{
    background-color: {theme.input_bg};
    border-color: {theme.input_focus_border};
}}

QFrame[pathCapsule="true"][dragActive="true"]:enabled {{
    background-color: {theme.drop_bg};
    border-color: {theme.drop_border};
}}

QFrame[pathCapsule="true"]:disabled {{
    background-color: {theme.secondary_disabled_bg};
    border-color: {theme.secondary_disabled_border};
}}

QFrame[pathCapsule="true"] QLineEdit#FolderPathEdit {{
    background: transparent;
    color: {theme.text_primary};
    border: none;
    padding: 0;
    min-height: 0;
}}

QFrame[pathCapsule="true"][empty="true"] QLineEdit#FolderPathEdit {{
    placeholder-text-color: {theme.text_muted};
}}

QFrame[pathCapsule="true"] QLineEdit#FolderPathEdit:disabled {{
    color: {theme.secondary_disabled_text};
    placeholder-text-color: {theme.secondary_disabled_text};
}}

QPushButton[pathAction="true"], QComboBox[pathHistory="true"] {{
    background: transparent;
    color: {theme.text_secondary};
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 0;
    min-height: 0;
}}

QComboBox[pathHistory="true"]::drop-down {{
    subcontrol-position: center;
    width: 24px;
}}

QPushButton[pathAction="true"]:enabled:hover, QComboBox[pathHistory="true"]:enabled:hover {{
    background-color: {theme.segment_hover_bg};
    border-color: transparent;
}}

QPushButton[pathAction="true"]:enabled:pressed, QComboBox[pathHistory="true"]:enabled:on {{
    background-color: {theme.secondary_pressed};
}}

QPushButton[pathAction="true"]:enabled:focus, QComboBox[pathHistory="true"]:enabled:focus {{
    border-color: {theme.input_focus_border};
}}

QPushButton[pathAction="true"]:disabled, QComboBox[pathHistory="true"]:disabled {{
    background: transparent;
    color: {theme.secondary_disabled_text};
    border-color: transparent;
}}

QAbstractItemView#FolderPathCompletions {{
    background: transparent;
    color: {theme.text_primary};
    border: none;
    padding: 5px;
    selection-background-color: {theme.table_selected_bg};
    selection-color: {theme.table_selected_text};
    outline: 0;
}}

QAbstractItemView#FolderPathCompletions::item {{
    min-height: 24px;
    padding: 0 6px;
    border-radius: 5px;
}}

QPushButton#PrimaryButton {{
    background-color: {theme.primary_bg};
    color: {theme.primary_text};
    border: 1px solid {theme.primary_border};
    border-radius: 6px;
    padding: 4px 16px;
    min-height: 22px;
    font-weight: 600;
}}

QPushButton#PrimaryButton:enabled:hover {{
    background-color: {theme.primary_hover};
}}

QPushButton#PrimaryButton:pressed {{
    background-color: {theme.primary_pressed};
}}

QPushButton#PrimaryButton:disabled {{
    background-color: {theme.primary_disabled_bg};
    color: {theme.primary_disabled_text};
    border-color: {theme.primary_disabled_border};
}}

QLineEdit:focus, QPlainTextEdit#AiPrompt:focus,
QComboBox:focus, QComboBox:on,
QPushButton#ExtensionFilter:focus, QPushButton#ExtensionFilter:enabled:pressed,
QPushButton#ThemeToggle:focus, QPushButton#SecondaryButton:focus,
QPushButton[segment="true"]:focus, QPushButton[segment="true"]:checked:focus {{
    border-color: {theme.input_focus_border};
}}

QPushButton[ghost="true"]:enabled:focus,
QPushButton#SecondaryButton[ghost="true"]:enabled:focus {{
    border-color: {theme.input_focus_border};
}}

QPushButton#PrimaryButton:focus {{
    border-color: {theme.text_primary};
}}

QTableWidget#PreviewTable {{
    background-color: {theme.canvas_bg};
    alternate-background-color: {theme.table_alt_bg};
    color: {theme.text_primary};
    border: none;
    outline: 0;
    selection-background-color: {theme.table_selected_bg};
    selection-color: {theme.table_selected_text};
}}

QTableWidget#PreviewTable::item {{
    padding: 4px 8px;
}}

QTableWidget#PreviewTable::item:hover:!selected {{
    background-color: {theme.table_hover_bg};
}}

QTableWidget#PreviewTable QHeaderView::section {{
    background-color: {theme.table_header_bg};
    color: {theme.table_header_text};
    border: none;
    border-bottom: 1px solid {theme.table_grid};
    padding: 4px 8px;
    min-height: 23px;
    font-size: 10pt;
    font-weight: 600;
}}

QLabel#EmptyStateTitle {{
    color: {theme.text_primary};
    font-size: 11pt;
    font-weight: 600;
    background: transparent;
}}

QLabel#EmptyStateHint {{
    color: {theme.text_muted};
    font-size: 10pt;
    background: transparent;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px 0;
}}

QScrollBar::handle:vertical {{
    background: {theme.scrollbar_handle};
    min-height: 28px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical:hover {{
    background: {theme.scrollbar_handle_hover};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    height: 0px;
    background: transparent;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 0 4px;
}}

QScrollBar::handle:horizontal {{
    background: {theme.scrollbar_handle};
    min-width: 28px;
    border-radius: 4px;
}}

QScrollBar::handle:horizontal:hover {{
    background: {theme.scrollbar_handle_hover};
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    width: 0px;
    background: transparent;
}}
"""
