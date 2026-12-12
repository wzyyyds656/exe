"""Windows desktop interface for safe batch file renaming (PySide6)."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from dataclasses import replace
from html import escape
from pathlib import Path
from stat import S_ISDIR, S_ISREG

from PySide6 import QtCore, QtGui, QtWidgets

from ai_config import STYLE_CUSTOM, AiConfigStore, AiSettings
from ai_session import AiSession
from app_config import AppStateStore, WindowState, valid_recent_folders
from presets import PresetStore
from rename_history import RenameHistory, RenameHistoryStore
from renamer import (
    AI_NAME,
    EXTENSION_KEEP,
    READY,
    UNCHANGED,
    FolderContents,
    InvalidExtensionError,
    PreviewEntry,
    RenameOptions,
    RenamePair,
    RenameTransactionError,
    SourceFile,
    build_preview,
    is_ai_supported,
    read_folder,
    sort_files,
    validate_options,
)
from ui_ai import AiSettingsDialog
from ui_confirm import ConfirmRenameDialog
from ui_controls import ElidingLabel, FolderPathButton, ModernCheckBox
from ui_dialogs import show_message
from ui_preview import PreviewPanel
from ui_theme import build_stylesheet, get_theme, themed_icon
from ui_widgets import RulePanel


def _app_icon() -> QtGui.QIcon:
    resource_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return QtGui.QIcon(str(resource_dir / "app.ico"))


def _enable_windows_high_dpi() -> None:
    if os.name != "nt":
        return
    try:
        # Per-Monitor DPI Aware v2 (-4) for sharp text on Windows 10/11 displays.
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass


def _dropped_input(mime_data: QtCore.QMimeData) -> tuple[Path, set[Path] | None] | None:
    folder = None
    files = set()
    for url in mime_data.urls():
        if not url.isLocalFile():
            return None
        path = Path(os.path.abspath(url.toLocalFile()))
        try:
            mode = path.lstat().st_mode
            if S_ISDIR(mode) or (path.is_symlink() and path.is_dir()):
                if folder is not None and folder != path:
                    return None
                folder = path
            elif S_ISREG(mode):
                files.add(path)
            else:
                return None
        except (OSError, ValueError):
            return None
    if files:
        parent = next(iter(files)).parent
        if folder is None and all(path.parent == parent for path in files):
            return parent, files
        return None
    return (folder, None) if folder is not None else None


class FileRenamerWindow(QtWidgets.QMainWindow):
    def __init__(
        self,
        *,
        preset_store: PresetStore | None = None,
        ai_config_store: AiConfigStore | None = None,
        state_store: AppStateStore | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("文件批量重命名")
        self.setWindowIcon(_app_icon())
        self.setMinimumSize(820, 660)
        self.setAcceptDrops(True)

        self._state_store = state_store if state_store is not None else AppStateStore()
        window_state = self._state_store.load_window_state()
        self._dark_mode = window_state.dark_mode
        self._theme = get_theme(self._dark_mode)
        self.contents: FolderContents | None = None
        self._folder_path: Path | None = None
        self._dropped_files: set[Path] | None = None
        self._loaded_file_scope: set[Path] | None = None
        self._excluded_paths: set[Path] = set()
        self._manual_order: list[Path] = []
        self._manual_names: dict[SourceFile, str] = {}
        self.entries: list[PreviewEntry] = []
        self.undo_history = RenameHistory()
        self._unwritten_history: dict[Path, tuple[RenameHistory, RenameHistory]] = {}
        self.busy = False
        self.ai_session = AiSession(self)
        self._ai_result_naming: tuple[str, str] | None = None
        self.ai_session.progress.connect(self._ai_progress)
        self.ai_session.updated.connect(self._refresh_preview)
        self.ai_session.finished.connect(self._ai_finished)
        self._ai_config_store = ai_config_store if ai_config_store is not None else AiConfigStore()
        self._last_folder = self._state_store.load_last_folder()
        self._recent_folders = self._state_store.load_recent_folders()
        self._ai_load_error = ""
        self._close_after_ai = False
        try:
            self._ai_settings = self._ai_config_store.load()
        except (OSError, ValueError) as error:
            self._ai_settings = AiSettings()
            self._ai_load_error = str(error)

        self._preview_timer = QtCore.QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(120)
        self._preview_timer.timeout.connect(self._refresh_preview)

        self._build_ui(preset_store)
        self._build_shortcuts()
        self._apply_theme()
        self._refresh_preview()
        self._restore_window_state(window_state)
        self.centralWidget().setFocus(QtCore.Qt.FocusReason.OtherFocusReason)

    def _build_ui(self, preset_store: PresetStore | None) -> None:
        central = QtWidgets.QWidget()
        central.setObjectName("CentralRoot")
        central.setFocusPolicy(QtCore.Qt.FocusPolicy.ClickFocus)
        self.setCentralWidget(central)

        root_layout = QtWidgets.QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addWidget(self._build_header())
        QtWidgets.QWidget.setTabOrder(central, self.folder_input.line_edit)

        body = QtWidgets.QWidget()
        body_layout = QtWidgets.QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        self.rule_panel = RulePanel(self._theme, preset_store=preset_store)
        self.rule_panel.set_ai_naming(self._ai_settings.style, self._ai_settings.custom_prompt)
        self.rule_panel.changed.connect(self._schedule_preview)
        self.rule_panel.ai_settings_button.clicked.connect(self._edit_ai_settings)
        self.rule_panel.ai_generate_button.clicked.connect(self._start_ai)
        self.rule_panel.ai_retry_button.clicked.connect(lambda: self._start_ai(retry_failed=True))
        self.rule_panel.ai_stop_button.clicked.connect(self._stop_ai)
        body_layout.addWidget(self._build_sidebar())

        canvas = QtWidgets.QWidget()
        canvas.setObjectName("Canvas")
        canvas.setAttribute(QtCore.Qt.WidgetAttribute.WA_StyledBackground)
        canvas_layout = QtWidgets.QVBoxLayout(canvas)
        canvas_layout.setContentsMargins(0, 0, 0, 0)
        canvas_layout.setSpacing(0)

        self.preview_panel = PreviewPanel(self._theme)
        self.preview_panel.thumbnail_hover.watch_window(self)
        self.preview_panel.sort_changed.connect(self._refresh_preview)
        self.preview_panel.filter_changed.connect(self._refresh_preview)
        self.preview_panel.check_changed.connect(self._check_file)
        self.preview_panel.check_all.connect(self._check_visible_files)
        self.preview_panel.move_requested.connect(self._move_selected_file)
        self.preview_panel.name_edited.connect(self._edit_name)
        self.preview_panel.folder_requested.connect(self._choose_folder)
        self.preview_panel.context_requested.connect(self._show_file_menu)
        self.preview_panel.open_requested.connect(self._open_file)
        self.preview_panel.locate_requested.connect(self._locate_file)
        self.preview_panel.restore_name_requested.connect(self._restore_manual_name)
        self.preview_panel.table.itemSelectionChanged.connect(self._update_ai_error)
        canvas_layout.addWidget(self.preview_panel, 1)

        self.ai_error_label = QtWidgets.QLabel()
        self.ai_error_label.setObjectName("AiErrorSummary")
        self.ai_error_label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.ai_error_label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.ai_error_label.setWordWrap(True)
        self.ai_error_area = QtWidgets.QScrollArea()
        self.ai_error_area.setObjectName("AiErrorArea")
        self.ai_error_area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.ai_error_area.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.ai_error_area.setWidgetResizable(True)
        self.ai_error_area.setWidget(self.ai_error_label)
        self.ai_error_area.hide()
        canvas_layout.addWidget(self._build_bottom_bar())
        body_layout.addWidget(canvas, 1)
        root_layout.addWidget(body, 1)

    def _build_sidebar(self) -> QtWidgets.QFrame:
        sidebar = QtWidgets.QFrame()
        sidebar.setObjectName("RuleSidebar")
        sidebar.setFixedWidth(280)
        layout = QtWidgets.QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 0, 1, 0)

        scroll = QtWidgets.QScrollArea()
        scroll.setObjectName("RuleScroll")
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        scroll.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidgetResizable(True)
        scroll.viewport().setObjectName("RuleViewport")
        scroll.viewport().setAutoFillBackground(False)
        scroll.setWidget(self.rule_panel)
        self.rule_panel.setAutoFillBackground(False)
        layout.addWidget(scroll)
        return sidebar

    def _build_header(self) -> QtWidgets.QFrame:
        header = QtWidgets.QFrame()
        header.setObjectName("HeaderBar")
        header.setFixedHeight(48)

        row = QtWidgets.QHBoxLayout(header)
        row.setContentsMargins(16, 0, 16, 0)
        row.setSpacing(8)

        row.addWidget(self._build_folder_controls(), 3)
        row.addStretch(1)

        self.theme_button = QtWidgets.QPushButton()
        self.theme_button.setObjectName("ThemeToggle")
        self.theme_button.setProperty("ghost", True)
        self.theme_button.setProperty("iconOnly", True)
        self.theme_button.setFixedSize(32, 32)
        self.theme_button.setIconSize(QtCore.QSize(16, 16))
        self.theme_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.theme_button.clicked.connect(self._toggle_theme)
        row.addWidget(self.theme_button)
        return header

    def _build_folder_controls(self) -> QtWidgets.QFrame:
        group = QtWidgets.QFrame()
        group.setObjectName("Card")
        group.setProperty("workspaceRole", "toolbar")
        row = QtWidgets.QHBoxLayout(group)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        self.choose_button = FolderPathButton()
        self.choose_button.clicked.connect(self._choose_folder)
        self.folder_input = self.choose_button
        self.folder_input.path_requested.connect(self._submit_folder_path)
        self.folder_input.set_recent_folders(self._recent_folders)

        self.include_subfolders = ModernCheckBox("包含子文件夹", self._theme)
        self.include_subfolders.setObjectName("IncludeSubfolders")
        self.include_subfolders.setToolTip("同时读取当前文件夹下各级子文件夹中的普通文件")
        self.include_subfolders.toggled.connect(self._load_folder)

        self.reload_button = QtWidgets.QPushButton()
        self.reload_button.setObjectName("SecondaryButton")
        self.reload_button.setProperty("ghost", True)
        self.reload_button.setProperty("iconOnly", True)
        self.reload_button.setFixedSize(32, 32)
        self.reload_button.setIconSize(QtCore.QSize(16, 16))
        self.reload_button.setToolTip("刷新当前文件列表")
        self.reload_button.setAccessibleName("刷新当前文件列表")
        self.reload_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.reload_button.clicked.connect(self._load_folder)

        row.addWidget(self.choose_button, 1)
        row.addWidget(self.include_subfolders)
        row.addWidget(self.reload_button)
        return group

    def _build_bottom_bar(self) -> QtWidgets.QFrame:
        bar = QtWidgets.QFrame()
        bar.setObjectName("CanvasActions")
        bar.setMinimumHeight(56)
        row = QtWidgets.QHBoxLayout(bar)
        row.setContentsMargins(16, 8, 16, 8)
        row.setSpacing(8)

        self.status_label = ElidingLabel("选择文件夹，或拖入文件或文件夹。")
        self.status_label.setObjectName("MutedText")

        feedback_area = QtWidgets.QWidget()
        feedback_area.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        feedback = QtWidgets.QVBoxLayout(feedback_area)
        feedback.setContentsMargins(0, 0, 0, 0)
        feedback.setSpacing(4)
        feedback.addWidget(self.preview_panel.summary_label)
        feedback.addWidget(self.status_label)
        feedback.addWidget(self.ai_error_area)

        self.undo_button = QtWidgets.QPushButton("撤销")
        self.undo_button.setObjectName("SecondaryButton")
        self.undo_button.setProperty("ghost", True)
        self.undo_button.setToolTip("撤销当前文件夹中最近一批改名")
        self.undo_button.setAccessibleName("撤销当前文件夹中最近一批改名")
        self.undo_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.undo_button.setEnabled(False)
        self.undo_button.clicked.connect(self._undo)

        self.redo_button = QtWidgets.QPushButton("重做")
        self.redo_button.setObjectName("SecondaryButton")
        self.redo_button.setProperty("ghost", True)
        self.redo_button.setToolTip("重做当前文件夹中刚撤销的一批改名")
        self.redo_button.setAccessibleName("重做当前文件夹中刚撤销的一批改名")
        self.redo_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.redo_button.setEnabled(False)
        self.redo_button.clicked.connect(self._redo)

        self.apply_button = QtWidgets.QPushButton("执行改名")
        self.apply_button.setObjectName("PrimaryButton")
        self.apply_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.apply_button.setEnabled(False)
        self.apply_button.clicked.connect(self._apply)

        row.addWidget(feedback_area, 1)
        row.addWidget(self.undo_button, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.redo_button, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.apply_button, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)
        return bar

    def _apply_theme(self) -> None:
        self._theme = get_theme(self._dark_mode)
        self.setStyleSheet(build_stylesheet(self._theme))
        line_height = self.ai_error_label.fontMetrics().lineSpacing()
        self.ai_error_area.setFixedHeight(2 * line_height + 8)
        mode = "切换到浅色模式" if self._dark_mode else "切换到深色模式"
        self.theme_button.setToolTip(mode)
        self.theme_button.setAccessibleName(mode)
        for button, icon in (
            (self.reload_button, "reload"),
            (self.theme_button, "sun" if self._dark_mode else "moon"),
        ):
            button.setIcon(themed_icon(icon, self._theme.text_secondary, self._theme.secondary_disabled_text))
        self.folder_input.set_theme(self._theme)
        self.rule_panel.set_theme(self._theme)
        self.preview_panel.set_theme(self._theme)
        self.include_subfolders.set_theme(self._theme)

    def _toggle_theme(self) -> None:
        self._dark_mode = not self._dark_mode
        self._apply_theme()
        self._save_window_state()

    def _restore_window_state(self, state: WindowState) -> None:
        position = QtCore.QPoint(state.x, state.y) if state.x is not None and state.y is not None else None
        screen = QtGui.QGuiApplication.screenAt(position) if position is not None else self.screen()
        available = (screen or QtGui.QGuiApplication.primaryScreen()).availableGeometry()
        width = min(state.width, available.width())
        height = min(state.height, available.height())
        self.resize(width, height)
        if screen is None:
            position = available.center() - self.rect().center()
        if position is not None:
            x = max(available.left(), min(position.x(), available.right() + 1 - self.width()))
            y = max(available.top(), min(position.y(), available.bottom() + 1 - self.height()))
            self.move(x, y)
        if state.maximized:
            self.setWindowState(self.windowState() | QtCore.Qt.WindowState.WindowMaximized)

    def _save_window_state(self) -> None:
        maximized = self.isMaximized()
        normal = not maximized and not self.isMinimized()
        geometry = self.geometry() if normal else self.normalGeometry()
        if not geometry.isValid():
            geometry = self.geometry()
        # QWidget.move() accepts the frame origin, while geometry() describes the client area.
        position = self.pos() if normal else geometry.topLeft() - (self.geometry().topLeft() - self.pos())
        try:
            self._state_store.save_window_state(WindowState(
                dark_mode=self._dark_mode, width=geometry.width(), height=geometry.height(),
                maximized=maximized, x=position.x(), y=position.y(),
            ))
        except OSError:
            pass

    def _set_drag_highlight(self, active: bool) -> None:
        self.folder_input.set_drag_active(active)
        self.preview_panel.set_drag_active(active)

    def dragEnterEvent(self, event: QtGui.QDragEnterEvent) -> None:
        if (
            not self.busy and event.possibleActions() & QtCore.Qt.DropAction.CopyAction
            and _dropped_input(event.mimeData()) is not None
        ):
            event.setDropAction(QtCore.Qt.DropAction.CopyAction)
            event.accept()
            self._set_drag_highlight(True)
            return
        event.ignore()

    def dragLeaveEvent(self, event: QtGui.QDragLeaveEvent) -> None:
        self._set_drag_highlight(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QtGui.QDropEvent) -> None:
        self._set_drag_highlight(False)
        if (
            not self.busy and event.possibleActions() & QtCore.Qt.DropAction.CopyAction
            and (dropped := _dropped_input(event.mimeData())) is not None
        ):
            folder, files = dropped
            event.setDropAction(QtCore.Qt.DropAction.CopyAction)
            event.accept()
            self.load_folder_path(folder, file_paths=files)
            return
        event.ignore()

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        if self.ai_session.running:
            self._close_after_ai = True
            self._stop_ai()
            event.ignore()
            return
        self.preview_panel.thumbnail_hover.clear()
        self._save_window_state()
        super().closeEvent(event)

    def _build_shortcuts(self) -> None:
        self._history_shortcuts = []
        for keys, button in (
            (("Ctrl+Z",), self.undo_button),
            (("Ctrl+Y", "Ctrl+Shift+Z"), self.redo_button),
            (("F5",), self.reload_button),
        ):
            shortcut = QtGui.QShortcut(self)
            shortcut.setKeys([QtGui.QKeySequence(key) for key in keys])
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(lambda target=button: self._trigger_shortcut(target))
            if button is not self.reload_button:
                self._history_shortcuts.append(shortcut)
        QtWidgets.QApplication.instance().focusChanged.connect(self._update_shortcut_focus)
        self._update_shortcut_focus(None, QtWidgets.QApplication.focusWidget())

    def _update_shortcut_focus(self, _old: QtWidgets.QWidget | None, current: QtWidgets.QWidget | None) -> None:
        editing_text = isinstance(current, (QtWidgets.QLineEdit, QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit))
        for shortcut in self._history_shortcuts:
            shortcut.setEnabled(not editing_text)

    def _trigger_shortcut(self, button: QtWidgets.QPushButton) -> None:
        if not self.busy and not self.preview_panel.is_editing() and button.isEnabled():
            button.click()

    def _schedule_preview(self) -> None:
        self.apply_button.setEnabled(False)
        self._preview_timer.start()

    def _initial_folder_for_dialog(self) -> str:
        current = self.folder_input.text().strip()
        if current and Path(current).is_dir():
            return current
        if self._last_folder and Path(self._last_folder).is_dir():
            return self._last_folder
        return ""

    def _choose_folder(self) -> None:
        if self.busy:
            return
        self.busy = True
        try:
            selected = QtWidgets.QFileDialog.getExistingDirectory(
                self,
                "选择包含待改名文件的文件夹",
                self._initial_folder_for_dialog(),
            )
        finally:
            self.busy = False
        if selected:
            self.load_folder_path(Path(selected))

    def load_folder_path(self, folder: Path, *, file_paths: set[Path] | None = None) -> None:
        if self.busy:
            return
        self._dropped_files = file_paths
        self.include_subfolders.setEnabled(file_paths is None)
        self.folder_input.setText(str(Path(os.path.abspath(folder))))
        self._load_folder()

    def _submit_folder_path(self, text: str) -> None:
        if self.busy:
            return
        requested = text.strip()
        if len(requested) >= 2 and requested.startswith('"') and requested.endswith('"'):
            requested = requested[1:-1]
        try:
            folder = Path(requested)
            valid = bool(requested) and folder.is_dir()
        except (OSError, ValueError):
            valid = False
        if valid:
            self.load_folder_path(folder)
            return
        self.folder_input.setText(self.folder_input.text())
        message = (f"路径不存在，或指向的不是文件夹。\n{requested}"
                   if requested else "请输入一个文件夹路径。")
        show_message(self, self._theme, "无法打开文件夹", message)

    def _read_selected_folder(self, renamed: dict[Path, Path] | None = None) -> str:
        self.preview_panel.thumbnail_hover.dismiss()
        self.contents = None
        folder_text = self.folder_input.text().strip()
        path = Path(folder_text).absolute() if folder_text else None
        folder_changed = path != self._folder_path
        scope_changed = folder_changed or self._loaded_file_scope != self._dropped_files
        if scope_changed:
            self.preview_panel.thumbnail_hover.clear_folder()
            self._excluded_paths.clear()
            self._manual_order.clear()
            self._manual_names.clear()
            self.ai_session.clear()
            self.preview_panel.table.clearSelection()
        self._folder_path = path
        self._loaded_file_scope = self._dropped_files
        if folder_changed:
            self.undo_history = RenameHistory()
            if path is not None:
                try:
                    self.undo_history = self._read_history(path, self._history_store().load())
                except (OSError, ValueError, RecursionError) as error:
                    show_message(self, self._theme, "读取改名历史失败", str(error), critical=True)
        self._update_history_buttons()

        if path is None:
            self.preview_panel.set_extensions(set())
            return "请选择文件夹，或拖入文件和文件夹。"
        recursive = self._dropped_files is None and self.include_subfolders.isChecked()
        try:
            if self._dropped_files is not None:
                self.contents = read_folder(path, file_paths=self._dropped_files)
            elif recursive:
                QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
                try:
                    self.contents = read_folder(path, include_subfolders=True)
                finally:
                    QtWidgets.QApplication.restoreOverrideCursor()
            else:
                self.contents = read_folder(path)
        except OSError as error:
            self.preview_panel.set_extensions(set())
            message = f"{error.filename}\n{error.strerror}" if error.filename else str(error)
            show_message(self, self._theme, "读取文件夹失败", message, critical=True)
            return "读取失败，请重新选择文件夹。"
        self._last_folder = str(path)
        try:
            self._recent_folders = self._state_store.save_last_folder(path)
        except OSError:
            self._recent_folders = valid_recent_folders([str(path), *self._recent_folders])
        self.folder_input.set_recent_folders(self._recent_folders)
        current_paths = {source.path for source in self.contents.files}
        # Remember entries from subfolders while the scan is limited to the root.
        def still_available(candidate: Path) -> bool:
            return candidate in current_paths or (not recursive and candidate.parent != path)

        self._excluded_paths = {candidate for candidate in self._excluded_paths if still_available(candidate)}
        self._manual_order = [candidate for candidate in self._manual_order if still_available(candidate)]
        extensions = {source.path.suffix.lower() for source in self.contents.files}
        extension_changes: dict[str, set[str]] | None = None
        if renamed is not None:
            extension_changes = {}
            for old_path, new_path in renamed.items():
                if new_path in current_paths:
                    extension_changes.setdefault(old_path.suffix.lower(), set()).add(new_path.suffix.lower())
        self.preview_panel.set_extensions(extensions, reset=scope_changed, extension_changes=extension_changes)
        current = set(self.contents.files)
        for records in (self.ai_session.suggestions, self.ai_session.errors, self.ai_session.skipped, self._manual_names):
            for source in records.keys() - current:
                if recursive or source.path.parent == path:
                    del records[source]
        return f"已读取 {len(self.contents.files)} 个文件。"

    def _load_folder(self) -> None:
        if self.ai_session.running:
            return
        message = self._read_selected_folder()
        self._refresh_preview()
        if self._dropped_files is not None and self.contents is not None:
            message = f"当前仅处理拖入的 {len(self.contents.files)} 个文件"
        elif self.entries and all(not entry.detail and entry.status in (READY, UNCHANGED) for entry in self.entries):
            message = "悬停图片原名可预览 · 双击或按 F2 编辑新文件名"
        self.status_label.setText(message)

    def _refresh_after_operation(self, message: str, pairs: list[RenamePair], undo: bool = False) -> None:
        renamed = (
            {pair.new_path: pair.old_path for pair in pairs}
            if undo else {pair.old_path: pair.new_path for pair in pairs}
        )
        selected_path = self.preview_panel.selected_path()
        if self._dropped_files is not None:
            self._dropped_files = {renamed.get(path, path) for path in self._dropped_files}
            self._loaded_file_scope = self._dropped_files
            message += " · 仅处理拖入的文件"
        self._manual_order = [renamed.get(path, path) for path in self._manual_order]
        self._excluded_paths = {renamed.get(path, path) for path in self._excluded_paths}
        self._manual_names = {
            source: name for source, name in self._manual_names.items() if source.path not in renamed
        }
        self._read_selected_folder(renamed)
        self.status_label.setText(
            message if self.contents is not None else "读取文件夹失败，请重新选择。"
        )
        self._refresh_preview(selected_path=renamed.get(selected_path, selected_path))

    def _ordered_files(self) -> tuple[SourceFile, ...]:
        if self.contents is None:
            return ()
        field = self.preview_panel.sort_field.currentData()
        if field is not None:
            root = self._folder_path if self.include_subfolders.isChecked() else None
            return sort_files(self.contents.files, field, self.preview_panel.sort_direction.currentData(), root=root)

        by_path = {source.path: source for source in self.contents.files}
        ordered = [by_path.pop(path) for path in self._manual_order if path in by_path]
        ordered.extend(by_path.values())
        return tuple(ordered)

    def _visible_files(self) -> tuple[SourceFile, ...]:
        files = self._ordered_files()
        extensions = self.preview_panel.selected_extensions()
        if extensions is None:
            return files
        return tuple(source for source in files if source.path.suffix.lower() in extensions)

    def _is_ai_candidate(self, source: SourceFile) -> bool:
        return is_ai_supported(source) and source.path not in self._excluded_paths

    def _check_file(self, filename: str, checked: bool) -> None:
        path = Path(filename)
        if checked:
            self._excluded_paths.discard(path)
        else:
            self._excluded_paths.add(path)
        self._schedule_preview()

    def _check_visible_files(self, checked: bool) -> None:
        paths = {entry.source.path for entry in self.entries}
        if checked:
            self._excluded_paths.difference_update(paths)
        else:
            self._excluded_paths.update(paths)
        self._refresh_preview()

    def _edit_name(self, source: SourceFile, name: str) -> None:
        self._manual_names[source] = name
        self.apply_button.setEnabled(False)
        # Let the table finish committing the editor before rebuilding its items.
        QtCore.QTimer.singleShot(0, self._refresh_preview)

    def _show_file_menu(self, source: SourceFile, position: QtCore.QPoint) -> None:
        self.preview_panel.show_file_menu(position, source, can_restore=source in self._manual_names)

    def _open_file(self, source: SourceFile) -> None:
        if not QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(source.path))):
            self.status_label.setText(f"无法打开文件：{source.path.name}")

    def _locate_file(self, source: SourceFile) -> None:
        try:
            if os.name == "nt":
                subprocess.Popen(
                    f'explorer.exe /select,"{source.path}"', creationflags=subprocess.CREATE_NO_WINDOW,
                )
            elif not QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(source.path.parent))):
                self.status_label.setText(f"无法打开所在文件夹：{source.path.parent}")
        except OSError as error:
            self.status_label.setText(f"无法打开资源管理器：{error}")

    def _restore_manual_name(self, source: SourceFile) -> None:
        if source in self._manual_names:
            del self._manual_names[source]
            self._refresh_preview(selected_path=source.path)

    def _move_selected_file(self, step: int) -> None:
        row = self.preview_panel.selected_row()
        neighbor = row + step
        if row < 0 or not 0 <= neighbor < len(self.entries):
            return

        order = [source.path for source in self._ordered_files()]
        first = order.index(self.entries[row].source.path)
        second = order.index(self.entries[neighbor].source.path)
        order[first], order[second] = order[second], order[first]
        scanned = set(order)
        reordered = iter(order)
        self._manual_order = [next(reordered) if path in scanned else path for path in self._manual_order]
        self._manual_order.extend(reordered)
        self.preview_panel.use_manual_sort()
        self._refresh_preview()

    def _refresh_preview(self, *, selected_path: Path | None = None) -> None:
        self._preview_timer.stop()
        self.entries = []
        self.apply_button.setEnabled(False)
        running = self.ai_session.running
        self.rule_panel.ai_generate_button.setEnabled(False)
        self.rule_panel.set_ai_retry_available(False)

        if self.contents is None:
            self.ai_error_area.hide()
            if self.folder_input.text().strip():
                self.preview_panel.show_empty(
                    summary="目录不可用",
                    title="无法读取当前文件夹",
                    hint="可拖入同一文件夹中的文件，或重新选择文件夹",
                    state="problem",
                    show_drop_zone=True,
                )
            else:
                self.preview_panel.show_empty(
                    summary="尚未选择文件夹",
                    title="将文件或文件夹拖入此处",
                    hint="可一次拖入同一文件夹中的多个文件，也可点击选择文件夹",
                    show_drop_zone=True,
                )
            return

        if not self.contents.files:
            searched = (
                "已检查所选文件夹及其子文件夹"
                if self.include_subfolders.isChecked() else "可开启「包含子文件夹」扩大搜索范围"
            )
            self.ai_error_area.hide()
            self.preview_panel.show_empty(
                summary="共 0 个文件 · 预计修改 0 个",
                title="该文件夹中没有可改名的普通文件" if self._dropped_files is None else "拖入的文件已不可用",
                hint=searched if self._dropped_files is None else "请重新拖入文件，或选择文件夹",
            )
            return

        files = self._visible_files()
        if not files:
            self.ai_error_area.hide()
            self.preview_panel.show_empty(
                summary="筛选出 0 个文件 · 预计修改 0 个",
                title="未选类型",
                hint="在筛选菜单中勾选扩展名，或选择「全部文件」。",
            )
            return

        extension_error = ""
        try:
            options = self.rule_panel.build_options()
            try:
                validate_options(options)
            except InvalidExtensionError as error:
                extension_error = str(error)
                options = replace(options, extension_mode=EXTENSION_KEEP)
            if (
                options.mode == AI_NAME and not running and self._ai_result_naming is not None
                and self._ai_result_naming != self._ai_naming_key(options)
            ):
                self.ai_session.clear()
                self._ai_result_naming = None
            visible_contents = replace(self.contents, files=files)
            self.entries = build_preview(
                visible_contents, options, self._excluded_paths,
                ai_suggested_stems=self.ai_session.suggestions, manual_names=self._manual_names,
            )
        except ValueError as error:
            self.ai_error_area.hide()
            self.preview_panel.show_empty(
                summary=str(error),
                title="改名参数需要调整",
                hint=str(error),
                state="problem",
            )
            return

        if options.mode == AI_NAME:
            self.rule_panel.ai_generate_button.setEnabled(
                not extension_error and not running and any(map(self._is_ai_candidate, files))
            )
            self.rule_panel.set_ai_retry_available(
                not extension_error and not running
                and any(source in self.ai_session.errors and self._is_ai_candidate(source) for source in files)
            )
            if self.ai_session.errors or self.ai_session.skipped:
                self.entries = [
                    replace(
                        entry,
                        detail=self.ai_session.errors.get(entry.source, ""),
                        skipped=self.ai_session.skipped.get(entry.source, ""),
                    )
                    if entry.checked and entry.source not in self._manual_names else entry for entry in self.entries
                ]
        root = self._folder_path if self.include_subfolders.isChecked() else None
        ready_count, issue_count = self.preview_panel.show_entries(
            self.entries, root=root, selected_path=selected_path, validation_message=extension_error,
        )
        self._update_ai_error()
        if ready_count and not issue_count and not running and not extension_error:
            self.apply_button.setEnabled(True)

    def _update_ai_error(self) -> None:
        row = self.preview_panel.selected_row()
        entry = self.entries[row] if 0 <= row < len(self.entries) else None
        if entry is None or not entry.detail:
            entry = next((entry for entry in self.entries if entry.detail), None)
        if entry is None:
            self.ai_error_area.hide()
            return
        message = f"AI 生成失败 · {self.preview_panel.original_name(entry.source)}\n{entry.detail}"
        if self.ai_error_label.text() != message:
            self.ai_error_label.setText(message)
            self.ai_error_area.setToolTip(f"<p>{escape(message).replace(chr(10), '<br>')}</p>")
            self.ai_error_area.verticalScrollBar().setValue(0)
        self.ai_error_area.show()

    @staticmethod
    def _ai_naming_key(options: RenameOptions) -> tuple[str, str]:
        prompt = options.ai_custom_prompt.strip() if options.ai_style == STYLE_CUSTOM else ""
        return options.ai_style, prompt

    def _settings_for_ai_options(self, options: RenameOptions) -> AiSettings:
        return replace(self._ai_settings, style=options.ai_style, custom_prompt=options.ai_custom_prompt)

    def _edit_ai_settings(self) -> None:
        if self.busy:
            return
        self.busy = True
        try:
            options = self.rule_panel.build_options()
            settings = self._ai_settings
            if options.mode == AI_NAME and (options.ai_style != STYLE_CUSTOM or options.ai_custom_prompt.strip()):
                settings = self._settings_for_ai_options(options)
            dialog = AiSettingsDialog(self, self._ai_config_store, settings, self._ai_load_error)
            if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
                if dialog.settings != self._ai_settings:
                    self.ai_session.clear()
                self._ai_settings = dialog.settings
                self._ai_load_error = ""
                self.status_label.setText("AI 设置已保存。")
                self._refresh_preview()
            dialog.deleteLater()
        finally:
            self.busy = False

    def _start_ai(self, *, retry_failed: bool = False) -> None:
        if self.busy or self.rule_panel.current_mode() != AI_NAME:
            return
        options = self.rule_panel.build_options()
        try:
            validate_options(options)
        except ValueError as error:
            self.status_label.setText(str(error))
            return
        sources = tuple(source for source in self._visible_files() if self._is_ai_candidate(source))
        if retry_failed and self._ai_result_naming != self._ai_naming_key(options):
            self._refresh_preview()
            return
        if retry_failed:
            sources = tuple(source for source in sources if source in self.ai_session.errors)
        if not sources:
            return
        if not self._ai_settings.model:
            self._edit_ai_settings()
            return
        settings = self._settings_for_ai_options(options)
        try:
            settings.validate()
        except ValueError as error:
            self.status_label.setText(str(error))
            return
        if settings != self._ai_settings:
            try:
                self._ai_config_store.save(settings)
            except OSError as error:
                self._ai_load_error = f"未能保存命名风格：{error}"
            else:
                self._ai_settings = settings
                self._ai_load_error = ""
        self._ai_result_naming = self._ai_naming_key(options)
        if not self.ai_session.start(settings, sources, retry_failed=retry_failed):
            if retry_failed:
                self._load_folder()
            return
        self.busy = True
        self._set_ai_running_controls(True)
        self.status_label.setText("正在准备重试失败项…" if retry_failed else f"正在准备处理 {len(sources)} 个文件…")
        self._refresh_preview()

    def _set_ai_running_controls(self, running: bool) -> None:
        self.rule_panel.set_ai_running(running)
        self.preview_panel.set_interaction_enabled(not running)
        self.choose_button.setEnabled(not running)
        self.include_subfolders.setEnabled(not running and self._dropped_files is None)
        self.reload_button.setEnabled(not running)
        self._update_history_buttons()

    def _update_history_buttons(self) -> None:
        available = not self.ai_session.running
        for button, undo in ((self.undo_button, True), (self.redo_button, False)):
            has_batch = self.undo_history.can_undo if undo else self.undo_history.can_redo
            in_scope = self.undo_history.fits_scope(self._dropped_files, undo=undo)
            button.setEnabled(available and has_batch and in_scope)
            button.setToolTip(button.accessibleName() if in_scope else "此批改名包含未拖入的文件。打开整个文件夹后可继续。")

    @property
    def last_rename(self) -> list[RenamePair] | None:
        return self.undo_history.last_rename

    def _history_store(self) -> RenameHistoryStore:
        assert self._folder_path is not None
        return RenameHistoryStore(self._state_store.path.parent, self._folder_path)

    def _read_history(self, folder: Path, saved: RenameHistory) -> RenameHistory:
        pending = self._unwritten_history.get(folder)
        if pending is not None and pending[0] == saved:
            return pending[1]
        self._unwritten_history.pop(folder, None)
        return saved

    def _write_history(self, store: RenameHistoryStore, previous: RenameHistory, updated: RenameHistory) -> str:
        self.undo_history = updated
        try:
            store.save(updated)
        except OSError as error:
            self._unwritten_history[store.folder] = (previous, updated)
            return f"历史保存失败，当前窗口仍可撤销或重做。\n{error}"
        self._unwritten_history.pop(store.folder, None)
        return ""

    def _ai_progress(self, current: int, total: int) -> None:
        self.status_label.setText(f"正在处理 {current}/{total}…")

    def _stop_ai(self) -> None:
        if self.ai_session.running:
            self.rule_panel.ai_stop_button.setEnabled(False)
            self.ai_session.cancel()
            self.status_label.setText("正在停止处理…")

    def _ai_finished(self, cancelled: bool, suggested: int, errors: int, skipped: int) -> None:
        self.busy = False
        self._set_ai_running_controls(False)
        self._refresh_preview()
        outcome = "已停止" if cancelled else "处理完成"
        message = f"{outcome} · {suggested} 条建议 · {skipped} 个跳过 · {errors} 个失败"
        if self._ai_load_error:
            message += f" · {self._ai_load_error}"
        self.status_label.setText(message)
        if self._close_after_ai:
            QtCore.QTimer.singleShot(0, self.close)

    def _apply(self) -> None:
        if self.busy or not self.apply_button.isEnabled():
            return
        entries = list(self.entries)
        changes = [entry for entry in entries if entry.status == READY]
        self.busy = True
        try:
            dialog = ConfirmRenameDialog(
                self, self._theme,
                [(self.preview_panel.original_name(entry.source), entry.target_name) for entry in changes],
            )
            try:
                confirmed = dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
            finally:
                dialog.deleteLater()
            if not confirmed:
                return
            store = self._history_store()
            with store.locked():
                saved = store.load()
                history = self._read_history(store.folder, saved)
                self.undo_history = history
                updated, pairs = history.apply(entries)
                warning = self._write_history(store, saved, updated)
        except (OSError, RenameTransactionError, ValueError, RecursionError) as error:
            show_message(self, self._theme, "改名失败", str(error), critical=True)
            self._load_folder()
        else:
            self._refresh_after_operation(f"已改名 {len(pairs)} 个文件。", pairs)
            if warning:
                show_message(self, self._theme, "历史保存失败", warning)
        finally:
            self.busy = False
            self._update_history_buttons()

    def _undo(self) -> None:
        self._replay_rename(undo=True)

    def _redo(self) -> None:
        self._replay_rename(undo=False)

    def _replay_rename(self, *, undo: bool) -> None:
        if self.busy or self._folder_path is None:
            return
        self.busy = True
        try:
            store = self._history_store()
            with store.locked():
                saved = store.load()
                history = self._read_history(store.folder, saved)
                if self.undo_history != history:
                    self.undo_history = history
                    raise RenameTransactionError("此文件夹的改名历史已更新，请检查预览后重试。")
                if not history.fits_scope(self._dropped_files, undo=undo):
                    raise RenameTransactionError("此批改名包含未拖入的文件。打开整个文件夹后可继续。")
                updated, pairs = history.replay(undo=undo)
                if not pairs:
                    return
                warning = self._write_history(store, saved, updated)
        except (OSError, RenameTransactionError, ValueError, RecursionError) as error:
            show_message(self, self._theme, "撤销失败" if undo else "重做失败", str(error), critical=True)
            self._load_folder()
        else:
            message = f"已还原 {len(pairs)} 个文件的名称。" if undo else f"已重做 {len(pairs)} 个文件的改名。"
            self._refresh_after_operation(message, pairs, undo=undo)
            if warning:
                show_message(self, self._theme, "历史保存失败", warning)
        finally:
            self.busy = False
            self._update_history_buttons()


def create_application(argv: list[str] | None = None) -> QtWidgets.QApplication:
    _enable_windows_high_dpi()
    if os.name == "nt":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p("FileRenamer.Desktop"))
    QtWidgets.QApplication.setHighDpiScaleFactorRoundingPolicy(
        QtCore.Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QtWidgets.QApplication(argv if argv is not None else sys.argv)
    app.aboutToQuit.connect(themed_icon.cache_clear)
    app.setWindowIcon(_app_icon())
    app.setStyle("Fusion")
    font = app.font()
    font.setFamilies(["Segoe UI Variable", "Microsoft YaHei UI", "PingFang SC", "Segoe UI"])
    font.setPointSize(11)
    font.setHintingPreference(QtGui.QFont.HintingPreference.PreferFullHinting)
    app.setFont(font)
    return app


def main() -> None:
    app = create_application()
    window = FileRenamerWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
