"""Preview table, file-list controls, and status display."""

from __future__ import annotations

from html import escape
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from renamer import READY, UNCHANGED, PreviewEntry, SourceFile
from ui_controls import ElidingLabel, ExtensionFilterButton, ModernComboBox, _popup_card, paint_checkbox
from ui_theme import ThemePalette, themed_icon
from ui_thumbnail import IMAGE_SUFFIXES, ThumbnailHover


class FolderDropZone(QtWidgets.QAbstractButton):
    def __init__(self, theme: ThemePalette, icon_slot: QtWidgets.QWidget) -> None:
        super().__init__()
        self.theme = theme
        self.drag_active = False
        self._icon_slot = icon_slot
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        self.setAccessibleName("选择文件夹")
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)

    def enterEvent(self, event: QtGui.QEnterEvent) -> None:
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event: QtCore.QEvent) -> None:
        super().leaveEvent(event)
        self.update()

    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:
        theme = self.theme
        border = theme.drop_border if self.drag_active or self.hasFocus() else theme.input_hover_border
        foreground = theme.drop_border if self.drag_active else theme.text_muted
        with QtGui.QPainter(self) as painter:
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            pen = QtGui.QPen(QtGui.QColor(border), 1.5)
            pen.setDashPattern([3.0, 3.0])
            painter.setPen(pen)
            if self.drag_active:
                painter.setBrush(QtGui.QColor(theme.drop_bg))
            elif self.isDown():
                painter.setBrush(QtGui.QColor(theme.secondary_pressed))
            elif self.isEnabled() and self.underMouse():
                painter.setBrush(QtGui.QColor(theme.segment_hover_bg))
            painter.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(1, 1, -1, -1), 12, 12)
            icon_rect = self._icon_slot.contentsRect()
            icon_rect.moveTopLeft(self.mapFromGlobal(self._icon_slot.mapToGlobal(icon_rect.topLeft())))
            icon = themed_icon("folder-drop", foreground, theme.secondary_disabled_text, icon_rect.width())
            mode = QtGui.QIcon.Mode.Normal if self.isEnabled() else QtGui.QIcon.Mode.Disabled
            icon.paint(painter, icon_rect, mode=mode)


