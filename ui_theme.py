"""Light and dark palettes plus QSS stylesheets for the PySide6 desktop UI."""

from __future__ import annotations

from dataclasses import dataclass


APP_VERSION = "v2.0"


@dataclass(frozen=True)
class ThemePalette:
    name: str
    window_bg: str
    card_bg: str
    card_border: str
    header_bg: str
    header_border: str
    header_text: str
    header_badge_bg: str
    header_badge_border: str
    header_badge_text: str
    text_primary: str
    text_secondary: str
    text_muted: str
    input_bg: str
    input_readonly_bg: str
    input_border: str
    input_hover_border: str
    input_focus_border: str
    segment_track_bg: str
    segment_track_border: str
    segment_hover_bg: str
    segment_active_bg: str
    segment_active_border: str
    segment_active_text: str
    primary_bg: str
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
    table_bg: str
    table_alt_bg: str
    table_border: str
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
    checkbox_border: str
    checkbox_bg: str


LIGHT_THEME = ThemePalette(
    name="light",
    window_bg="#f2f5fa",
    card_bg="#ffffff",
    card_border="#dce4f0",
    header_bg="#142d4c",
    header_border="#0f233c",
    header_text="#ffffff",
    header_badge_bg="#21446e",
    header_badge_border="#345c8d",
    header_badge_text="#dbeafe",
    text_primary="#16263b",
    text_secondary="#33465e",
    text_muted="#64748b",
    input_bg="#ffffff",
    input_readonly_bg="#f8fafd",
    input_border="#cbd5e1",
    input_hover_border="#94a3b8",
    input_focus_border="#2563eb",
    segment_track_bg="#eef2f8",
    segment_track_border="#dbe3ef",
    segment_hover_bg="#e2e9f4",
    segment_active_bg="#ffffff",
    segment_active_border="#c7d6ee",
    segment_active_text="#1d4ed8",
    primary_bg="#2563eb",
    primary_hover="#1d4ed8",
    primary_pressed="#1e40af",
    primary_text="#ffffff",
    primary_disabled_bg="#cbd5e1",
    primary_disabled_text="#64748b",
    primary_disabled_border="#cbd5e1",
    secondary_bg="#ffffff",
    secondary_hover="#f1f5f9",
    secondary_pressed="#e2e8f0",
    secondary_border="#cbd5e1",
    secondary_text="#1e293b",
    secondary_disabled_bg="#f1f5f9",
    secondary_disabled_border="#e2e8f0",
    secondary_disabled_text="#94a3b8",
    table_bg="#ffffff",
    table_alt_bg="#f4f7fb",
    table_border="#d8e1ee",
    table_grid="#e9eef6",
    table_header_bg="#ecf1f8",
    table_header_text="#233752",
    table_hover_bg="#eff6ff",
    table_selected_bg="#dbeafe",
    table_selected_text="#16263b",
    scrollbar_handle="#c3cfdf",
    scrollbar_handle_hover="#94a3b8",
    drop_bg="#eff6ff",
    drop_border="#2563eb",
    status_ready_fg="#1d4ed8",
    status_ready_bg="#e6f0ff",
    status_problem_fg="#dc2626",
    status_problem_bg="#fee8e8",
    status_same_fg="#64748b",
    status_same_bg="#f1f5f9",
    checkbox_border="#94a3b8",
    checkbox_bg="#ffffff",
)


DARK_THEME = ThemePalette(
    name="dark",
    window_bg="#0f172a",
    card_bg="#162033",
    card_border="#25344d",
    header_bg="#0b1526",
    header_border="#1d2d44",
    header_text="#f8fafc",
    header_badge_bg="#1b2d49",
    header_badge_border="#2f496f",
    header_badge_text="#bfdbfe",
    text_primary="#f1f5f9",
    text_secondary="#cbd5e1",
    text_muted="#94a3b8",
    input_bg="#0f192b",
    input_readonly_bg="#121e33",
    input_border="#314461",
    input_hover_border="#4b648a",
    input_focus_border="#3b82f6",
    segment_track_bg="#0e1728",
    segment_track_border="#24344d",
    segment_hover_bg="#1b2a42",
    segment_active_bg="#2563eb",
    segment_active_border="#3b82f6",
    segment_active_text="#ffffff",
    primary_bg="#3b82f6",
    primary_hover="#2563eb",
    primary_pressed="#1d4ed8",
    primary_text="#ffffff",
    primary_disabled_bg="#243247",
    primary_disabled_text="#64748b",
    primary_disabled_border="#2e3f59",
    secondary_bg="#1e2b42",
    secondary_hover="#283854",
    secondary_pressed="#324566",
    secondary_border="#364a69",
    secondary_text="#e2e8f0",
    secondary_disabled_bg="#151f31",
    secondary_disabled_border="#233148",
    secondary_disabled_text="#5b6e87",
    table_bg="#131d2e",
    table_alt_bg="#19263c",
    table_border="#283852",
    table_grid="#202f47",
    table_header_bg="#1c2a40",
    table_header_text="#dbe5f3",
    table_hover_bg="#1e3150",
    table_selected_bg="#1e3a66",
    table_selected_text="#f8fafc",
    scrollbar_handle="#3b4f6e",
    scrollbar_handle_hover="#566f94",
    drop_bg="#152a48",
    drop_border="#60a5fa",
    status_ready_fg="#60a5fa",
    status_ready_bg="#162c4a",
    status_problem_fg="#f87171",
    status_problem_bg="#3a1c24",
    status_same_fg="#94a3b8",
    status_same_bg="#1c293d",
    checkbox_border="#546b8c",
    checkbox_bg="#0f192b",
)


