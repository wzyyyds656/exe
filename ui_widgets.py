"""Modular PySide6 widgets for rule controls and preview display."""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from renamer import (
    FIND_REPLACE,
    MODES,
    NUMBER,
    PREFIX,
    READY,
    SUFFIX,
    UNCHANGED,
    PreviewEntry,
    RenameOptions,
)
from ui_theme import ThemePalette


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
        return QtCore.QSize(26 + text_width, max(24, metrics.height() + 6))

    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)

        box_size = 18
        box_y = (self.height() - box_size) / 2.0
        box_rect = QtCore.QRectF(1.0, box_y, box_size, box_size)

        if self.isChecked():
            fill = QtGui.QColor(self._theme.primary_hover if self._hovered else self._theme.primary_bg)
            border = fill
        else:
            fill = QtGui.QColor(self._theme.checkbox_bg)
            border = QtGui.QColor(self._theme.primary_bg if self._hovered else self._theme.checkbox_border)

        painter.setPen(QtGui.QPen(border, 1.5))
        painter.setBrush(fill)
        painter.drawRoundedRect(box_rect, 4.5, 4.5)

        if self.isChecked():
            check_pen = QtGui.QPen(QtGui.QColor("#ffffff"), 2.0)
            check_pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
            check_pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
            painter.setPen(check_pen)
            path = QtGui.QPainterPath()
            path.moveTo(box_rect.left() + 4.3, box_rect.top() + 9.2)
            path.lineTo(box_rect.left() + 7.6, box_rect.top() + 12.6)
            path.lineTo(box_rect.left() + 13.7, box_rect.top() + 5.7)
            painter.drawPath(path)

        text_rect = QtCore.QRectF(box_size + 9.0, 0.0, self.width() - box_size - 9.0, float(self.height()))
        painter.setPen(QtGui.QColor(self._theme.text_primary))
        painter.setFont(self.font())
        painter.drawText(
            text_rect,
            int(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter),
            self.text(),
        )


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
        self.setFixedHeight(34)

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(3, 2, 3, 2)
        layout.setSpacing(2)

        self.minus_button = QtWidgets.QToolButton()
        self.minus_button.setObjectName("StepperButton")
        self.minus_button.setText("−")
        self.minus_button.setFixedSize(26, 26)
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
        self.plus_button.setFixedSize(26, 26)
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


