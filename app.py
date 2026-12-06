"""Windows desktop interface for safe batch file renaming (PySide6)."""

from __future__ import annotations

import ctypes
import os
import sys
from dataclasses import replace
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from ai_config import AiConfigStore, AiSettings
from ai_session import AiSession
from app_config import AppStateStore
from presets import PresetStore
from renamer import (
    AI_NAME,
    READY,
    FolderContents,
    PreviewEntry,
    RenamePair,
    RenameTransactionError,
    SourceFile,
    apply_preview,
    build_preview,
    is_ai_supported,
    read_folder,
    redo_rename,
    sort_files,
    undo_rename,
    validate_options,
)
from ui_ai import AiSettingsDialog
from ui_preview import PreviewPanel
from ui_theme import APP_VERSION, build_stylesheet, get_theme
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


def _first_dropped_folder(mime_data: QtCore.QMimeData) -> Path | None:
    if not mime_data.hasUrls():
        return None
    for url in mime_data.urls():
        if url.isLocalFile():
            candidate = Path(url.toLocalFile())
            if candidate.is_dir():
                return candidate
    return None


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
        self.resize(1040, 720)
        self.setMinimumSize(820, 660)
        self.setAcceptDrops(True)

        self._dark_mode = False
        self._theme = get_theme(self._dark_mode)
        self.contents: FolderContents | None = None
        self._folder_path: Path | None = None
        self._excluded_names: set[str] = set()
        self._manual_order: list[str] = []
        self._manual_names: dict[SourceFile, str] = {}
        self.entries: list[PreviewEntry] = []
        self.last_rename: list[RenamePair] | None = None
        self._redo_plan: list[RenamePair] | None = None
        self.busy = False
        self.ai_session = AiSession(self)
        self.ai_session.progress.connect(self._ai_progress)
        self.ai_session.updated.connect(self._refresh_preview)
        self.ai_session.finished.connect(self._ai_finished)
        self._ai_config_store = ai_config_store if ai_config_store is not None else AiConfigStore()
        self._state_store = state_store if state_store is not None else AppStateStore()
        self._last_folder = self._state_store.load_last_folder()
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
        self._apply_theme()
        self._refresh_preview()

    def _build_ui(self, preset_store: PresetStore | None) -> None:
        central = QtWidgets.QWidget()
        central.setObjectName("CentralRoot")
        self.setCentralWidget(central)

        root_layout = QtWidgets.QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addWidget(self._build_header())

        body = QtWidgets.QWidget()
        body_layout = QtWidgets.QVBoxLayout(body)
        body_layout.setContentsMargins(22, 16, 22, 16)
        body_layout.setSpacing(12)

        body_layout.addWidget(self._build_folder_card())

        self.rule_panel = RulePanel(self._theme, preset_store=preset_store)
        self.rule_panel.changed.connect(self._schedule_preview)
        self.rule_panel.ai_settings_button.clicked.connect(self._edit_ai_settings)
        self.rule_panel.ai_generate_button.clicked.connect(self._start_ai)
        self.rule_panel.ai_stop_button.clicked.connect(self._stop_ai)
        body_layout.addWidget(self.rule_panel)

        self.preview_panel = PreviewPanel(self._theme)
        self.preview_panel.sort_changed.connect(self._refresh_preview)
        self.preview_panel.filter_changed.connect(self._refresh_preview)
        self.preview_panel.check_changed.connect(self._check_file)
        self.preview_panel.check_all.connect(self._check_visible_files)
        self.preview_panel.move_requested.connect(self._move_selected_file)
        self.preview_panel.name_edited.connect(self._edit_name)
        self.preview_panel.table.itemSelectionChanged.connect(self._update_ai_error)
        body_layout.addWidget(self.preview_panel, 1)

        self.ai_error_label = QtWidgets.QLabel()
        self.ai_error_label.setObjectName("AiErrorSummary")
        self.ai_error_label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.ai_error_label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.ai_error_label.setWordWrap(True)
        self.ai_error_label.hide()
        body_layout.addWidget(self.ai_error_label)
        body_layout.addLayout(self._build_bottom_bar())
        root_layout.addWidget(body, 1)

    def _build_header(self) -> QtWidgets.QFrame:
        header = QtWidgets.QFrame()
        header.setObjectName("HeaderBar")
        header.setFixedHeight(64)

        row = QtWidgets.QHBoxLayout(header)
        row.setContentsMargins(24, 0, 24, 0)
        row.setSpacing(10)

        title = QtWidgets.QLabel("文件批量重命名")
        title.setObjectName("AppTitle")
        row.addWidget(title)
        row.addStretch(1)

        version_badge = QtWidgets.QLabel(APP_VERSION)
        version_badge.setObjectName("VersionBadge")
        version_badge.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed, QtWidgets.QSizePolicy.Policy.Fixed)
        row.addWidget(version_badge, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)

        self.theme_button = QtWidgets.QPushButton("深色模式")
        self.theme_button.setObjectName("ThemeToggle")
        self.theme_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.theme_button.clicked.connect(self._toggle_theme)
        row.addWidget(self.theme_button)
        return header

    def _build_folder_card(self) -> QtWidgets.QFrame:
        self.folder_card = QtWidgets.QFrame()
        self.folder_card.setObjectName("Card")

        layout = QtWidgets.QVBoxLayout(self.folder_card)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)

        row = QtWidgets.QHBoxLayout()
        row.setSpacing(10)

        title = QtWidgets.QLabel("文件夹")
        title.setObjectName("SectionTitle")
        title.setFixedWidth(72)

        self.folder_input = QtWidgets.QLineEdit()
        self.folder_input.setReadOnly(True)
        self.folder_input.setPlaceholderText("尚未选择文件夹，可点击右侧按钮或直接拖入")

        self.choose_button = QtWidgets.QPushButton("选择文件夹")
        self.choose_button.setObjectName("SecondaryButton")
        self.choose_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.choose_button.clicked.connect(self._choose_folder)

        self.reload_button = QtWidgets.QPushButton("重新读取")
        self.reload_button.setObjectName("SecondaryButton")
        self.reload_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.reload_button.clicked.connect(self._load_folder)

        row.addWidget(title)
        row.addWidget(self.folder_input, 1)
        row.addWidget(self.choose_button)
        row.addWidget(self.reload_button)
        layout.addLayout(row)

        hint_row = QtWidgets.QHBoxLayout()
        hint_row.setSpacing(10)
        spacer = QtWidgets.QWidget()
        spacer.setFixedWidth(72)
        hint = QtWidgets.QLabel("支持从资源管理器拖入文件夹，仅读取当前目录中的普通文件。")
        hint.setObjectName("MutedText")
        hint_row.addWidget(spacer)
        hint_row.addWidget(hint, 1)
        layout.addLayout(hint_row)
        return self.folder_card

    def _build_bottom_bar(self) -> QtWidgets.QHBoxLayout:
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(2, 4, 2, 0)
        row.setSpacing(10)

        self.status_label = QtWidgets.QLabel("选择或拖入文件夹后，先检查改名预览。")
        self.status_label.setObjectName("MutedText")

        self.undo_button = QtWidgets.QPushButton("撤销上次改名")
        self.undo_button.setObjectName("SecondaryButton")
        self.undo_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.undo_button.setEnabled(False)
        self.undo_button.clicked.connect(self._undo)

        self.redo_button = QtWidgets.QPushButton("重做改名")
        self.redo_button.setObjectName("SecondaryButton")
        self.redo_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.redo_button.setEnabled(False)
        self.redo_button.clicked.connect(self._redo)

        self.apply_button = QtWidgets.QPushButton("执行改名")
        self.apply_button.setObjectName("PrimaryButton")
        self.apply_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.apply_button.setEnabled(False)
        self.apply_button.clicked.connect(self._apply)

        row.addWidget(self.status_label, 1)
        row.addWidget(self.undo_button)
        row.addWidget(self.redo_button)
        row.addWidget(self.apply_button)
        return row

    def _apply_theme(self) -> None:
        self._theme = get_theme(self._dark_mode)
        self.setStyleSheet(build_stylesheet(self._theme))
        self.theme_button.setText("浅色模式" if self._dark_mode else "深色模式")
        self.rule_panel.set_theme(self._theme)
        self.preview_panel.set_theme(self._theme)

    def _toggle_theme(self) -> None:
        self._dark_mode = not self._dark_mode
        self._apply_theme()

    def _set_drag_highlight(self, active: bool) -> None:
        self.folder_card.setProperty("dragActive", active)
        self.folder_card.style().unpolish(self.folder_card)
        self.folder_card.style().polish(self.folder_card)
        self.preview_panel.set_drag_active(active)

    def dragEnterEvent(self, event: QtGui.QDragEnterEvent) -> None:
        if not self.busy and _first_dropped_folder(event.mimeData()) is not None:
            event.acceptProposedAction()
            self._set_drag_highlight(True)
            return
        event.ignore()

    def dragLeaveEvent(self, event: QtGui.QDragLeaveEvent) -> None:
        self._set_drag_highlight(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QtGui.QDropEvent) -> None:
        self._set_drag_highlight(False)
        folder = _first_dropped_folder(event.mimeData())
        if folder is not None and not self.busy:
            event.acceptProposedAction()
            self.load_folder_path(folder)
            return
        event.ignore()

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        if self.ai_session.running:
            self._close_after_ai = True
            self._stop_ai()
            event.ignore()
            return
        super().closeEvent(event)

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

    def load_folder_path(self, folder: Path) -> None:
        if self.busy:
            return
        self.folder_input.setText(str(folder))
        self._load_folder()

    def _read_selected_folder(self) -> str:
        self.contents = None
        folder_text = self.folder_input.text().strip()
        path = Path(folder_text).absolute() if folder_text else None
        folder_changed = str(path) != str(self._folder_path)
        if folder_changed:
            self._excluded_names.clear()
            self._manual_order.clear()
            self._manual_names.clear()
            self._redo_plan = None
            self._update_history_buttons()
            self.ai_session.clear()
            self.preview_panel.table.clearSelection()
        self._folder_path = path

        if path is None:
            self.preview_panel.set_extensions(set())
            return "请选择或拖入一个文件夹。"
        try:
            self.contents = read_folder(path)
        except OSError as error:
            self.preview_panel.set_extensions(set())
            QtWidgets.QMessageBox.critical(self, "读取文件夹失败", str(error))
            return "读取失败，请重新选择文件夹。"
        self._last_folder = str(path)
        try:
            self._state_store.save_last_folder(path)
        except OSError:
            pass
        names = {source.path.name for source in self.contents.files}
        self._excluded_names.intersection_update(names)
        self._manual_order = [name for name in self._manual_order if name in names]
        extensions = {source.path.suffix.lower() for source in self.contents.files}
        self.preview_panel.set_extensions(extensions, reset=folder_changed)
        current = set(self.contents.files)
        for records in (self.ai_session.suggestions, self.ai_session.errors, self.ai_session.skipped, self._manual_names):
            for source in records.keys() - current:
                del records[source]
        return f"已读取 {len(self.contents.files)} 个文件。"

    def _load_folder(self) -> None:
        if self.ai_session.running:
            return
        self.status_label.setText(self._read_selected_folder())
        self._refresh_preview()

    def _refresh_after_operation(self, message: str, pairs: list[RenamePair], undo: bool = False) -> None:
        renamed = {}
        for pair in pairs:
            if pair.old_path.parent == self._folder_path:
                before, after = (pair.new_path, pair.old_path) if undo else (pair.old_path, pair.new_path)
                renamed[before.name] = after.name
        self._manual_order = [renamed.get(name, name) for name in self._manual_order]
        self._manual_names = {
            source: name for source, name in self._manual_names.items() if source.path.name not in renamed
        }
        self._read_selected_folder()
        self.status_label.setText(
            message if self.contents is not None else "读取文件夹失败，请重新选择。"
        )
        self._refresh_preview()

    def _ordered_files(self) -> tuple[SourceFile, ...]:
        if self.contents is None:
            return ()
        field = self.preview_panel.sort_field.currentData()
        if field is not None:
            return sort_files(self.contents.files, field, self.preview_panel.sort_direction.currentData())

        by_name = {source.path.name: source for source in self.contents.files}
        ordered = [by_name.pop(name) for name in self._manual_order if name in by_name]
        ordered.extend(by_name.values())
        return tuple(ordered)

    def _visible_files(self) -> tuple[SourceFile, ...]:
        files = self._ordered_files()
        extension = self.preview_panel.extension_filter.currentData()
        if extension is None:
            return files
        return tuple(source for source in files if source.path.suffix.lower() == extension)

    def _is_ai_candidate(self, source: SourceFile) -> bool:
        return is_ai_supported(source) and source.path.name not in self._excluded_names

    def _check_file(self, name: str, checked: bool) -> None:
        if checked:
            self._excluded_names.discard(name)
        else:
            self._excluded_names.add(name)
        self._schedule_preview()

    def _check_visible_files(self, checked: bool) -> None:
        names = {entry.source.path.name for entry in self.entries}
        if checked:
            self._excluded_names.difference_update(names)
        else:
            self._excluded_names.update(names)
        self._refresh_preview()

    def _edit_name(self, source: SourceFile, name: str) -> None:
        self._manual_names[source] = name
        self.apply_button.setEnabled(False)
        # Let the table finish committing the editor before rebuilding its items.
        QtCore.QTimer.singleShot(0, self._refresh_preview)

    def _move_selected_file(self, step: int) -> None:
        row = self.preview_panel.selected_row()
        neighbor = row + step
        if row < 0 or not 0 <= neighbor < len(self.entries):
            return

        order = [source.path.name for source in self._ordered_files()]
        first = order.index(self.entries[row].source.path.name)
        second = order.index(self.entries[neighbor].source.path.name)
        order[first], order[second] = order[second], order[first]
        self._manual_order = order
        self.preview_panel.use_manual_sort()
        self._refresh_preview()

    def _refresh_preview(self) -> None:
        self._preview_timer.stop()
        self.entries = []
        self.apply_button.setEnabled(False)
        running = self.ai_session.running
        self.rule_panel.ai_generate_button.setEnabled(False)

        if self.contents is None:
            self.ai_error_label.hide()
            if self.folder_input.text().strip():
                self.preview_panel.show_empty(
                    summary="目录不可用",
                    title="无法读取当前文件夹",
                    hint="请检查路径是否存在，或重新选择文件夹",
                    state="problem",
                )
            else:
                self.preview_panel.show_empty(
                    summary="尚未选择文件夹",
                    title="将文件夹拖入此处，或点击上方“选择文件夹”",
                    hint="加载后将实时显示原文件名、新文件名及冲突检查结果",
                )
            return

        if not self.contents.files:
            self.ai_error_label.hide()
            self.preview_panel.show_empty(
                summary="共 0 个文件 · 预计修改 0 个",
                title="该文件夹中没有可改名的普通文件",
                hint="当前版本仅处理所选目录下的普通文件，子目录会自动跳过",
            )
            return

        files = self._visible_files()

        try:
            options = self.rule_panel.build_options()
            visible_contents = replace(self.contents, files=files)
            self.entries = build_preview(
                visible_contents, options, self._excluded_names,
                ai_suggested_stems=self.ai_session.suggestions, manual_names=self._manual_names,
            )
        except ValueError as error:
            self.ai_error_label.hide()
            self.preview_panel.show_empty(
                summary=str(error),
                title="改名参数需要调整",
                hint=str(error),
                state="problem",
            )
            return

        if options.mode == AI_NAME:
            self.rule_panel.ai_generate_button.setEnabled(not running and any(map(self._is_ai_candidate, files)))
            if self.ai_session.errors or self.ai_session.skipped:
                self.entries = [
                    replace(
                        entry,
                        detail=self.ai_session.errors.get(entry.source, ""),
                        skipped=self.ai_session.skipped.get(entry.source, ""),
                    )
                    if entry.checked and entry.source not in self._manual_names else entry for entry in self.entries
                ]
        ready_count, issue_count = self.preview_panel.show_entries(self.entries)
        self._update_ai_error()
        if ready_count and not issue_count and not running:
            self.apply_button.setEnabled(True)

    def _update_ai_error(self) -> None:
        row = self.preview_panel.selected_row()
        entry = self.entries[row] if 0 <= row < len(self.entries) else None
        if entry is None or not entry.detail:
            entry = next((entry for entry in self.entries if entry.detail), None)
        if entry is None:
            self.ai_error_label.hide()
            return
        message = f"AI 生成失败 · {entry.source.path.name}\n{entry.detail}"
        if self.ai_error_label.text() != message:
            self.ai_error_label.setText(message)
        self.ai_error_label.show()

    def _edit_ai_settings(self) -> None:
        if self.busy:
            return
        self.busy = True
        try:
            dialog = AiSettingsDialog(self, self._ai_config_store, self._ai_settings, self._ai_load_error)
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

    def _start_ai(self) -> None:
        if self.busy or self.rule_panel.current_mode() != AI_NAME:
            return
        options = self.rule_panel.build_options()
        try:
            validate_options(options)
        except ValueError as error:
            self.status_label.setText(str(error))
            return
        sources = tuple(source for source in self._visible_files() if self._is_ai_candidate(source))
        if not sources:
            return
        if not self._ai_settings.model:
            self._edit_ai_settings()
            return
        self.ai_session.start(self._ai_settings, sources)
        self.busy = True
        self._set_ai_running_controls(True)
        self.status_label.setText(f"正在准备处理 {len(sources)} 个文件…")
        self._refresh_preview()

    def _set_ai_running_controls(self, running: bool) -> None:
        self.rule_panel.set_ai_running(running)
        self.preview_panel.set_interaction_enabled(not running)
        self.choose_button.setEnabled(not running)
        self.reload_button.setEnabled(not running)
        self._update_history_buttons()

    def _update_history_buttons(self) -> None:
        available = not self.ai_session.running
        self.undo_button.setEnabled(available and bool(self.last_rename))
        self.redo_button.setEnabled(available and bool(self._redo_plan))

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
        self.status_label.setText(f"{outcome} · {suggested} 条建议 · {skipped} 个跳过 · {errors} 个失败")
        if self._close_after_ai:
            QtCore.QTimer.singleShot(0, self.close)

    def _apply(self) -> None:
        if self.busy or not self.apply_button.isEnabled():
            return
        entries = list(self.entries)
        count = sum(entry.status == READY for entry in entries)
        self.busy = True
        try:
            answer = QtWidgets.QMessageBox.question(
                self,
                "确认改名",
                f"即将改名 {count} 个文件，是否继续？",
                QtWidgets.QMessageBox.StandardButton.Yes
                | QtWidgets.QMessageBox.StandardButton.No,
                QtWidgets.QMessageBox.StandardButton.Yes,
            )
            if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                return
            self._redo_plan = None
            self._update_history_buttons()
            self.last_rename = apply_preview(entries)
        except (OSError, RenameTransactionError) as error:
            QtWidgets.QMessageBox.critical(self, "改名失败", str(error))
            self._load_folder()
        else:
            self._update_history_buttons()
            self._refresh_after_operation(f"已改名 {count} 个文件。", self.last_rename)
        finally:
            self.busy = False

    def _undo(self) -> None:
        if self.busy or not self.last_rename:
            return
        self.busy = True
        try:
            redo_plan = undo_rename(self.last_rename)
        except (OSError, RenameTransactionError) as error:
            QtWidgets.QMessageBox.critical(self, "撤销失败", str(error))
            self._load_folder()
        else:
            pairs = self.last_rename
            self.last_rename = None
            self._redo_plan = redo_plan
            self._update_history_buttons()
            self._refresh_after_operation(f"已还原 {len(pairs)} 个文件的名称。", pairs, undo=True)
        finally:
            self.busy = False

    def _redo(self) -> None:
        if self.busy or not self._redo_plan:
            return
        self.busy = True
        try:
            self.last_rename = redo_rename(self._redo_plan)
        except (OSError, RenameTransactionError) as error:
            QtWidgets.QMessageBox.critical(self, "重做失败", str(error))
            self._load_folder()
        else:
            self._redo_plan = None
            self._update_history_buttons()
            self._refresh_after_operation(f"已重做 {len(self.last_rename)} 个文件的改名。", self.last_rename)
        finally:
            self.busy = False


def create_application(argv: list[str] | None = None) -> QtWidgets.QApplication:
    _enable_windows_high_dpi()
    if os.name == "nt":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p("FileRenamer.Desktop"))
    QtWidgets.QApplication.setHighDpiScaleFactorRoundingPolicy(
        QtCore.Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QtWidgets.QApplication(argv if argv is not None else sys.argv)
    app.setWindowIcon(_app_icon())
    app.setStyle("Fusion")
    font = QtGui.QFont("Microsoft YaHei UI", 10)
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
