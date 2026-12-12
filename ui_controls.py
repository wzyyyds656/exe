"""Reusable themed PySide6 input controls."""

from __future__ import annotations

from collections.abc import Callable
from html import escape

from PySide6 import QtCore, QtGui, QtWidgets

from ui_theme import ThemePalette, themed_icon


class _FolderPathEdit(QtWidgets.QLineEdit):
    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        if self.hasFocus() or not self.text():
            super().paintEvent(event)
            return
        option = QtWidgets.QStyleOptionFrame()
        self.initStyleOption(option)
        rect = self.style().subElementRect(QtWidgets.QStyle.SubElement.SE_LineEditContents, option, self)
        rect.adjust(2, 0, -2, 0)
        text = self.fontMetrics().elidedText(self.text(), QtCore.Qt.TextElideMode.ElideMiddle, rect.width())
        with QtWidgets.QStylePainter(self) as painter:
            painter.drawPrimitive(QtWidgets.QStyle.PrimitiveElement.PE_PanelLineEdit, option)
            painter.drawItemText(rect, self.alignment(), self.palette(), self.isEnabled(), text, QtGui.QPalette.ColorRole.Text)


class _DirectoryCompleter(QtWidgets.QCompleter):
    def splitPath(self, path: str) -> list[str]:
        return super().splitPath(QtCore.QDir.toNativeSeparators(path))


class _DirectoryCompletionView(QtWidgets.QListView):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("FolderPathCompletions")
        self.setTextElideMode(QtCore.Qt.TextElideMode.ElideMiddle)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        # QAbstractScrollArea paints its background through the viewport. The card fills the whole popup.
        self._surface = QtWidgets.QFrame(self)
        self._surface.setObjectName("FolderPathCompletionSurface")
        self._surface.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._surface.lower()

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        super().resizeEvent(event)
        self._surface.setGeometry(self.rect())


