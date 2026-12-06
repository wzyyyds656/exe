"""PySide6 controls for configuring rename rules."""

from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from presets import PresetStore
from renamer import (
    AI_NAME,
    EXTENSION_MODES,
    EXTENSION_REPLACE,
    FILE_DATE,
    FIND_REPLACE,
    MAX_NAME_POSITION,
    MODES,
    NUMBER,
    PREFIX,
    REMOVE_CHARS,
    REMOVE_FROM_END,
    REMOVE_FROM_START,
    REMOVE_NONE,
    SUFFIX,
    RenameOptions,
)
from ui_controls import ModernCheckBox, ModernComboBox, ModernNumberStepper
from ui_presets import PresetBar
from ui_theme import ThemePalette


class RulePanel(QtWidgets.QFrame):
    """Segmented mode selector and mode-specific rename rule inputs."""

    changed = QtCore.Signal()

    def __init__(
        self,
        theme: ThemePalette,
        parent: QtWidgets.QWidget | None = None,
        *,
        preset_store: PresetStore | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._theme = theme
        self._mode = FIND_REPLACE
        self._mode_buttons: dict[str, QtWidgets.QPushButton] = {}
        self._build_ui(preset_store if preset_store is not None else PresetStore())
        self._select_mode(FIND_REPLACE, emit=False)

    def _build_ui(self, preset_store: PresetStore) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setSpacing(8)

        top_row = QtWidgets.QHBoxLayout()
        top_row.setSpacing(14)

        title = QtWidgets.QLabel("改名规则")
        title.setObjectName("SectionTitle")
        title.setFixedWidth(72)
        top_row.addWidget(title)

        self.segment_bar = QtWidgets.QFrame()
        self.segment_bar.setObjectName("SegmentBar")
        segment_layout = QtWidgets.QHBoxLayout(self.segment_bar)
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

        top_row.addWidget(self.segment_bar)
        top_row.addStretch(1)
        layout.addLayout(top_row)

        self.stack = QtWidgets.QStackedWidget()
        self.stack.addWidget(self._build_find_replace_page())
        self.stack.addWidget(self._build_affix_page())
        self.stack.addWidget(self._build_number_page())
        self.stack.addWidget(self._build_date_page())
        self.stack.addWidget(self._build_remove_page())
        self.stack.addWidget(self._build_ai_page())

        controls_row = QtWidgets.QHBoxLayout()
        controls_row.setSpacing(14)
        spacer = QtWidgets.QWidget()
        spacer.setFixedWidth(72)
        controls_row.addWidget(spacer)
        controls_row.addWidget(self.stack, 1)
        layout.addLayout(controls_row)

        layout.addLayout(self._build_extension_row())
        self.preset_bar = PresetBar(preset_store, self.build_options)
        self.preset_bar.picked.connect(self.set_options)
        layout.addWidget(self.preset_bar)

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

    def _build_remove_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)

        self.remove_origin = ModernComboBox()
        self.remove_origin.setAccessibleName("删除方向")
        self.remove_origin.addItem("不按位置", REMOVE_NONE)
        self.remove_origin.addItem("从开头数", REMOVE_FROM_START)
        self.remove_origin.addItem("从末尾数", REMOVE_FROM_END)
        self.remove_start = ModernNumberStepper(1, MAX_NAME_POSITION, 1)
        self.remove_end = ModernNumberStepper(1, MAX_NAME_POSITION, 1)
        self.remove_brackets = ModernCheckBox("移除括号内容", self._theme)
        self.remove_brackets.setToolTip("移除成对括号及其中内容，例如 […]、【…】、(…) 或（…）。")

        row.addWidget(self.remove_origin)
        for text, stepper in (("起始位", self.remove_start), ("结束位", self.remove_end)):
            label = QtWidgets.QLabel(text)
            label.setObjectName("FieldLabel")
            label.setBuddy(stepper.spin)
            stepper.spin.setAccessibleName(text)
            stepper.setFixedWidth(102)
            stepper.valueChanged.connect(self._emit_changed)
            row.addWidget(label)
            row.addWidget(stepper)
        row.addSpacing(6)
        row.addWidget(self.remove_brackets)
        row.addStretch(1)
        self.remove_origin.currentIndexChanged.connect(self._update_remove_positions)
        self.remove_brackets.toggled.connect(self._emit_changed)
        self._update_remove_positions()
        return page

    def _update_remove_positions(self) -> None:
        enabled = self.remove_origin.currentData() != REMOVE_NONE
        self.remove_start.setEnabled(enabled)
        self.remove_end.setEnabled(enabled)
        self._emit_changed()

    def _build_ai_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)

        self.ai_settings_button = QtWidgets.QPushButton("AI 设置")
        self.ai_generate_button = QtWidgets.QPushButton("AI 生成建议名称")
        self.ai_stop_button = QtWidgets.QPushButton("停止")
        for button in (self.ai_settings_button, self.ai_generate_button, self.ai_stop_button):
            button.setObjectName("SecondaryButton")
            button.setProperty("compact", True)
            button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            row.addWidget(button)
        self.ai_generate_button.setEnabled(False)
        self.ai_stop_button.setEnabled(False)
        row.addStretch(1)
        return page

    def set_ai_running(self, running: bool) -> None:
        for control in (
            self.segment_bar, self.extension_mode, self.extension_input, self.preset_bar, self.ai_settings_button,
        ):
            control.setEnabled(not running)
        self.ai_generate_button.setEnabled(False)
        self.ai_stop_button.setEnabled(running)

    def set_theme(self, theme: ThemePalette) -> None:
        self._theme = theme
        self.case_sensitive_box.set_theme(theme)
        self.keep_original_box.set_theme(theme)
        self.remove_brackets.set_theme(theme)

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
        elif mode == FILE_DATE:
            self.stack.setCurrentIndex(3)
            self.rule_hint.setText("按本机时区插入日期，例如 2026-12-06。")
        elif mode == REMOVE_CHARS:
            self.stack.setCurrentIndex(4)
            self.rule_hint.setText("位置从 1 起算，包含起始位和结束位。")
        elif mode == AI_NAME:
            self.stack.setCurrentIndex(5)
            self.rule_hint.setText("处理已勾选的图片、PDF、DOCX 和文本文件。")
        if emit:
            self.changed.emit()

    def set_mode(self, mode: str) -> None:
        if mode in self._mode_buttons:
            self._select_mode(mode)

    def current_mode(self) -> str:
        return self._mode

    def build_options(self) -> RenameOptions:
        extension_mode = self.extension_mode.currentText()
        common = {
            "extension_mode": extension_mode,
            "extension": self.extension_input.text() if extension_mode == EXTENSION_REPLACE else "",
        }
        if self._mode == AI_NAME:
            return RenameOptions(self._mode, **common)
        if self._mode == FIND_REPLACE:
            return RenameOptions(
                self._mode, find=self.find_input.text(), replacement=self.replace_input.text(),
                case_sensitive=self.case_sensitive_box.isChecked(), **common,
            )
        if self._mode in (PREFIX, SUFFIX):
            return RenameOptions(self._mode, text=self.affix_input.text(), **common)
        if self._mode == NUMBER:
            return RenameOptions(
                self._mode, start=self.start_input.value(), width=self.width_input.value(),
                separator=self.separator_input.text(), keep_original=self.keep_original_box.isChecked(), **common,
            )
        if self._mode == FILE_DATE:
            return RenameOptions(
                self._mode, date_use_created=self.date_source.currentData(),
                date_as_suffix=self.date_position.currentData(), **common,
            )
        return RenameOptions(
            self._mode, remove_origin=self.remove_origin.currentData(), remove_start=self.remove_start.value(),
            remove_end=self.remove_end.value(), remove_brackets=self.remove_brackets.isChecked(), **common,
        )

    def set_options(self, options: RenameOptions) -> None:
        with QtCore.QSignalBlocker(self):
            self._select_mode(options.mode, emit=False)
            self.extension_mode.setCurrentText(options.extension_mode)
            self.extension_input.setText(options.extension)
            if options.mode == FIND_REPLACE:
                self.find_input.setText(options.find)
                self.replace_input.setText(options.replacement)
                self.case_sensitive_box.setChecked(options.case_sensitive)
            elif options.mode in (PREFIX, SUFFIX):
                self.affix_input.setText(options.text)
            elif options.mode == NUMBER:
                self.start_input.setValue(options.start)
                self.width_input.setValue(options.width)
                self.separator_input.setText(options.separator)
                self.keep_original_box.setChecked(options.keep_original)
            elif options.mode == FILE_DATE:
                self.date_source.setCurrentIndex(self.date_source.findData(options.date_use_created))
                self.date_position.setCurrentIndex(self.date_position.findData(options.date_as_suffix))
            elif options.mode == REMOVE_CHARS:
                self.remove_origin.setCurrentIndex(self.remove_origin.findData(options.remove_origin))
                self.remove_start.setValue(options.remove_start)
                self.remove_end.setValue(options.remove_end)
                self.remove_brackets.setChecked(options.remove_brackets)
        self.changed.emit()