def get_theme(dark: bool) -> ThemePalette:
    return DARK_THEME if dark else LIGHT_THEME


def build_stylesheet(theme: ThemePalette) -> str:
    return f"""
QMainWindow, QWidget#CentralRoot, QDialog#AiSettingsDialog {{
    background-color: {theme.window_bg};
    color: {theme.text_primary};
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 10pt;
}}

QFrame#HeaderBar {{
    background-color: {theme.header_bg};
    border-bottom: 1px solid {theme.header_border};
}}

QLabel#AppTitle {{
    color: {theme.header_text};
    font-size: 17pt;
    font-weight: 700;
    background: transparent;
}}

QLabel#VersionBadge {{
    color: {theme.header_badge_text};
    background-color: {theme.header_badge_bg};
    border: 1px solid {theme.header_badge_border};
    border-radius: 12px;
    padding: 3px 10px;
    font-size: 9pt;
    font-weight: 600;
}}

QPushButton#ThemeToggle {{
    color: {theme.header_text};
    background-color: {theme.header_badge_bg};
    border: 1px solid {theme.header_badge_border};
    border-radius: 8px;
    padding: 5px 12px;
    font-size: 9pt;
    font-weight: 600;
}}

QPushButton#ThemeToggle:hover {{
    background-color: {theme.header_badge_border};
}}

QPushButton#ThemeToggle:pressed {{
    background-color: {theme.header_bg};
}}

QFrame#Card {{
    background-color: {theme.card_bg};
    border: 1px solid {theme.card_border};
    border-radius: 12px;
}}

QFrame#Card[dragActive="true"] {{
    background-color: {theme.drop_bg};
    border: 2px dashed {theme.drop_border};
}}

QLabel#SectionTitle {{
    color: {theme.text_primary};
    font-size: 10.5pt;
    font-weight: 700;
    background: transparent;
}}

QLabel#FieldLabel {{
    color: {theme.text_secondary};
    font-size: 9.5pt;
    background: transparent;
}}

QLabel#MutedText {{
    color: {theme.text_muted};
    font-size: 9pt;
    background: transparent;
}}

QLabel#AiSettingsFeedback {{
    color: {theme.text_secondary};
    background: transparent;
}}

QLabel#AiSettingsFeedback[error="true"] {{
    color: {theme.status_problem_fg};
}}

QLabel#AiErrorSummary {{
    background-color: {theme.status_problem_bg};
    color: {theme.status_problem_fg};
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 9pt;
}}

QLabel#SummaryBadge {{
    color: {theme.text_secondary};
    font-size: 9pt;
    font-weight: 600;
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
    padding: 6px 10px;
    min-height: 20px;
    selection-background-color: {theme.primary_bg};
    selection-color: #ffffff;
}}

QLineEdit[readOnly="true"] {{
    background-color: {theme.input_readonly_bg};
}}

QLineEdit:hover, QPlainTextEdit#AiPrompt:hover {{
    border-color: {theme.input_hover_border};
}}

QLineEdit:focus, QPlainTextEdit#AiPrompt:focus {{
    border: 1.5px solid {theme.input_focus_border};
    padding: 5.5px 9.5px;
}}

QComboBox {{
    background-color: {theme.input_bg};
    color: {theme.text_primary};
    border: 1px solid {theme.input_border};
    border-radius: 8px;
    padding: 5px 25px 5px 9px;
    min-height: 20px;
    font-size: 9.5pt;
}}

QComboBox:hover {{
    border-color: {theme.input_hover_border};
}}

QComboBox:focus {{
    border-color: {theme.input_focus_border};
}}

QComboBox:disabled {{
    background-color: {theme.secondary_disabled_bg};
    color: {theme.secondary_disabled_text};
    border-color: {theme.secondary_disabled_border};
}}

QComboBox#AiModelCombo QLineEdit {{
    background: transparent;
    color: {theme.text_primary};
    border: none;
    padding: 0;
    min-height: 0;
}}

QComboBox#AiModelCombo QLineEdit:disabled {{
    color: {theme.secondary_disabled_text};
}}

QComboBox::drop-down {{
    subcontrol-origin: border;
    subcontrol-position: center right;
    width: 23px;
    border: none;
}}

QComboBox::down-arrow {{
    image: none;
    width: 0;
    height: 0;
}}

QComboBox QAbstractItemView {{
    background-color: {theme.input_bg};
    color: {theme.text_primary};
    border: 1px solid {theme.input_border};
    selection-background-color: {theme.table_selected_bg};
    selection-color: {theme.table_selected_text};
    outline: none;
    padding: 2px;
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
    border: 1.5px solid {theme.input_focus_border};
}}

QSpinBox#StepperSpin {{
    background: transparent;
    color: {theme.text_primary};
    border: none;
    padding: 4px 6px;
    selection-background-color: {theme.primary_bg};
    selection-color: #ffffff;
}}

QToolButton#StepperButton {{
    background: transparent;
    color: {theme.text_secondary};
    border: none;
    border-radius: 5px;
    font-size: 11pt;
    font-weight: 700;
}}

QToolButton#StepperButton:hover {{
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
    background-color: {theme.segment_track_bg};
    border: 1px solid {theme.segment_track_border};
    border-radius: 9px;
    padding: 3px;
}}

QPushButton[segment="true"] {{
    background-color: transparent;
    color: {theme.text_secondary};
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 6px 10px;
    min-height: 16px;
    font-size: 9.5pt;
    font-weight: 600;
}}

QPushButton[segment="true"]:hover {{
    background-color: {theme.segment_hover_bg};
    color: {theme.text_primary};
}}

QPushButton[segment="true"]:checked {{
    background-color: {theme.segment_active_bg};
    border: 1px solid {theme.segment_active_border};
    color: {theme.segment_active_text};
}}

QPushButton#SecondaryButton {{
    background-color: {theme.secondary_bg};
    color: {theme.secondary_text};
    border: 1px solid {theme.secondary_border};
    border-radius: 8px;
    padding: 7px 15px;
    font-size: 9.5pt;
    font-weight: 600;
}}

QPushButton#SecondaryButton:hover {{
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
    padding: 6px 10px;
}}

QPushButton#PrimaryButton {{
    background-color: {theme.primary_bg};
    color: {theme.primary_text};
    border: 1px solid {theme.primary_bg};
    border-radius: 8px;
    padding: 8px 22px;
    font-size: 10pt;
    font-weight: 700;
}}

QPushButton#PrimaryButton:hover {{
    background-color: {theme.primary_hover};
    border-color: {theme.primary_hover};
}}

QPushButton#PrimaryButton:pressed {{
    background-color: {theme.primary_pressed};
    border-color: {theme.primary_pressed};
}}

QPushButton#PrimaryButton:disabled {{
    background-color: {theme.primary_disabled_bg};
    color: {theme.primary_disabled_text};
    border-color: {theme.primary_disabled_border};
}}

QFrame#PreviewFrame {{
    background-color: {theme.table_bg};
    border: 1px solid {theme.table_border};
    border-radius: 10px;
}}

QFrame#PreviewFrame[dragActive="true"] {{
    background-color: {theme.drop_bg};
    border: 2px dashed {theme.drop_border};
}}

QTableWidget#PreviewTable {{
    background-color: {theme.table_bg};
    alternate-background-color: {theme.table_alt_bg};
    color: {theme.text_primary};
    border: none;
    gridline-color: {theme.table_grid};
    selection-background-color: {theme.table_selected_bg};
    selection-color: {theme.table_selected_text};
    outline: none;
    font-size: 9.5pt;
}}

QTableWidget#PreviewTable::item {{
    padding: 6px 10px;
    border-bottom: 1px solid {theme.table_grid};
}}

QTableWidget#PreviewTable::item:hover {{
    background-color: {theme.table_hover_bg};
}}

QHeaderView::section {{
    background-color: {theme.table_header_bg};
    color: {theme.table_header_text};
    border: none;
    border-bottom: 1px solid {theme.table_border};
    border-right: 1px solid {theme.table_grid};
    padding: 8px 10px;
    font-size: 9.5pt;
    font-weight: 700;
}}

QHeaderView::section:last {{
    border-right: none;
}}

QLabel#EmptyStateTitle {{
    color: {theme.text_primary};
    font-size: 11pt;
    font-weight: 600;
    background: transparent;
}}

QLabel#EmptyStateHint {{
    color: {theme.text_muted};
    font-size: 9.5pt;
    background: transparent;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 4px 2px 4px 2px;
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
    height: 10px;
    margin: 2px 4px 2px 4px;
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