class PreviewItemDelegate(QtWidgets.QStyledItemDelegate):
    """Render row selection, centered checkboxes, and status badges."""

    def __init__(self, theme: ThemePalette, parent: QtWidgets.QTableWidget) -> None:
        super().__init__(parent)
        self.theme = theme

    def paint(
        self,
        painter: QtGui.QPainter,
        option: QtWidgets.QStyleOptionViewItem,
        index: QtCore.QModelIndex,
    ) -> None:
        cell = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(cell, index)
        cell.state &= ~QtWidgets.QStyle.StateFlag.State_HasFocus
        style = cell.widget.style()
        if index.column() == 0:
            indicator = QtCore.QRectF(0, 0, 16, 16)
            indicator.moveCenter(QtCore.QRectF(cell.rect).center())
            cell.features &= ~QtWidgets.QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator
            style.drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, cell, painter, cell.widget)
            paint_checkbox(
                painter, indicator, self.theme,
                checked=cell.checkState == QtCore.Qt.CheckState.Checked,
                enabled=bool(index.flags() & QtCore.Qt.ItemFlag.ItemIsUserCheckable),
                hovered=bool(cell.state & QtWidgets.QStyle.StateFlag.State_MouseOver),
            )
            return
        if index.column() != 3:
            style.drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, cell, painter, cell.widget)
            return

        text = cell.text
        fill = QtGui.QBrush(cell.backgroundBrush)
        foreground = cell.palette.color(QtGui.QPalette.ColorRole.Text)
        selected = bool(cell.state & QtWidgets.QStyle.StateFlag.State_Selected)
        if fill.style() == QtCore.Qt.BrushStyle.NoBrush:
            if selected and text == UNCHANGED:
                fill = QtGui.QBrush(QtGui.QColor(self.theme.status_same_selected_bg))
                foreground = QtGui.QColor(self.theme.table_selected_text)
            else:
                fill = QtGui.QBrush(QtGui.QColor(self.theme.status_same_bg))
        cell.text = ""
        cell.backgroundBrush = QtGui.QBrush()
        style.drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, cell, painter, cell.widget)

        painter.save()
        painter.setClipRect(cell.rect, QtCore.Qt.ClipOperation.IntersectClip)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setFont(cell.font)
        metrics = painter.fontMetrics()
        width = min(cell.rect.width() - 8, metrics.horizontalAdvance(text) + 16)
        height = min(cell.rect.height() - 4, metrics.height() + 8)
        badge = QtCore.QRectF(0, 0, width, height)
        badge.moveCenter(QtCore.QRectF(cell.rect).center())
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(badge, height / 2, height / 2)
        painter.setPen(foreground)
        label = metrics.elidedText(text, QtCore.Qt.TextElideMode.ElideRight, width - 16)
        painter.drawText(badge, QtCore.Qt.AlignmentFlag.AlignCenter, label)
        painter.restore()

    def editorEvent(
        self, event: QtCore.QEvent, model: QtCore.QAbstractItemModel,
        option: QtWidgets.QStyleOptionViewItem, index: QtCore.QModelIndex,
    ) -> bool:
        mouse_events = (
            QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease,
            QtCore.QEvent.Type.MouseButtonDblClick,
        )
        if index.column() != 0 or event.type() not in mouse_events:
            return super().editorEvent(event, model, option, index)
        flags = QtCore.Qt.ItemFlag
        if not index.flags() & flags.ItemIsUserCheckable or not index.flags() & flags.ItemIsEnabled:
            return False
        if event.button() != QtCore.Qt.MouseButton.LeftButton or not option.rect.contains(event.position().toPoint()):
            return False
        if event.type() != QtCore.QEvent.Type.MouseButtonRelease:
            return True
        role = QtCore.Qt.ItemDataRole.CheckStateRole
        state = QtCore.Qt.CheckState
        checked = index.data(role) == state.Checked.value
        return model.setData(index, state.Unchecked if checked else state.Checked, role)