class RulePanel(QtWidgets.QFrame):
    """Segmented mode selector and mode-specific rename rule inputs."""

    changed = QtCore.Signal()

    def __init__(self, theme: ThemePalette, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._theme = theme
        self._mode = FIND_REPLACE
        self._mode_buttons: dict[str, QtWidgets.QPushButton] = {}
        self._build_ui()
        self._select_mode(FIND_REPLACE, emit=False)

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(12)

        top_row = QtWidgets.QHBoxLayout()
        top_row.setSpacing(14)

        title = QtWidgets.QLabel("改名规则")
        title.setObjectName("SectionTitle")
        title.setFixedWidth(72)
        top_row.addWidget(title)

        segment_bar = QtWidgets.QFrame()
        segment_bar.setObjectName("SegmentBar")
        segment_layout = QtWidgets.QHBoxLayout(segment_bar)
        segment_layout.setContentsMargins(3, 3, 3, 3)
        segment_layout.setSpacing(4)

        self._button_group = QtWidgets.QButtonGroup(self)
        self._button_group.setExclusive(True)
        for mode in MODES:
            button = QtWidgets.QPushButton(mode)
            button.setCheckable(True)
            button.setProperty("segment", True)
            button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked, selected=mode: self._select_mode(selected))
            self._button_group.addButton(button)
            self._mode_buttons[mode] = button
            segment_layout.addWidget(button)

        top_row.addWidget(segment_bar)
        top_row.addStretch(1)
        layout.addLayout(top_row)

        self.stack = QtWidgets.QStackedWidget()
        self.stack.addWidget(self._build_find_replace_page())
        self.stack.addWidget(self._build_affix_page())
        self.stack.addWidget(self._build_number_page())

        controls_row = QtWidgets.QHBoxLayout()
        controls_row.setSpacing(14)
        spacer = QtWidgets.QWidget()
        spacer.setFixedWidth(72)
        controls_row.addWidget(spacer)
        controls_row.addWidget(self.stack, 1)
        layout.addLayout(controls_row)

        hint_row = QtWidgets.QHBoxLayout()
        hint_row.setSpacing(14)
        hint_spacer = QtWidgets.QWidget()
        hint_spacer.setFixedWidth(72)
        hint_row.addWidget(hint_spacer)
        self.rule_hint = QtWidgets.QLabel()
        self.rule_hint.setObjectName("MutedText")
        hint_row.addWidget(self.rule_hint, 1)
        layout.addLayout(hint_row)

    def _build_find_replace_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)

        find_label = QtWidgets.QLabel("查找")
        find_label.setObjectName("FieldLabel")
        self.find_input = QtWidgets.QLineEdit()
        self.find_input.setPlaceholderText("输入要查找的文本")
        self.find_input.textChanged.connect(self._emit_changed)

        replace_label = QtWidgets.QLabel("替换为")
        replace_label.setObjectName("FieldLabel")
        self.replace_input = QtWidgets.QLineEdit()
        self.replace_input.setPlaceholderText("留空表示删除匹配文本")
        self.replace_input.textChanged.connect(self._emit_changed)

        self.case_sensitive_box = ModernCheckBox("区分大小写", self._theme)
        self.case_sensitive_box.setChecked(True)
        self.case_sensitive_box.toggled.connect(self._emit_changed)

        row.addWidget(find_label)
        row.addWidget(self.find_input, 1)
        row.addSpacing(8)
        row.addWidget(replace_label)
        row.addWidget(self.replace_input, 1)
        row.addSpacing(12)
        row.addWidget(self.case_sensitive_box)
        return page

    def _build_affix_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)

        self.affix_label = QtWidgets.QLabel("添加前缀")
        self.affix_label.setObjectName("FieldLabel")
        self.affix_input = QtWidgets.QLineEdit()
        self.affix_input.setPlaceholderText("输入要添加的文本")
        self.affix_input.textChanged.connect(self._emit_changed)

        row.addWidget(self.affix_label)
        row.addWidget(self.affix_input, 1)
        row.addStretch(1)
        return page

    def _build_number_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)

        start_label = QtWidgets.QLabel("起始序号")
        start_label.setObjectName("FieldLabel")
        self.start_input = ModernNumberStepper(0, 999999, 1)
        self.start_input.setFixedWidth(122)
        self.start_input.valueChanged.connect(self._emit_changed)

        width_label = QtWidgets.QLabel("最少位数")
        width_label.setObjectName("FieldLabel")
        self.width_input = ModernNumberStepper(1, 12, 3)
        self.width_input.setFixedWidth(108)
        self.width_input.valueChanged.connect(self._emit_changed)

        separator_label = QtWidgets.QLabel("分隔符")
        separator_label.setObjectName("FieldLabel")
        self.separator_input = QtWidgets.QLineEdit("_")
        self.separator_input.setFixedWidth(84)
        self.separator_input.setPlaceholderText("可留空")
        self.separator_input.textChanged.connect(self._emit_changed)

        self.keep_original_box = ModernCheckBox("保留原文件名", self._theme)
        self.keep_original_box.setChecked(True)
        self.keep_original_box.toggled.connect(self._emit_changed)

        row.addWidget(start_label)
        row.addWidget(self.start_input)
        row.addSpacing(8)
        row.addWidget(width_label)
        row.addWidget(self.width_input)
        row.addSpacing(8)
        row.addWidget(separator_label)
        row.addWidget(self.separator_input)
        row.addSpacing(12)
        row.addWidget(self.keep_original_box)
        row.addStretch(1)
        return page

    def set_theme(self, theme: ThemePalette) -> None:
        self._theme = theme
        self.case_sensitive_box.set_theme(theme)
        self.keep_original_box.set_theme(theme)

    def _emit_changed(self, *_args) -> None:
        self.changed.emit()

    def _select_mode(self, mode: str, emit: bool = True) -> None:
        self._mode = mode
        self._mode_buttons[mode].setChecked(True)
        if mode == FIND_REPLACE:
            self.stack.setCurrentIndex(0)
            self.rule_hint.setText("查找和替换只处理扩展名前的文件名部分。")
        elif mode in (PREFIX, SUFFIX):
            self.affix_label.setText(mode)
            self.affix_input.setPlaceholderText(
                "例如 2026_ 或 项目A-" if mode == PREFIX else "例如 _v2 或 _定稿"
            )
            self.stack.setCurrentIndex(1)
            self.rule_hint.setText("规则作用于文件名部分，原扩展名保持不变。")
        else:
            self.stack.setCurrentIndex(2)
            self.rule_hint.setText("按文件名排序编号，支持前置编号或仅保留序号。")
        if emit:
            self.changed.emit()

    def set_mode(self, mode: str) -> None:
        if mode in self._mode_buttons:
            self._select_mode(mode)

    def current_mode(self) -> str:
        return self._mode

    def build_options(self) -> RenameOptions:
        if self._mode == FIND_REPLACE:
            return RenameOptions(
                mode=FIND_REPLACE,
                find=self.find_input.text(),
                replacement=self.replace_input.text(),
                case_sensitive=self.case_sensitive_box.isChecked(),
            )
        if self._mode in (PREFIX, SUFFIX):
            return RenameOptions(
                mode=self._mode,
                text=self.affix_input.text(),
            )
        return RenameOptions(
            mode=NUMBER,
            start=self.start_input.value(),
            width=self.width_input.value(),
            separator=self.separator_input.text(),
            keep_original=self.keep_original_box.isChecked(),
        )