class FolderPathButton(QtWidgets.QFrame):
    """A path editor with separate draft and loaded paths, browsing and history."""

    clicked = QtCore.Signal()
    path_requested = QtCore.Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("FolderPathCapsule")
        self.setProperty("pathCapsule", True)
        self.setAccessibleName("文件夹路径")
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(176)
        self.setFixedHeight(32)
        self._path = ""
        self._completer: QtWidgets.QCompleter | None = None

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(2)
        self.folder_button = self._browse_control("选择文件夹")
        self.folder_button.setFocusPolicy(QtCore.Qt.FocusPolicy.ClickFocus)
        layout.addWidget(self.folder_button)

        self.line_edit = _FolderPathEdit()
        self.line_edit.setObjectName("FolderPathEdit")
        self.line_edit.setAccessibleName("文件夹路径")
        self.line_edit.setPlaceholderText("输入、粘贴或选择文件夹")
        # The main window handles directory drops over the entire toolbar.
        self.line_edit.setAcceptDrops(False)
        self.line_edit.installEventFilter(self)
        self.line_edit.returnPressed.connect(self._submit_edit)
        self.setFocusProxy(self.line_edit)
        layout.addWidget(self.line_edit, 1)

        self.history = ModernComboBox()
        self.history.setProperty("pathHistory", True)
        self.history.setAccessibleName("最近文件夹")
        self.history.setFixedSize(24, 24)
        self.history.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.history.activated.connect(lambda row: self.path_requested.emit(self.history.itemData(row)))
        layout.addWidget(self.history)
        self.browse_button = self._browse_control("浏览文件夹")
        layout.addWidget(self.browse_button)
        self.setText("")
        self.set_recent_folders([])

    def _browse_control(self, label: str) -> QtWidgets.QPushButton:
        button = QtWidgets.QPushButton()
        button.setProperty("pathAction", True)
        button.setAccessibleName(label)
        button.setToolTip(label)
        button.setFixedSize(24, 24)
        button.setIconSize(QtCore.QSize(16, 16))
        button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(self.clicked)
        return button

    def click(self) -> None:
        self.browse_button.click()

    def text(self) -> str:
        return self._path

    def setText(self, path: str) -> None:
        self._path = path
        self.restore_path()
        self.setAccessibleDescription(path)
        tip = f"<p>{escape(path)}</p>" if path else "输入或粘贴目录路径，也可拖入文件或文件夹"
        self.line_edit.setToolTip(tip)
        self.setToolTip(tip)
        self._set_state("empty", not path)
        self.history.setCurrentIndex(self.history.findData(path))

    def restore_path(self) -> None:
        if self._completer is not None:
            self._completer.popup().hide()
        if self.line_edit.text() != self._path:
            self.line_edit.setText(self._path)

    def set_recent_folders(self, folders: list[str]) -> None:
        with QtCore.QSignalBlocker(self.history):
            self.history.clear()
            for index, path in enumerate(folders):
                self.history.addItem(path, path)
                self.history.setItemData(index, f"<p>{escape(path)}</p>", QtCore.Qt.ItemDataRole.ToolTipRole)
            self.history.setCurrentIndex(self.history.findData(self._path))
        self.history.setEnabled(bool(folders))
        self.history.setToolTip("最近文件夹" if folders else "暂无最近文件夹")

    def set_theme(self, theme: ThemePalette) -> None:
        for button, icon in ((self.folder_button, "folder"), (self.browse_button, "browse")):
            button.setIcon(themed_icon(icon, theme.text_secondary, theme.secondary_disabled_text))

    def set_drag_active(self, active: bool) -> None:
        self._set_state("dragActive", active)

    def _set_state(self, name: str, active: bool) -> None:
        if self.property(name) != active:
            self.setProperty(name, active)
            self.style().unpolish(self)
            self.style().polish(self)
            self.update()

    def _create_completer(self) -> None:
        model = QtWidgets.QFileSystemModel(self)
        model.setOption(QtWidgets.QFileSystemModel.Option.DontUseCustomDirectoryIcons)
        model.setFilter(QtCore.QDir.Filter.AllDirs | QtCore.QDir.Filter.Drives | QtCore.QDir.Filter.NoDotAndDotDot)
        model.setRootPath("")
        completer = _DirectoryCompleter(model, self.line_edit)
        completer.setCaseSensitivity(QtCore.Qt.CaseSensitivity.CaseInsensitive)
        completer.setMaxVisibleItems(8)
        popup = _DirectoryCompletionView()
        completer.setPopup(popup)
        self.line_edit.setCompleter(completer)
        # QCompleter adopts the view as a parentless popup. Restore theme inheritance without changing its type.
        popup.setParent(
            self,
            popup.windowFlags() | QtCore.Qt.WindowType.FramelessWindowHint | QtCore.Qt.WindowType.NoDropShadowWindowHint,
        )
        popup.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        popup.installEventFilter(self)
        self._completer = completer
        # Handle Escape and submission before the completer's default filters.
        self.line_edit.removeEventFilter(self)
        self.line_edit.installEventFilter(self)

    def _submit_edit(self) -> None:
        self.path_requested.emit(self.line_edit.text())

    def _finish_edit(self) -> None:
        if not self.line_edit.hasFocus() and (self._completer is None or not self._completer.popup().isVisible()):
            self.restore_path()

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        popup = self._completer.popup() if self._completer is not None else None
        if watched is self.line_edit:
            if event.type() == QtCore.QEvent.Type.FocusIn:
                self._set_state("pathFocused", True)
                if self.isEnabled() and self._completer is None:
                    self._create_completer()
                if event.reason() != QtCore.Qt.FocusReason.PopupFocusReason:
                    text = self.line_edit.text()
                    QtCore.QTimer.singleShot(0, self.line_edit, lambda: self._select_on_focus(text))
            elif event.type() == QtCore.QEvent.Type.FocusOut:
                self._set_state("pathFocused", False)
                QtCore.QTimer.singleShot(0, self.line_edit, self._finish_edit)
        if (watched is self.line_edit or watched is popup) and event.type() == QtCore.QEvent.Type.KeyPress:
            completion_open = popup is not None and popup.isVisible()
            if event.key() == QtCore.Qt.Key.Key_Escape and (completion_open or self.line_edit.text() != self._path):
                self.restore_path()
                return True
            if event.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter) and completion_open:
                path = popup.currentIndex().data(QtWidgets.QFileSystemModel.Roles.FilePathRole)
                popup.hide()
                self.path_requested.emit(path or self.line_edit.text())
                return True
        return super().eventFilter(watched, event)

    def _select_on_focus(self, text: str) -> None:
        if self.line_edit.hasFocus() and self.line_edit.text() == text:
            self.line_edit.selectAll()

    def changeEvent(self, event: QtCore.QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.EnabledChange and not self.isEnabled():
            self.history.hidePopup()
            self.restore_path()


class ElidingLabel(QtWidgets.QLabel):
    """Keep status text and its tooltip intact while painting one compact line."""

    def __init__(self, text: str = "") -> None:
        super().__init__()
        self.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        self.setText(text)

    def setText(self, text: str) -> None:
        super().setText(text)
        tooltip = "<br>".join(escape(line) for line in text.splitlines())
        self.setToolTip(f"<p>{tooltip}</p>" if text else "")

    def sizeHint(self) -> QtCore.QSize:
        metrics = self.fontMetrics()
        return QtCore.QSize(metrics.horizontalAdvance(self._single_line_text()), metrics.height())

    def minimumSizeHint(self) -> QtCore.QSize:
        return QtCore.QSize(0, self.fontMetrics().height())

    def _single_line_text(self) -> str:
        return " ".join(self.text().splitlines())

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        QtWidgets.QFrame.paintEvent(self, event)
        rect = self.contentsRect()
        text = self.fontMetrics().elidedText(
            self._single_line_text(), QtCore.Qt.TextElideMode.ElideRight, rect.width()
        )
        with QtWidgets.QStylePainter(self) as painter:
            painter.drawItemText(
                rect, int(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter),
                self.palette(), self.isEnabled(), text, self.foregroundRole(),
            )


def paint_checkbox(
    painter: QtGui.QPainter,
    rect: QtCore.QRectF,
    theme: ThemePalette,
    *,
    checked: bool,
    enabled: bool,
    hovered: bool,
    pressed: bool = False,
) -> None:
    if not enabled:
        fill = theme.primary_disabled_bg if checked else theme.secondary_disabled_bg
        border = theme.primary_disabled_border
    elif checked:
        fill = theme.input_focus_border
        if pressed:
            fill = theme.primary_pressed
        elif hovered:
            fill = theme.primary_hover
        border = fill
    else:
        fill = theme.checkbox_bg
        border = theme.input_focus_border if hovered else theme.checkbox_border

    painter.save()
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setPen(QtGui.QPen(QtGui.QColor(border), 1))
    painter.setBrush(QtGui.QColor(fill))
    painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)

    if checked:
        color = theme.primary_text if enabled else theme.primary_disabled_text
        pen = QtGui.QPen(QtGui.QColor(color), 1.7)
        pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        x, y, size = rect.x(), rect.y(), rect.width()
        tick = QtGui.QPainterPath()
        tick.moveTo(x + size * 0.26, y + size * 0.5)
        tick.lineTo(x + size * 0.43, y + size * 0.66)
        tick.lineTo(x + size * 0.75, y + size * 0.35)
        painter.drawPath(tick)
    painter.restore()


