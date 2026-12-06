"""Modular PySide6 widgets for rule controls and preview display."""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from renamer import (
    EXTENSION_MODES,
    EXTENSION_REPLACE,
    FILE_DATE,
    FIND_REPLACE,
    MODES,
    NUMBER,
    PREFIX,
    SUFFIX,
    RenameOptions,
)
from ui_theme import ThemePalette


class ModernComboBox(QtWidgets.QComboBox):
    """Draw the dropdown chevron over the themed combo box."""

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        super().paintEvent(event)
        option = QtWidgets.QStyleOptionComboBox()
        self.initStyleOption(option)
        arrow = self.style().subControlRect(
            QtWidgets.QStyle.ComplexControl.CC_ComboBox,
            option,
            QtWidgets.QStyle.SubControl.SC_ComboBoxArrow,
            self,
        )
        center = QtCore.QRectF(arrow).center()
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        pen = QtGui.QPen(option.palette.color(QtGui.QPalette.ColorRole.ButtonText), 1.5)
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
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setSpacing(8)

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
        self.stack.addWidget(self._build_date_page())

        controls_row = QtWidgets.QHBoxLayout()
        controls_row.setSpacing(14)
        spacer = QtWidgets.QWidget()
        spacer.setFixedWidth(72)
        controls_row.addWidget(spacer)
        controls_row.addWidget(self.stack, 1)
        layout.addLayout(controls_row)

        layout.addLayout(self._build_extension_row())

    def _build_extension_row(self) -> QtWidgets.QHBoxLayout:
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(14)
        label = QtWidgets.QLabel("扩展名")
        label.setObjectName("FieldLabel")
        label.setFixedWidth(72)

        self.extension_mode = ModernComboBox()
        self.extension_mode.addItems(EXTENSION_MODES)
        label.setBuddy(self.extension_mode)
        self.extension_input = QtWidgets.QLineEdit()
        self.extension_input.setAccessibleName("目标扩展名")
        self.extension_input.setPlaceholderText("例如 .jpg")
        self.extension_input.setFixedWidth(116)
        self.extension_input.hide()
        self.extension_input.textChanged.connect(self._emit_changed)
        self.extension_mode.currentTextChanged.connect(self._on_extension_mode_changed)

        self.rule_hint = QtWidgets.QLabel()
        self.rule_hint.setObjectName("MutedText")
        row.addWidget(label)
        row.addWidget(self.extension_mode)
        row.addWidget(self.extension_input)
        row.addWidget(self.rule_hint, 1)
        return row

    def _on_extension_mode_changed(self, mode: str) -> None:
        self.extension_input.setVisible(mode == EXTENSION_REPLACE)
        self.changed.emit()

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

    def _build_date_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)

        source_label = QtWidgets.QLabel("日期来源")
        source_label.setObjectName("FieldLabel")
        self.date_source = ModernComboBox()
        self.date_source.addItem("修改日期", False)
        self.date_source.addItem("创建日期", True)
        source_label.setBuddy(self.date_source)

        position_label = QtWidgets.QLabel("插入位置")
        position_label.setObjectName("FieldLabel")
        self.date_position = ModernComboBox()
        self.date_position.addItem("文件名前", False)
        self.date_position.addItem("文件名后", True)
        position_label.setBuddy(self.date_position)

        self.date_source.currentIndexChanged.connect(self._emit_changed)
        self.date_position.currentIndexChanged.connect(self._emit_changed)
        row.addWidget(source_label)
        row.addWidget(self.date_source)
        row.addSpacing(8)
        row.addWidget(position_label)
        row.addWidget(self.date_position)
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
            self.rule_hint.setText("查找替换只处理文件名部分。")
        elif mode in (PREFIX, SUFFIX):
            self.affix_label.setText(mode)
            self.affix_input.setPlaceholderText(
                "例如 2026_ 或 项目A-" if mode == PREFIX else "例如 _v2 或 _定稿"
            )
            self.stack.setCurrentIndex(1)
            self.rule_hint.setText("在文件名部分添加自定义文字。")
        elif mode == NUMBER:
            self.stack.setCurrentIndex(2)
            self.rule_hint.setText("按预览顺序为勾选的文件连续编号。")
        else:
            self.stack.setCurrentIndex(3)
            self.rule_hint.setText("按本机时区插入日期，例如 2026-12-06。")
        if emit:
            self.changed.emit()

    def set_mode(self, mode: str) -> None:
        if mode in self._mode_buttons:
            self._select_mode(mode)

    def current_mode(self) -> str:
        return self._mode

    def build_options(self) -> RenameOptions:
        return RenameOptions(
            mode=self._mode,
            find=self.find_input.text(),
            replacement=self.replace_input.text(),
            text=self.affix_input.text(),
            start=self.start_input.value(),
            width=self.width_input.value(),
            separator=self.separator_input.text(),
            keep_original=self.keep_original_box.isChecked(),
            case_sensitive=self.case_sensitive_box.isChecked(),
            extension_mode=self.extension_mode.currentText(),
            extension=self.extension_input.text(),
            date_use_created=self.date_source.currentData(),
            date_as_suffix=self.date_position.currentData(),
        )