class PreviewPanel(QtWidgets.QFrame):
    """Preview card with summary counts, empty-state guidance, and highlighted table."""

    def __init__(self, theme: ThemePalette, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._theme = theme
        self._last_entries: list[PreviewEntry] = []
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 16)
        layout.setSpacing(10)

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
        self.table = QtWidgets.QTableWidget(0, 3)
        self.table.setObjectName("PreviewTable")
        self.table.setHorizontalHeaderLabels(["原文件名", "新文件名预览", "状态"])
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(36)

        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(2, 118)
        self.table.horizontalHeaderItem(2).setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        return self.table

    def set_drag_active(self, active: bool) -> None:
        self.preview_frame.setProperty("dragActive", active)
        self.preview_frame.style().unpolish(self.preview_frame)
        self.preview_frame.style().polish(self.preview_frame)

    def set_theme(self, theme: ThemePalette) -> None:
        self._theme = theme
        if self._last_entries:
            self.show_entries(self._last_entries)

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

    def show_entries(self, entries: list[PreviewEntry]) -> tuple[int, int]:
        self._last_entries = list(entries)
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(len(entries))
            ready_count = 0
            issue_count = 0
            ready_fg = QtGui.QColor(self._theme.status_ready_fg)
            ready_bg = QtGui.QColor(self._theme.status_ready_bg)
            problem_fg = QtGui.QColor(self._theme.status_problem_fg)
            problem_bg = QtGui.QColor(self._theme.status_problem_bg)
            same_fg = QtGui.QColor(self._theme.status_same_fg)
            primary_fg = QtGui.QColor(self._theme.text_primary)

            bold_font = self.table.font()
            bold_font.setWeight(QtGui.QFont.Weight.DemiBold)

            for row_index, entry in enumerate(entries):
                old_item = QtWidgets.QTableWidgetItem(entry.source.path.name)
                new_item = QtWidgets.QTableWidgetItem(entry.target_name or "（空）")
                status_item = QtWidgets.QTableWidgetItem(entry.status)
                status_item.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

                if entry.status == READY:
                    ready_count += 1
                    old_item.setForeground(primary_fg)
                    new_item.setForeground(ready_fg)
                    new_item.setFont(bold_font)
                    status_item.setForeground(ready_fg)
                    status_item.setBackground(ready_bg)
                    status_item.setFont(bold_font)
                elif entry.status == UNCHANGED:
                    old_item.setForeground(primary_fg)
                    new_item.setForeground(same_fg)
                    status_item.setForeground(same_fg)
                else:
                    issue_count += 1
                    old_item.setForeground(problem_fg)
                    new_item.setForeground(problem_fg)
                    new_item.setFont(bold_font)
                    status_item.setForeground(problem_fg)
                    status_item.setBackground(problem_bg)
                    status_item.setFont(bold_font)

                self.table.setItem(row_index, 0, old_item)
                self.table.setItem(row_index, 1, new_item)
                self.table.setItem(row_index, 2, status_item)
        finally:
            self.table.setUpdatesEnabled(True)

        if issue_count:
            summary = f"共 {len(entries)} 个文件 · 预计修改 {ready_count} 个 · 异常 {issue_count} 个"
            state = "problem"
        elif ready_count:
            summary = f"共 {len(entries)} 个文件 · 预计修改 {ready_count} 个"
            state = "ready"
        else:
            summary = f"共 {len(entries)} 个文件 · 预计修改 0 个"
            state = "neutral"

        self._set_summary(summary, state)
        self.stack.setCurrentIndex(1)
        return ready_count, issue_count