class _DropdownPopup(QtWidgets.QWidget):
    """Close on a second trigger press and consume any Qt replay of that press."""

    def __init__(self, owner: QtWidgets.QWidget, trigger_rect: Callable[[], QtCore.QRect]) -> None:
        super().__init__(
            owner,
            QtCore.Qt.WindowType.Popup | QtCore.Qt.WindowType.FramelessWindowHint
            | QtCore.Qt.WindowType.NoDropShadowWindowHint,
        )
        self._trigger_rect = trigger_rect
        self._closing_press: tuple[int, QtCore.QPoint] | None = None
        self.installEventFilter(self)
        owner.installEventFilter(self)

    def anchored_geometry(self, width: int, height: int, *, overflow_width: int = 0) -> QtCore.QRect:
        anchor = self.parentWidget()
        available = anchor.screen().availableGeometry()
        origin = anchor.mapToGlobal(QtCore.QPoint())
        below = origin.y() + anchor.height() + 4
        above = origin.y() - 4
        room_below = max(0, available.bottom() + 1 - below)
        room_above = max(0, above - available.top())
        use_below = height <= room_below or room_below >= room_above
        fitted_height = min(height, room_below if use_below else room_above)
        if fitted_height < height:
            width += overflow_width
        width = min(available.width(), max(anchor.width(), width))
        x = max(available.left(), min(origin.x(), available.right() + 1 - width))
        return QtCore.QRect(x, below if use_below else above - fitted_height, width, fitted_height)

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if event.type() not in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonDblClick):
            return False
        owner = self.parentWidget()
        position = event.globalPosition().toPoint()
        if event.button() != QtCore.Qt.MouseButton.LeftButton or not self._trigger_rect().contains(
            owner.mapFromGlobal(position)
        ):
            return False
        press = (event.timestamp(), position)
        if watched is self:
            if not self.isVisible() or self.rect().contains(self.mapFromGlobal(position)):
                return False
            self._closing_press = press
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_NoMouseReplay)
            self.hide()
            return True

        # Qt can already have queued a copy of the press before the popup hides.
        replayed = press == self._closing_press
        self._closing_press = None
        if self.isVisible():
            self.hide()
            return True
        return replayed

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        self._closing_press = None
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_NoMouseReplay, False)
        super().showEvent(event)