class PreviewPanel(QtWidgets.QFrame):
    """Preview card with summary counts, empty-state guidance, and highlighted table."""

    sort_changed = QtCore.Signal()
    filter_changed = QtCore.Signal()
    check_changed = QtCore.Signal(str, bool)
    check_all = QtCore.Signal(bool)
    move_requested = QtCore.Signal(int)
    name_edited = QtCore.Signal(object, str)
    folder_requested = QtCore.Signal()
    context_requested = QtCore.Signal(object, QtCore.QPoint)
    open_requested = QtCore.Signal(object)
    locate_requested = QtCore.Signal(object)
    restore_name_requested = QtCore.Signal(object)

    def __init__(self, theme: ThemePalette, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setProperty("workspaceRole", "preview")
        self.setAccessibleName("改名预览")
        self._theme = theme
        self._last_entries: list[PreviewEntry] = []
        self._validation_message = ""
        self._display_root: Path | None = None
        self._interaction_enabled = True
        self._build_ui()
        self._build_file_menu()
        self.set_extensions(set())

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.summary_label = ElidingLabel("尚未选择文件夹")
        self.summary_label.setObjectName("SummaryBadge")
        self.toolbar = QtWidgets.QWidget(self)
        self.toolbar.setObjectName("PreviewToolbar")
        self.toolbar.setAttribute(QtCore.Qt.WidgetAttribute.WA_StyledBackground)
        self.toolbar.setMinimumHeight(40)
        self._build_toolbar()
        layout.addWidget(self.toolbar)

        self.preview_frame = QtWidgets.QFrame()
        self.preview_frame.setObjectName("PreviewFrame")
        frame_layout = QtWidgets.QVBoxLayout(self.preview_frame)
        frame_layout.setContentsMargins(0, 0, 0, 0)
        frame_layout.setSpacing(0)

        self.stack = QtWidgets.QStackedWidget()
        self.stack.addWidget(self._build_empty_state())
        self.stack.addWidget(self._build_table())
        self.thumbnail_hover = ThumbnailHover(self.table, self._theme)
        frame_layout.addWidget(self.stack)

        layout.addWidget(self.preview_frame, 1)

    def _build_toolbar(self) -> None:
        self._toolbar_fields = QtWidgets.QWidget(self.toolbar)
        self._toolbar_actions = QtWidgets.QWidget(self.toolbar)
        row = QtWidgets.QHBoxLayout(self._toolbar_fields)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        filter_label = QtWidgets.QLabel("筛选")
        filter_label.setObjectName("FieldLabel")
        self.extension_filter = ExtensionFilterButton(self._theme)
        filter_label.setBuddy(self.extension_filter)
        row.addWidget(filter_label)
        row.addWidget(self.extension_filter)
        self.extension_filter.selection_changed.connect(self.filter_changed)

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
        row.addSpacing(4)
        row.addWidget(sort_label)
        row.addWidget(self.sort_field)
        row.addWidget(self.sort_direction)
        for combo in (self.sort_field, self.sort_direction):
            combo.setProperty("previewFilter", True)
            combo.setFixedHeight(32)

        buttons = QtWidgets.QHBoxLayout(self._toolbar_actions)
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(4)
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
            button.setProperty("ghost", True)
            button.setAccessibleName(button.text())
            button.setToolTip(hint)
            button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            button.setEnabled(False)
            if button is self.move_up_button:
                buttons.addSpacing(4)
            buttons.addWidget(button)
        for button in (self.move_up_button, self.move_down_button):
            button.setText("")
            button.setProperty("iconOnly", True)
            button.setFixedSize(28, 28)
            button.setIconSize(QtCore.QSize(16, 16))
        self.select_all_button.clicked.connect(lambda: self.check_all.emit(True))
        self.clear_all_button.clicked.connect(lambda: self.check_all.emit(False))
        self.move_up_button.clicked.connect(lambda: self.move_requested.emit(-1))
        self.move_down_button.clicked.connect(lambda: self.move_requested.emit(1))
        self._toolbar_layout = QtWidgets.QGridLayout(self.toolbar)
        self._toolbar_layout.setContentsMargins(16, 4, 16, 4)
        self._toolbar_layout.setHorizontalSpacing(8)
        self._toolbar_layout.setVerticalSpacing(8)
        self._toolbar_layout.setColumnStretch(1, 1)
        self._toolbar_layout.addWidget(self._toolbar_fields, 0, 0)
        self._toolbar_layout.addWidget(self._toolbar_actions, 0, 2)

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        super().resizeEvent(event)
        margins = self._toolbar_layout.contentsMargins()
        available = event.size().width() - margins.left() - margins.right()
        needed = (
            self._toolbar_fields.minimumSizeHint().width()
            + self._toolbar_actions.minimumSizeHint().width()
            + 2 * self._toolbar_layout.horizontalSpacing()
        )
        row = 1 if available < needed else 0
        actions = self._toolbar_layout.indexOf(self._toolbar_actions)
        if self._toolbar_layout.getItemPosition(actions)[0] == row:
            return
        self._toolbar_layout.removeWidget(self._toolbar_actions)
        if row:
            self._toolbar_layout.addWidget(self._toolbar_actions, 1, 0, 1, 3, QtCore.Qt.AlignmentFlag.AlignRight)
        else:
            self._toolbar_layout.addWidget(self._toolbar_actions, 0, 2)

    def set_extensions(
        self, extensions: set[str], reset: bool = False, *, extension_changes: dict[str, set[str]] | None = None
    ) -> None:
        self.extension_filter.set_extensions(extensions, reset, extension_changes=extension_changes)

    def selected_extensions(self) -> set[str] | None:
        return self.extension_filter.selected_extensions()

    def _sort_changed(self) -> None:
        self.sort_direction.setEnabled(self.sort_field.currentData() is not None)
        self.sort_changed.emit()

    def use_manual_sort(self) -> None:
        with QtCore.QSignalBlocker(self.sort_field):
            self.sort_field.setCurrentIndex(self.sort_field.findData(None))
        self.sort_direction.setEnabled(False)

    def _build_empty_state(self) -> QtWidgets.QWidget:
        empty = QtWidgets.QWidget()
        center = QtWidgets.QVBoxLayout(empty)
        center.setContentsMargins(32, 24, 32, 24)

        message_area = QtWidgets.QWidget()
        message_area.setFixedSize(460, 188)
        center.addWidget(message_area, 0, QtCore.Qt.AlignmentFlag.AlignCenter)
        layers = QtWidgets.QGridLayout(message_area)
        layers.setContentsMargins(0, 0, 0, 0)

        # Reserve the icon's place in the same layout as the labels, with 6 extra pixels below it.
        self._drop_icon_slot = QtWidgets.QWidget()
        self._drop_icon_slot.setFixedSize(36, 42)
        self._drop_icon_slot.setContentsMargins(0, 0, 0, 6)
        self.drop_zone = FolderDropZone(self._theme, self._drop_icon_slot)
        self.drop_zone.clicked.connect(self.folder_requested)
        layers.addWidget(self.drop_zone, 0, 0)

        # Both empty presentations share the message. Pointer events reach the button when shown.
        message = QtWidgets.QWidget()
        message.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        message_layout = QtWidgets.QVBoxLayout(message)
        message_layout.setContentsMargins(16, 16, 16, 16)
        message_layout.setSpacing(6)
        layers.addWidget(message, 0, 0)

        self.empty_title = QtWidgets.QLabel("将文件或文件夹拖入此处")
        self.empty_title.setObjectName("EmptyStateTitle")
        self.empty_title.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.empty_title.setWordWrap(True)

        self.empty_hint = QtWidgets.QLabel("也可以点击此处选择文件夹")
        self.empty_hint.setObjectName("EmptyStateHint")
        self.empty_hint.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.empty_hint.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.empty_hint.setWordWrap(True)

        message_layout.addStretch(1)
        message_layout.addWidget(self._drop_icon_slot, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        message_layout.addWidget(self.empty_title)
        message_layout.addWidget(self.empty_hint)
        message_layout.addStretch(1)
        return empty

    def _build_table(self) -> QtWidgets.QTableWidget:
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setObjectName("PreviewTable")
        self.table.setHorizontalHeaderLabels(["勾选", "原文件名", "新文件名预览", "状态"])
        self.table.setAlternatingRowColors(True)
        self.table.setTextElideMode(QtCore.Qt.TextElideMode.ElideMiddle)
        self.table.setWordWrap(False)
        self._preview_delegate = PreviewItemDelegate(self._theme, self.table)
        self.table.setItemDelegate(self._preview_delegate)
        self.table.setEditTriggers(
            QtWidgets.QAbstractItemView.EditTrigger.DoubleClicked | QtWidgets.QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.itemSelectionChanged.connect(self._update_actions)

        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QtWidgets.QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 50)
        self.table.setColumnWidth(3, 120)
        self.table.horizontalHeaderItem(0).setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.table.horizontalHeaderItem(2).setToolTip("双击或按 F2 编辑完整文件名（含扩展名）。")
        self.table.horizontalHeaderItem(3).setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        return self.table

    def _on_item_changed(self, item: QtWidgets.QTableWidgetItem) -> None:
        if not self._interaction_enabled:
            return
        if item.column() == 0:
            path = self._last_entries[item.row()].source.path
            self.check_changed.emit(str(path), item.checkState() == QtCore.Qt.CheckState.Checked)
        elif item.column() == 2:
            entry = self._last_entries[item.row()]
            if entry.checked and item.text() != entry.target_name:
                self.name_edited.emit(entry.source, item.text())

    def _build_file_menu(self) -> None:
        self._file_menu, layout = _popup_card(self.table, "PreviewFileMenu", 4, QtCore.QRect)
        self._file_menu_source: SourceFile | None = None
        self._file_menu_buttons = []
        for text, signal in (
            ("用默认应用打开", self.open_requested),
            ("在资源管理器中定位", self.locate_requested),
            ("还原此行手动修改", self.restore_name_requested),
        ):
            button = QtWidgets.QPushButton(text, self._file_menu)
            button.setObjectName("PreviewFileAction")
            button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, action=signal: self._invoke_file_action(action))
            self._file_menu_buttons.append(button)
            layout.addWidget(button)
        layout.setSpacing(0)
        self.table.installEventFilter(self)
        self.table.viewport().installEventFilter(self)
        for key, offset in (("Up", -1), ("Down", 1), ("Return", 0), ("Enter", 0), ("Esc", None)):
            shortcut = QtGui.QShortcut(QtGui.QKeySequence(key), self._file_menu)
            shortcut.setContext(QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda step=offset: self._file_menu_key(step))

    def _file_menu_key(self, step: int | None) -> None:
        if step is None:
            self._file_menu.hide()
            return
        buttons = [button for button in self._file_menu_buttons if button.isEnabled()]
        active = QtWidgets.QApplication.focusWidget()
        if step == 0:
            if active in buttons:
                active.click()
        else:
            row = buttons.index(active) if active in buttons else (-1 if step > 0 else 0)
            buttons[(row + step) % len(buttons)].setFocus(QtCore.Qt.FocusReason.TabFocusReason)

    def _invoke_file_action(self, action: QtCore.SignalInstance) -> None:
        source = self._file_menu_source
        self._file_menu.hide()
        if source is not None:
            action.emit(source)

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if event.type() == QtCore.QEvent.Type.ContextMenu and watched in (self.table, self.table.viewport()):
            if not self._interaction_enabled or self.is_editing():
                return True
            viewport = self.table.viewport()
            if event.reason() == QtGui.QContextMenuEvent.Reason.Keyboard:
                row = self.selected_row()
                position = viewport.mapToGlobal(self.table.visualRect(self.table.model().index(row, 1)).bottomLeft())
            else:
                position = event.globalPos()
                row = self.table.rowAt(viewport.mapFromGlobal(position).y())
            if 0 <= row < len(self._last_entries):
                self.thumbnail_hover.dismiss()
                self.table.selectRow(row)
                self.context_requested.emit(self._last_entries[row].source, position)
            return True
        return super().eventFilter(watched, event)

    def show_file_menu(self, position: QtCore.QPoint, source: SourceFile, *, can_restore: bool) -> None:
        self._file_menu_source = source
        self._file_menu_buttons[-1].setEnabled(can_restore)
        popup = self._file_menu
        popup.ensurePolished()
        popup.adjustSize()
        screen = QtGui.QGuiApplication.screenAt(position) or self.table.screen()
        area = screen.availableGeometry()
        x = max(area.left(), min(position.x(), area.right() + 1 - popup.width()))
        y = max(area.top(), min(position.y(), area.bottom() + 1 - popup.height()))
        popup.move(x, y)
        popup.show()
        self._file_menu_buttons[0].setFocus(QtCore.Qt.FocusReason.PopupFocusReason)

    def is_editing(self) -> bool:
        return self.table.state() == QtWidgets.QAbstractItemView.State.EditingState

    def set_interaction_enabled(self, enabled: bool) -> None:
        self._interaction_enabled = enabled
        if not enabled:
            self._file_menu.hide()
        self.toolbar.setEnabled(enabled)
        self.drop_zone.setEnabled(enabled)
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

    def selected_path(self) -> Path | None:
        row = self.selected_row()
        return self._last_entries[row].source.path if row >= 0 else None

    def original_name(self, source: SourceFile) -> str:
        path = source.path
        return path.relative_to(self._display_root).as_posix() if self._display_root is not None else path.name

    def _update_actions(self) -> None:
        row = self.selected_row()
        self.move_up_button.setEnabled(row > 0)
        self.move_down_button.setEnabled(0 <= row < len(self._last_entries) - 1)
        self.select_all_button.setEnabled(any(not entry.checked for entry in self._last_entries))
        self.clear_all_button.setEnabled(any(entry.checked for entry in self._last_entries))

    def set_drag_active(self, active: bool) -> None:
        self.drop_zone.drag_active = active
        self.drop_zone.update()

    def set_theme(self, theme: ThemePalette) -> None:
        self._theme = theme
        self.extension_filter.set_theme(theme)
        self.thumbnail_hover.set_theme(theme)
        self.drop_zone.theme = theme
        self.drop_zone.update()
        for button, icon in ((self.move_up_button, "up"), (self.move_down_button, "down")):
            button.setIcon(themed_icon(icon, theme.text_secondary, theme.secondary_disabled_text))
        self._preview_delegate.theme = theme
        if self._last_entries:
            self.show_entries(
                self._last_entries, redraw=True, root=self._display_root, validation_message=self._validation_message,
            )

    def _set_summary(self, text: str, state: str = "neutral") -> None:
        self.summary_label.setText(text)
        self.summary_label.setProperty("state", state)
        self.summary_label.style().unpolish(self.summary_label)
        self.summary_label.style().polish(self.summary_label)

    def show_empty(
        self, summary: str, title: str, hint: str, state: str = "neutral", *, show_drop_zone: bool = False,
    ) -> None:
        self._file_menu.hide()
        self.thumbnail_hover.dismiss()
        self._last_entries = []
        self._validation_message = ""
        self.table.setRowCount(0)
        self.empty_title.setText(title)
        self.empty_hint.setText(hint)
        self.drop_zone.setVisible(show_drop_zone)
        self._drop_icon_slot.setVisible(show_drop_zone)
        self._set_summary(summary, state)
        self.stack.setCurrentIndex(0)
        self._update_actions()

    def show_entries(
        self, entries: list[PreviewEntry], *, redraw: bool = False,
        root: Path | None = None, selected_path: Path | None = None, validation_message: str = "",
    ) -> tuple[int, int]:
        self._file_menu.hide()
        self.thumbnail_hover.dismiss()
        previous_row = self.selected_row()
        if selected_path is None:
            selected_path = self.selected_path()
        redraw = redraw or root != self._display_root
        self._display_root = root
        scroll = self.table.verticalScrollBar().value()
        previous_entries = self._last_entries
        self._last_entries = list(entries)
        self._validation_message = validation_message
        selected_row = -1
        self.table.setUpdatesEnabled(False)
        try:
            with QtCore.QSignalBlocker(self.table):
                self.table.clearSelection()
                self.table.setRowCount(len(entries))
                for row_index, entry in enumerate(entries):
                    if redraw or row_index >= len(previous_entries) or entry != previous_entries[row_index]:
                        self._set_row(row_index, entry)
                    if entry.source.path == selected_path:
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
        scope = "共" if self.selected_extensions() is None else "筛选出"
        summary = f"{scope} {len(entries)} 个文件 · 预计修改 {ready_count} 个"
        if issue_count:
            summary += f" · 异常 {issue_count} 个"
            state = "problem"
        else:
            state = "ready" if ready_count else "neutral"

        self._set_summary(validation_message or summary, "problem" if validation_message else state)
        self.stack.setCurrentIndex(1)
        self._update_actions()
        return ready_count, issue_count

    def _set_row(self, row: int, entry: PreviewEntry) -> None:
        checkbox = QtWidgets.QTableWidgetItem()
        checkbox.setFlags(self._checkbox_flags())
        checkbox.setCheckState(QtCore.Qt.CheckState.Checked if entry.checked else QtCore.Qt.CheckState.Unchecked)
        original_name = self.original_name(entry.source)
        old_item = QtWidgets.QTableWidgetItem(original_name)
        old_item.setFlags(self._name_flags())
        if entry.source.path.suffix.lower() in IMAGE_SUFFIXES:
            old_item.setData(QtCore.Qt.ItemDataRole.UserRole, entry.source)
        else:
            old_item.setToolTip(original_name)
        new_item = QtWidgets.QTableWidgetItem(entry.target_name)
        new_item.setFlags(self._name_flags(entry.checked))
        new_item.setToolTip(f"{entry.target_name}\n双击或按 F2 编辑完整文件名（含扩展名）。" if entry.checked else entry.target_name)
        status = entry.status
        if status == UNCHANGED:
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
        ai_failure_only = entry.detail and entry.status == UNCHANGED
        if ai_failure_only:
            status_item.setBackground(QtGui.QColor(self._theme.status_problem_bg))
        status_item.setForeground(QtGui.QColor(self._theme.status_problem_fg if ai_failure_only else foreground))
        for column, item in enumerate((checkbox, old_item, new_item, status_item)):
            self.table.setItem(row, column, item)
