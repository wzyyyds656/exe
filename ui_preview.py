"""Preview table, file-list controls, and status display."""

from __future__ import annotations

from html import escape

from PySide6 import QtCore, QtGui, QtWidgets

from renamer import READY, UNCHANGED, PreviewEntry
from ui_controls import ModernComboBox
from ui_theme import ThemePalette


class PreviewPanel(QtWidgets.QFrame):
    """Preview card with summary counts, empty-state guidance, and highlighted table."""

    sort_changed = QtCore.Signal()
    filter_changed = QtCore.Signal()
    check_changed = QtCore.Signal(str, bool)
    check_all = QtCore.Signal(bool)
    move_requested = QtCore.Signal(int)
    name_edited = QtCore.Signal(object, str)

    def __init__(self, theme: ThemePalette, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._theme = theme
        self._last_entries: list[PreviewEntry] = []
        self._interaction_enabled = True
        self._build_ui()
        self.set_extensions(set())

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 12, 18, 14)
        layout.setSpacing(8)

        header = QtWidgets.QHBoxLayout()
        header.setSpacing(10)
        title = QtWidgets.QLabel("改名预览")
        title.setObjectName("SectionTitle")
        self.summary_label = QtWidgets.QLabel("尚未选择文件夹")
        self.summary_label.setObjectName("SummaryBadge")
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.summary_label)
        layout.addLayout(header)
        self.toolbar = QtWidgets.QWidget()
        self.toolbar.setLayout(self._build_toolbar())
        layout.addWidget(self.toolbar)

        self.preview_frame = QtWidgets.QFrame()
        self.preview_frame.setObjectName("PreviewFrame")
        frame_layout = QtWidgets.QVBoxLayout(self.preview_frame)
        frame_layout.setContentsMargins(1, 1, 1, 1)
        frame_layout.setSpacing(0)

        self.stack = QtWidgets.QStackedWidget()
        self.stack.addWidget(self._build_empty_state())
        self.stack.addWidget(self._build_table())
        frame_layout.addWidget(self.stack)

        layout.addWidget(self.preview_frame, 1)

    def _build_toolbar(self) -> QtWidgets.QHBoxLayout:
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        filter_label = QtWidgets.QLabel("筛选")
        filter_label.setObjectName("FieldLabel")
        self.extension_filter = ModernComboBox()
        self.extension_filter.setSizeAdjustPolicy(
            QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.extension_filter.setFixedWidth(126)
        self.extension_filter.setEnabled(False)
        filter_label.setBuddy(self.extension_filter)
        row.addWidget(filter_label)
        row.addWidget(self.extension_filter)
        self.extension_filter.currentIndexChanged.connect(lambda: self.filter_changed.emit())

        sort_label = QtWidgets.QLabel("排序")
        sort_label.setObjectName("FieldLabel")
        self.sort_field = ModernComboBox()
        for label, field in (
            ("文件名", "name"),
            ("修改时间", "modified_ns"),
            ("创建时间", "created_ns"),
            ("文件大小", "size"),
            ("手动顺序", None),
        ):
            self.sort_field.addItem(label, field)
        sort_label.setBuddy(self.sort_field)
        self.sort_direction = ModernComboBox()
        self.sort_direction.setAccessibleName("排序方向")
        self.sort_direction.addItem("升序", False)
        self.sort_direction.addItem("降序", True)
        self.sort_field.currentIndexChanged.connect(self._sort_changed)
        self.sort_direction.currentIndexChanged.connect(self._sort_changed)
        row.addSpacing(6)
        row.addWidget(sort_label)
        row.addWidget(self.sort_field)
        row.addWidget(self.sort_direction)
        row.addStretch(1)

        self.select_all_button = QtWidgets.QPushButton("全选")
        self.clear_all_button = QtWidgets.QPushButton("取消全选")
        self.move_up_button = QtWidgets.QPushButton("上移")
        self.move_down_button = QtWidgets.QPushButton("下移")
        for button, hint in (
            (self.select_all_button, "勾选当前筛选结果中的所有文件"),
            (self.clear_all_button, "取消勾选当前筛选结果中的所有文件"),
            (self.move_up_button, "将选中行向上移动一位"),
            (self.move_down_button, "将选中行向下移动一位"),
        ):
            button.setObjectName("SecondaryButton")
            button.setProperty("compact", True)
            button.setToolTip(hint)
            button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            button.setEnabled(False)
            row.addWidget(button)
        self.select_all_button.clicked.connect(lambda: self.check_all.emit(True))
        self.clear_all_button.clicked.connect(lambda: self.check_all.emit(False))
        self.move_up_button.clicked.connect(lambda: self.move_requested.emit(-1))
        self.move_down_button.clicked.connect(lambda: self.move_requested.emit(1))
        return row

    def set_extensions(self, extensions: set[str], reset: bool = False) -> None:
        current = None if reset else self.extension_filter.currentData()
        with QtCore.QSignalBlocker(self.extension_filter):
            self.extension_filter.clear()
            self.extension_filter.addItem("全部文件", None)
            for extension in sorted(extensions):
                label = f"仅 {extension}" if extension else "无扩展名"
                self.extension_filter.addItem(label, extension)
            index = self.extension_filter.findData(current)
            self.extension_filter.setCurrentIndex(max(0, index))
        self.extension_filter.setEnabled(bool(extensions))

    def _sort_changed(self) -> None:
        self.sort_direction.setEnabled(self.sort_field.currentData() is not None)
        self.sort_changed.emit()

    def use_manual_sort(self) -> None:
        with QtCore.QSignalBlocker(self.sort_field):
            self.sort_field.setCurrentIndex(self.sort_field.findData(None))
        self.sort_direction.setEnabled(False)

    def _build_empty_state(self) -> QtWidgets.QWidget:
        empty = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(empty)
        box.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        box.setSpacing(6)

        self.empty_title = QtWidgets.QLabel("将文件夹拖入此处，或点击上方“选择文件夹”")
        self.empty_title.setObjectName("EmptyStateTitle")
        self.empty_title.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.empty_hint = QtWidgets.QLabel("加载后将实时显示原文件名、新文件名及冲突检查结果")
        self.empty_hint.setObjectName("EmptyStateHint")
        self.empty_hint.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        box.addWidget(self.empty_title)
        box.addWidget(self.empty_hint)
        return empty

    def _build_table(self) -> QtWidgets.QTableWidget:
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setObjectName("PreviewTable")
        self.table.setHorizontalHeaderLabels(["勾选", "原文件名", "新文件名预览", "状态"])
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(
            QtWidgets.QAbstractItemView.EditTrigger.DoubleClicked | QtWidgets.QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.itemSelectionChanged.connect(self._update_actions)

        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QtWidgets.QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 64)
        self.table.setColumnWidth(3, 118)
        self.table.horizontalHeaderItem(2).setToolTip("双击或按 F2 编辑完整文件名（含扩展名）。")
        self.table.horizontalHeaderItem(3).setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        return self.table

    def _on_item_changed(self, item: QtWidgets.QTableWidgetItem) -> None:
        if not self._interaction_enabled:
            return
        if item.column() == 0:
            name = self.table.item(item.row(), 1).text()
            self.check_changed.emit(name, item.checkState() == QtCore.Qt.CheckState.Checked)
        elif item.column() == 2:
            entry = self._last_entries[item.row()]
            if entry.checked and item.text() != entry.target_name:
                self.name_edited.emit(entry.source, item.text())

    def set_interaction_enabled(self, enabled: bool) -> None:
        self._interaction_enabled = enabled
        self.toolbar.setEnabled(enabled)
        with QtCore.QSignalBlocker(self.table):
            for row in range(self.table.rowCount()):
                self.table.item(row, 0).setFlags(self._checkbox_flags())
                self.table.item(row, 2).setFlags(self._name_flags(self._last_entries[row].checked))

    def _checkbox_flags(self) -> QtCore.Qt.ItemFlag:
        flags = QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable
        if self._interaction_enabled:
            flags |= QtCore.Qt.ItemFlag.ItemIsUserCheckable
        return flags

    def _name_flags(self, checked: bool = False) -> QtCore.Qt.ItemFlag:
        flags = QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable
        if self._interaction_enabled and checked:
            flags |= QtCore.Qt.ItemFlag.ItemIsEditable
        return flags

    def selected_row(self) -> int:
        selected = self.table.selectionModel().selectedRows()
        return selected[0].row() if selected else -1

    def _update_actions(self) -> None:
        row = self.selected_row()
        self.move_up_button.setEnabled(row > 0)
        self.move_down_button.setEnabled(0 <= row < len(self._last_entries) - 1)
        self.select_all_button.setEnabled(any(not entry.checked for entry in self._last_entries))
        self.clear_all_button.setEnabled(any(entry.checked for entry in self._last_entries))

    def set_drag_active(self, active: bool) -> None:
        self.preview_frame.setProperty("dragActive", active)
        self.preview_frame.style().unpolish(self.preview_frame)
        self.preview_frame.style().polish(self.preview_frame)

    def set_theme(self, theme: ThemePalette) -> None:
        self._theme = theme
        if self._last_entries:
            self.show_entries(self._last_entries, redraw=True)

    def _set_summary(self, text: str, state: str = "neutral") -> None:
        self.summary_label.setText(text)
        self.summary_label.setProperty("state", state)
        self.summary_label.style().unpolish(self.summary_label)
        self.summary_label.style().polish(self.summary_label)

    def show_empty(self, summary: str, title: str, hint: str, state: str = "neutral") -> None:
        self._last_entries = []
        self.table.setRowCount(0)
        self.empty_title.setText(title)
        self.empty_hint.setText(hint)
        self._set_summary(summary, state)
        self.stack.setCurrentIndex(0)
        self._update_actions()

    def show_entries(self, entries: list[PreviewEntry], *, redraw: bool = False) -> tuple[int, int]:
        previous_row = self.selected_row()
        selected_name = self.table.item(previous_row, 1).text() if previous_row >= 0 else None
        scroll = self.table.verticalScrollBar().value()
        previous_entries = self._last_entries
        self._last_entries = list(entries)
        selected_row = -1
        self.table.setUpdatesEnabled(False)
        try:
            with QtCore.QSignalBlocker(self.table):
                self.table.clearSelection()
                self.table.setRowCount(len(entries))
                for row_index, entry in enumerate(entries):
                    if redraw or row_index >= len(previous_entries) or entry != previous_entries[row_index]:
                        self._set_row(row_index, entry)
                    if entry.source.path.name == selected_name:
                        selected_row = row_index
                if selected_row >= 0:
                    self.table.selectRow(selected_row)
                self.table.verticalScrollBar().setValue(scroll)
                if selected_row >= 0 and selected_row != previous_row:
                    self.table.scrollToItem(self.table.item(selected_row, 1))
        finally:
            self.table.setUpdatesEnabled(True)

        ready_count = sum(entry.status == READY for entry in entries)
        issue_count = sum(entry.status not in (READY, UNCHANGED) for entry in entries)
        scope = "共" if self.extension_filter.currentData() is None else "筛选出"
        summary = f"{scope} {len(entries)} 个文件 · 预计修改 {ready_count} 个"
        if issue_count:
            summary += f" · 异常 {issue_count} 个"
            state = "problem"
        else:
            state = "ready" if ready_count else "neutral"

        self._set_summary(summary, state)
        self.stack.setCurrentIndex(1)
        self._update_actions()
        return ready_count, issue_count

    def _set_row(self, row: int, entry: PreviewEntry) -> None:
        checkbox = QtWidgets.QTableWidgetItem()
        checkbox.setFlags(self._checkbox_flags())
        checkbox.setCheckState(QtCore.Qt.CheckState.Checked if entry.checked else QtCore.Qt.CheckState.Unchecked)
        old_item = QtWidgets.QTableWidgetItem(entry.source.path.name)
        old_item.setFlags(self._name_flags())
        old_item.setToolTip(entry.source.path.name)
        new_item = QtWidgets.QTableWidgetItem(entry.target_name)
        new_item.setFlags(self._name_flags(entry.checked))
        new_item.setToolTip(f"{entry.target_name}\n双击或按 F2 编辑完整文件名（含扩展名）。" if entry.checked else entry.target_name)
        status = entry.status
        if entry.detail:
            status = "生成失败"
        elif entry.skipped:
            status = "已跳过"
        status_item = QtWidgets.QTableWidgetItem(status)
        status_item.setFlags(self._name_flags())
        status_item.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        status_item.setToolTip(f"<qt>{escape(entry.detail)}</qt>" if entry.detail else entry.skipped)

        if entry.status == UNCHANGED:
            foreground = self._theme.status_same_fg
        else:
            if entry.status == READY:
                foreground, background = self._theme.status_ready_fg, self._theme.status_ready_bg
            else:
                foreground, background = self._theme.status_problem_fg, self._theme.status_problem_bg
                old_item.setForeground(QtGui.QColor(foreground))
            bold_font = self.table.font()
            bold_font.setWeight(QtGui.QFont.Weight.DemiBold)
            new_item.setFont(bold_font)
            status_item.setFont(bold_font)
            status_item.setBackground(QtGui.QColor(background))

        new_item.setForeground(QtGui.QColor(foreground))
        status_item.setForeground(QtGui.QColor(self._theme.status_problem_fg if entry.detail else foreground))
        for column, item in enumerate((checkbox, old_item, new_item, status_item)):
            self.table.setItem(row, column, item)