def _popup_card(
    owner: QtWidgets.QWidget, name: str, padding: int, trigger_rect: Callable[[], QtCore.QRect],
) -> tuple[_DropdownPopup, QtWidgets.QVBoxLayout]:
    popup = _DropdownPopup(owner, trigger_rect)
    popup.setObjectName(f"{name}Popup")
    popup.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
    outer = QtWidgets.QVBoxLayout(popup)
    outer.setContentsMargins(0, 0, 0, 0)
    surface = QtWidgets.QFrame()
    surface.setObjectName(f"{name}Surface")
    surface.setAttribute(QtCore.Qt.WidgetAttribute.WA_StyledBackground)
    outer.addWidget(surface)
    layout = QtWidgets.QVBoxLayout(surface)
    layout.setContentsMargins(padding, padding, padding, padding)
    return popup, layout


class _ComboOptionDelegate(QtWidgets.QStyledItemDelegate):
    def __init__(self, view: QtWidgets.QAbstractItemView, combo: ModernComboBox) -> None:
        super().__init__(view)
        self._combo = combo

    def sizeHint(self, option: QtWidgets.QStyleOptionViewItem, index: QtCore.QModelIndex) -> QtCore.QSize:
        if self._is_separator(index):
            return QtCore.QSize(1, 8)
        size = super().sizeHint(option, index)
        return QtCore.QSize(size.width() + 32, max(28, size.height() + 8))

    def paint(self, painter: QtGui.QPainter, option: QtWidgets.QStyleOptionViewItem, index: QtCore.QModelIndex) -> None:
        cell = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(cell, index)
        roles = QtGui.QPalette.ColorRole
        flags = QtWidgets.QStyle.StateFlag
        rect = QtCore.QRectF(cell.rect).adjusted(0, 1, 0, -1)
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        if self._is_separator(index):
            painter.setPen(cell.palette.color(roles.Mid))
            painter.drawLine(QtCore.QLineF(rect.left() + 8, rect.center().y(), rect.right() - 8, rect.center().y()))
        else:
            chosen = index.row() == self._combo.currentIndex() and index.parent() == self._combo.rootModelIndex()
            highlighted = bool(cell.state & flags.State_Selected)
            if chosen or highlighted:
                painter.setPen(QtCore.Qt.PenStyle.NoPen)
                painter.setBrush(cell.palette.color(roles.Highlight if chosen else roles.AlternateBase))
                painter.drawRoundedRect(rect, 6, 6)
            cell.state &= ~(flags.State_HasFocus | flags.State_Selected | flags.State_MouseOver)
            cell.rect.adjust(8, 0, -24, 0)
            cell.widget.style().drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, cell, painter, cell.widget)
            if chosen:
                pen = QtGui.QPen(cell.palette.color(roles.Text), 1.5)
                pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                x, y = rect.right() - 14, rect.center().y()
                tick = QtGui.QPainterPath(QtCore.QPointF(x - 4, y))
                tick.lineTo(x - 1, y + 3)
                tick.lineTo(x + 5, y - 3)
                painter.drawPath(tick)
        painter.restore()

    @staticmethod
    def _is_separator(index: QtCore.QModelIndex) -> bool:
        return index.data(QtCore.Qt.ItemDataRole.AccessibleDescriptionRole) == "separator"


class ModernComboBox(QtWidgets.QComboBox):
    """A Qt combo box with a themed popup backed by its existing item model."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self._popup, self._popup_layout = _popup_card(self, "ComboBox", 5, self._popup_trigger_rect)
        self._popup.installEventFilter(self)
        self._view: QtWidgets.QAbstractItemView | None = None

    def view(self) -> QtWidgets.QAbstractItemView:
        if self._view is None:
            view = QtWidgets.QListView()
            view.setItemDelegate(_ComboOptionDelegate(view, self))
            self.setView(view)
        return self._view

    def setView(self, view: QtWidgets.QAbstractItemView) -> None:
        if view is self._view:
            return
        if self._view is not None:
            self.hidePopup()
            self._popup_layout.removeWidget(self._view)
            self._view.hide()
            self._view.deleteLater()
        self._view = view
        view.setObjectName("ComboBoxOptions")
        view.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        view.setMouseTracking(True)
        view.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        view.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
        view.setTextElideMode(QtCore.Qt.TextElideMode.ElideRight)
        view.setAccessibleName(self.accessibleName() or "下拉选项")
        view.installEventFilter(self)
        view.entered.connect(self._highlight_option)
        view.clicked.connect(self._choose_option)
        self._popup_layout.addWidget(view)
        self._bind_popup_model()

    def itemDelegate(self) -> QtWidgets.QAbstractItemDelegate:
        return self.view().itemDelegate()

    def setItemDelegate(self, delegate: QtWidgets.QAbstractItemDelegate) -> None:
        self.view().setItemDelegate(delegate)

    def setModel(self, model: QtCore.QAbstractItemModel) -> None:
        super().setModel(model)
        self._bind_popup_model()

    def setRootModelIndex(self, index: QtCore.QModelIndex) -> None:
        super().setRootModelIndex(index)
        self._bind_popup_model()

    def setModelColumn(self, column: int) -> None:
        super().setModelColumn(column)
        self._bind_popup_model()

    def _bind_popup_model(self) -> None:
        view = self._view
        if view is None:
            return
        if view.model() is not self.model():
            view.setModel(self.model())
            view.selectionModel().currentChanged.connect(self._option_highlighted)
        view.setRootIndex(self.rootModelIndex())
        if isinstance(view, QtWidgets.QListView):
            view.setModelColumn(self.modelColumn())

    def showPopup(self) -> None:
        if not self.isEnabled() or not self.count() or self._popup.isVisible():
            return
        view = self.view()
        self._bind_popup_model()
        self._popup.ensurePolished()
        margins = self._popup_layout.contentsMargins()
        rows = min(self.count(), self.maxVisibleItems())
        row_height = sum(max(1, view.sizeHintForRow(row)) for row in range(rows))
        vertical_padding = margins.top() + margins.bottom() + 2
        width = view.sizeHintForColumn(self.modelColumn()) + margins.left() + margins.right() + 2
        scroll_width = view.verticalScrollBar().sizeHint().width()
        if rows < self.count():
            width += scroll_width
            scroll_width = 0
        geometry = self._popup.anchored_geometry(width, row_height + vertical_padding, overflow_width=scroll_width)
        if geometry.height() <= vertical_padding:
            return
        self._popup.setGeometry(geometry)
        index = self.model().index(self.currentIndex(), self.modelColumn(), self.rootModelIndex())
        # Opening the popup starts at the committed choice without emitting a user highlight.
        with QtCore.QSignalBlocker(view.selectionModel()):
            view.setCurrentIndex(index)
        self._popup.show()
        view.scrollTo(index, QtWidgets.QAbstractItemView.ScrollHint.EnsureVisible)
        view.setFocus(QtCore.Qt.FocusReason.PopupFocusReason)
        self.update()

    def hidePopup(self) -> None:
        if self._popup.isVisible():
            self._popup.hide()
        else:
            super().hidePopup()

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if watched is self._popup and event.type() == QtCore.QEvent.Type.Hide:
            super().hidePopup()
            self.update()
        elif watched is self._view and event.type() == QtCore.QEvent.Type.KeyPress and self._popup.isVisible():
            if event.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
                self._choose_option(self._view.currentIndex())
                return True
            if event.key() == QtCore.Qt.Key.Key_Escape:
                self.hidePopup()
                return True
        return super().eventFilter(watched, event)

    def _popup_trigger_rect(self) -> QtCore.QRect:
        if not self.isEditable():
            return self.rect()
        option = QtWidgets.QStyleOptionComboBox()
        self.initStyleOption(option)
        return self.style().subControlRect(
            QtWidgets.QStyle.ComplexControl.CC_ComboBox, option,
            QtWidgets.QStyle.SubControl.SC_ComboBoxArrow, self,
        )

    @staticmethod
    def _selectable(index: QtCore.QModelIndex) -> bool:
        required = QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable
        return index.isValid() and index.flags() & required == required

    def _highlight_option(self, index: QtCore.QModelIndex) -> None:
        if self._selectable(index):
            self.view().setCurrentIndex(index)

    def _option_highlighted(self, index: QtCore.QModelIndex) -> None:
        if self._popup.isVisible() and self._selectable(index):
            self.highlighted.emit(index.row())
            self.textHighlighted.emit(self.itemText(index.row()))

    def _choose_option(self, index: QtCore.QModelIndex) -> None:
        if not self._popup.isVisible() or not self._selectable(index):
            return
        row = index.row()
        text = self.itemText(row)
        self.hidePopup()
        self.setCurrentIndex(row)
        if self.isEditable() and self.currentText() != text:
            self.setEditText(text)
        self.activated.emit(row)
        self.textActivated.emit(text)

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        option = QtWidgets.QStyleOptionComboBox()
        self.initStyleOption(option)
        if self.property("pathHistory"):
            option.currentText = ""
        expanded = self._popup.isVisible()
        if expanded:
            option.state |= QtWidgets.QStyle.StateFlag.State_On
        arrow = self.style().subControlRect(
            QtWidgets.QStyle.ComplexControl.CC_ComboBox,
            option,
            QtWidgets.QStyle.SubControl.SC_ComboBoxArrow,
            self,
        )
        with QtWidgets.QStylePainter(self) as painter:
            painter.drawComplexControl(QtWidgets.QStyle.ComplexControl.CC_ComboBox, option)
            painter.drawControl(QtWidgets.QStyle.ControlElement.CE_ComboBoxLabel, option)
            center = QtCore.QRectF(arrow).center()
            if expanded:
                painter.translate(center)
                painter.rotate(180)
                painter.translate(-center)
            _paint_chevron(painter, center, option.palette.color(QtGui.QPalette.ColorRole.Text))


def _paint_chevron(painter: QtGui.QPainter, center: QtCore.QPointF, color: QtGui.QColor) -> None:
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    pen = QtGui.QPen(color, 1.5)
    pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    path = QtGui.QPainterPath()
    path.moveTo(center.x() - 3.5, center.y() - 1.5)
    path.lineTo(center.x(), center.y() + 2.0)
    path.lineTo(center.x() + 3.5, center.y() - 1.5)
    painter.drawPath(path)


class ModernCheckBox(QtWidgets.QCheckBox):
    """Custom-painted checkbox with crisp rounded box and drawn checkmark."""

    def __init__(self, text: str, theme: ThemePalette, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._theme = theme
        self._hovered = False
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

    def set_theme(self, theme: ThemePalette) -> None:
        self._theme = theme
        self.update()

    def enterEvent(self, event: QtGui.QEnterEvent) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QtCore.QEvent) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def sizeHint(self) -> QtCore.QSize:
        metrics = self.fontMetrics()
        text_width = metrics.horizontalAdvance(self.text())
        return QtCore.QSize(32 + text_width, max(28, metrics.height() + 8))

    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)

        theme = self._theme
        box_size = 16
        box_y = (self.height() - box_size) / 2.0
        box_rect = QtCore.QRectF(4, box_y, box_size, box_size)

        if self.hasFocus():
            focus_rect = QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            painter.setPen(QtGui.QPen(QtGui.QColor(theme.input_focus_border), 1))
            painter.drawRoundedRect(focus_rect, 6, 6)

        paint_checkbox(
            painter, box_rect, theme,
            checked=self.isChecked(), enabled=self.isEnabled(), hovered=self._hovered, pressed=self.isDown(),
        )

        text_rect = QtCore.QRectF(self.rect()).adjusted(28, 0, -4, 0)
        text_color = theme.text_primary if self.isEnabled() else theme.secondary_disabled_text
        painter.setPen(QtGui.QColor(text_color))
        painter.setFont(self.font())
        painter.drawText(
            text_rect,
            int(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter),
            self.fontMetrics().elidedText(self.text(), QtCore.Qt.TextElideMode.ElideRight, int(text_rect.width())),
        )


class _ExtensionCheckBox(ModernCheckBox):
    def hitButton(self, position: QtCore.QPoint) -> bool:
        return self.rect().contains(position)


class ExtensionFilterButton(QtWidgets.QPushButton):
    """An extension picker that keeps its popup open while checkboxes change."""

    selection_changed = QtCore.Signal()

    def __init__(self, theme: ThemePalette) -> None:
        super().__init__("全部文件")
        self._theme = theme
        self._options: dict[str, ModernCheckBox] = {}
        self.setObjectName("ExtensionFilter")
        self.setAccessibleName("按扩展名筛选")
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(192, 32)
        self._popup, layout = _popup_card(self, "ExtensionFilter", 8, self.rect)
        self._popup_layout = layout
        self._popup.installEventFilter(self)
        layout.setSpacing(4)

        actions = self._actions = QtWidgets.QHBoxLayout()
        actions.setSpacing(4)
        self._all_button = QtWidgets.QPushButton("全部文件")
        clear_button = QtWidgets.QPushButton("清空")
        for button in (self._all_button, clear_button):
            button.setProperty("ghost", True)
            button.setFixedHeight(28)
            button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            actions.addWidget(button)
        actions.addStretch()
        self._all_button.clicked.connect(lambda: self.set_selected_extensions(None))
        clear_button.clicked.connect(lambda: self.set_selected_extensions(set()))
        layout.addLayout(actions)

        self._scroll = QtWidgets.QScrollArea()
        self._scroll.setObjectName("ExtensionFilterScroll")
        self._scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.viewport().setObjectName("ExtensionFilterViewport")
        layout.addWidget(self._scroll)
        self.clicked.connect(self._open_popup)

    def selected_extensions(self) -> set[str] | None:
        selected = {extension for extension, box in self._options.items() if box.isChecked()}
        return None if len(selected) == len(self._options) else selected

    def set_selected_extensions(self, selected: set[str] | None) -> None:
        previous = self.selected_extensions()
        for extension, box in self._options.items():
            with QtCore.QSignalBlocker(box):
                box.setChecked(selected is None or extension in selected)
        if previous != self.selected_extensions():
            self._selection_changed()

    def set_extensions(
        self, extensions: set[str], reset: bool = False, *, extension_changes: dict[str, set[str]] | None = None
    ) -> None:
        """Update the choices during a scan. The caller is responsible for refreshing its preview."""
        previous = None if reset else self.selected_extensions()
        selected = extensions if previous is None else previous & extensions
        if previous and extension_changes is not None:
            for extension in previous - extensions:
                if extension in extension_changes:
                    selected.update(extension_changes[extension] & extensions)
        elif previous and not selected:
            selected = extensions
        self._popup.hide()
        self._options.clear()
        rows = QtWidgets.QWidget()
        rows.setObjectName("ExtensionFilterOptions")
        options_layout = QtWidgets.QVBoxLayout(rows)
        options_layout.setContentsMargins(0, 0, 0, 0)
        options_layout.setSpacing(2)
        for extension in sorted(extensions, key=lambda value: (not value, value)):
            label = extension or "无扩展名"
            box = _ExtensionCheckBox(label, self._theme)
            box.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
            box.setChecked(extension in selected)
            box.setToolTip(f"<p>{escape(label)}</p>" if len(label) > 18 else "")
            box.toggled.connect(self._selection_changed)
            self._options[extension] = box
            options_layout.addWidget(box)
        options_layout.addStretch()
        self._scroll.setWidget(rows)
        self.setEnabled(bool(extensions))
        self._update_summary()

    def set_theme(self, theme: ThemePalette) -> None:
        self._theme = theme
        for box in self._options.values():
            box.set_theme(theme)

    def _update_summary(self) -> None:
        selected = self.selected_extensions()
        if selected is None:
            summary = "全部文件"
        elif not selected:
            summary = "未选类型"
        else:
            labels = [box.text() for extension, box in self._options.items() if extension in selected]
            summary = f"仅 {labels[0]}" if len(labels) == 1 else f"已选 {len(labels)} 项 ({', '.join(labels)})"
        self.setText(summary)
        self.setShortcut(QtGui.QKeySequence())
        self.setToolTip(f"<p>{escape(summary)}</p>")
        self.setAccessibleDescription(summary)

    def _selection_changed(self) -> None:
        self._update_summary()
        self.selection_changed.emit()

    def _open_popup(self) -> None:
        if self._popup.isVisible():
            return
        self._popup.ensurePolished()
        row_height = self._scroll.widget().sizeHint().height()
        list_height = min(row_height, 240)
        self._scroll.setFixedHeight(list_height)
        chrome_height = self._popup.sizeHint().height() - list_height
        surface_margins = self._popup_layout.contentsMargins()
        options_width = max((box.sizeHint().width() for box in self._options.values()), default=0)
        scroll_width = self._scroll.verticalScrollBar().sizeHint().width()
        if row_height > list_height:
            options_width += scroll_width
        horizontal_padding = surface_margins.left() + surface_margins.right() + 2
        width = max(self._actions.sizeHint().width(), options_width) + horizontal_padding
        geometry = self._popup.anchored_geometry(
            width, chrome_height + list_height, overflow_width=scroll_width if row_height <= list_height else 0,
        )
        if geometry.height() <= chrome_height:
            return
        self._scroll.setFixedHeight(geometry.height() - chrome_height)
        self._popup.setGeometry(geometry)
        self.setDown(True)
        self._popup.show()
        self._all_button.setFocus(QtCore.Qt.FocusReason.PopupFocusReason)

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if watched is self._popup and event.type() == QtCore.QEvent.Type.Hide:
            self.setDown(False)
        return super().eventFilter(watched, event)

    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:
        option = QtWidgets.QStyleOptionButton()
        self.initStyleOption(option)
        contents = self.style().subElementRect(QtWidgets.QStyle.SubElement.SE_PushButtonContents, option, self)
        option.text = self.fontMetrics().elidedText(
            self.text(), QtCore.Qt.TextElideMode.ElideRight, contents.width()
        ).replace("&", "&&")
        color = self._theme.text_primary if self.isEnabled() else self._theme.secondary_disabled_text
        with QtWidgets.QStylePainter(self) as painter:
            painter.drawControl(QtWidgets.QStyle.ControlElement.CE_PushButton, option)
            _paint_chevron(painter, QtCore.QPointF(self.width() - 11, self.height() / 2), QtGui.QColor(color))


class ModernNumberStepper(QtWidgets.QFrame):
    """Numeric input with crisp minus/plus buttons and keyboard/wheel support."""

    valueChanged = QtCore.Signal(int)

    def __init__(
        self,
        minimum: int,
        maximum: int,
        value: int,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("StepperBox")
        self.setFixedHeight(32)

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(0)

        self.minus_button = QtWidgets.QToolButton()
        self.minus_button.setObjectName("StepperButton")
        self.minus_button.setText("−")
        self.minus_button.setFixedSize(24, 24)
        self.minus_button.setAccessibleName("减少")
        self.minus_button.setAutoRepeat(True)
        self.minus_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.minus_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

        self.spin = QtWidgets.QSpinBox()
        self.spin.setObjectName("StepperSpin")
        self.spin.setButtonSymbols(QtWidgets.QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.spin.setRange(minimum, maximum)
        self.spin.setValue(value)
        self.spin.setFrame(False)
        self.spin.installEventFilter(self)

        self.plus_button = QtWidgets.QToolButton()
        self.plus_button.setObjectName("StepperButton")
        self.plus_button.setText("+")
        self.plus_button.setFixedSize(24, 24)
        self.plus_button.setAccessibleName("增加")
        self.plus_button.setAutoRepeat(True)
        self.plus_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.plus_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

        layout.addWidget(self.minus_button)
        layout.addWidget(self.spin, 1)
        layout.addWidget(self.plus_button)

        self.minus_button.clicked.connect(lambda: self._step(-1))
        self.plus_button.clicked.connect(lambda: self._step(1))
        self.spin.valueChanged.connect(self._on_value_changed)
        self._sync_buttons(value)

    def _step(self, delta: int) -> None:
        if delta < 0:
            self.spin.stepDown()
        else:
            self.spin.stepUp()
        if not self.spin.hasFocus():
            self.spin.lineEdit().deselect()

    def _on_value_changed(self, value: int) -> None:
        self._sync_buttons(value)
        if not self.spin.hasFocus():
            self.spin.lineEdit().deselect()
        self.valueChanged.emit(value)

    def _sync_buttons(self, value: int) -> None:
        self.minus_button.setEnabled(value > self.spin.minimum())
        self.plus_button.setEnabled(value < self.spin.maximum())

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if watched is self.spin:
            if event.type() == QtCore.QEvent.Type.FocusIn:
                self._set_focused(True)
            elif event.type() == QtCore.QEvent.Type.FocusOut:
                self._set_focused(False)
        return super().eventFilter(watched, event)

    def _set_focused(self, focused: bool) -> None:
        self.setProperty("focused", focused)
        self.style().unpolish(self)
        self.style().polish(self)

    def value(self) -> int:
        return self.spin.value()

    def setValue(self, value: int) -> None:
        self.spin.setValue(value)
