"""PySide6 controls for configuring rename rules."""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from ai_config import NAMING_STYLES, STYLE_CUSTOM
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
from ui_theme import ThemePalette, themed_icon


_RULE_ICONS = {
    FIND_REPLACE: "replace",
    PREFIX: "prefix",
    SUFFIX: "suffix",
    NUMBER: "number",
    FILE_DATE: "calendar",
    REMOVE_CHARS: "remove",
    AI_NAME: "sparkle",
}


class RuleFields(QtWidgets.QStackedWidget):
    """Let the visible rule determine how much space its form needs."""

    def sizeHint(self) -> QtCore.QSize:
        return self.currentWidget().sizeHint() if self.currentWidget() else super().sizeHint()

    def minimumSizeHint(self) -> QtCore.QSize:
        return self.currentWidget().minimumSizeHint() if self.currentWidget() else super().minimumSizeHint()


class RulePanel(QtWidgets.QFrame):
    """Rule navigation, parameters, extension options and presets."""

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
        self.setProperty("workspaceRole", "rules")
        self._theme = theme
        self._mode = FIND_REPLACE
        self._mode_buttons: dict[str, QtWidgets.QPushButton] = {}
        self._build_ui(preset_store if preset_store is not None else PresetStore())
        self._select_mode(FIND_REPLACE, emit=False)

    def _build_ui(self, preset_store: PresetStore) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(4)

        title = QtWidgets.QLabel("改名规则")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        self.segment_bar = QtWidgets.QFrame()
        self.segment_bar.setObjectName("SegmentBar")
        segment_layout = QtWidgets.QVBoxLayout(self.segment_bar)
        segment_layout.setContentsMargins(0, 0, 0, 0)
        segment_layout.setSpacing(0)

        self._button_group = QtWidgets.QButtonGroup(self)
        self._button_group.setExclusive(True)
        for mode in MODES:
            button = QtWidgets.QPushButton(mode)
            button.setCheckable(True)
            button.setProperty("segment", True)
            button.setProperty("aiRule", mode == AI_NAME)
            button.setFixedHeight(28)
            button.setIconSize(QtCore.QSize(16, 16))
            button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked, selected=mode: self._select_mode(selected))
            self._button_group.addButton(button)
            self._mode_buttons[mode] = button
            segment_layout.addWidget(button)

        layout.addWidget(self.segment_bar)
        self._add_divider(layout)

        self.stack = RuleFields()
        self.stack.addWidget(self._build_find_replace_page())
        self.stack.addWidget(self._build_affix_page())
        self.stack.addWidget(self._build_number_page())
        self.stack.addWidget(self._build_date_page())
        self.stack.addWidget(self._build_remove_page())
        self.stack.addWidget(self._build_ai_page())
        self.stack.currentChanged.connect(self.stack.updateGeometry)

        layout.addWidget(self.stack)

        self.rule_hint = QtWidgets.QLabel()
        self.rule_hint.setObjectName("MutedText")
        self.rule_hint.setWordWrap(True)
        layout.addWidget(self.rule_hint)

        self._add_divider(layout)
        layout.addLayout(self._build_extension_row())
        self._add_divider(layout)
        self.preset_bar = PresetBar(preset_store, self.build_options, self._theme)
        self.preset_bar.picked.connect(self.set_options)
        layout.addWidget(self.preset_bar)
        layout.addStretch(1)

    @staticmethod
    def _add_divider(layout: QtWidgets.QVBoxLayout) -> None:
        divider = QtWidgets.QFrame()
        divider.setObjectName("RuleDivider")
        divider.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        divider.setFixedHeight(1)
        layout.addSpacing(4)
        layout.addWidget(divider)
        layout.addSpacing(4)

    @staticmethod
    def _form(page: QtWidgets.QWidget | None = None) -> QtWidgets.QFormLayout:
        form = QtWidgets.QFormLayout(page) if page else QtWidgets.QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(4)
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setLabelAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        return form

    def _build_extension_row(self) -> QtWidgets.QFormLayout:
        form = self._form()
        label = QtWidgets.QLabel("扩展名")
        label.setObjectName("FieldLabel")

        self.extension_mode = ModernComboBox()
        self.extension_mode.addItems(EXTENSION_MODES)
        label.setBuddy(self.extension_mode)
        self.extension_input = QtWidgets.QLineEdit()
        self.extension_input.setAccessibleName("目标扩展名")
        self.extension_input.setPlaceholderText("例如 .jpg")
        self.extension_input.hide()
        self.extension_input.textChanged.connect(self._emit_changed)
        self.extension_mode.currentTextChanged.connect(self._on_extension_mode_changed)

        form.addRow(label, self.extension_mode)
        form.addRow(self.extension_input)
        return form

    def _on_extension_mode_changed(self, mode: str) -> None:
        self.extension_input.setVisible(mode == EXTENSION_REPLACE)
        self.changed.emit()

    def _build_find_replace_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        form = self._form(page)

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

        self.use_regex_box = ModernCheckBox("使用正则表达式", self._theme)
        self.use_regex_box.setToolTip("用 $1、$2 或 \\1、\\2 引用捕获组，用 $$ 输入美元符号。")
        self.use_regex_box.toggled.connect(self._emit_changed)

        form.addRow(find_label, self.find_input)
        form.addRow(replace_label, self.replace_input)
        form.addRow(self.case_sensitive_box)
        form.addRow(self.use_regex_box)
        return page

    def _build_affix_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        form = self._form(page)

        self.affix_label = QtWidgets.QLabel("添加前缀")
        self.affix_label.setObjectName("FieldLabel")
        self.affix_input = QtWidgets.QLineEdit()
        self.affix_input.setPlaceholderText("输入要添加的文本")
        self.affix_input.textChanged.connect(self._emit_changed)

        form.addRow(self.affix_label, self.affix_input)
        return page

    def _build_number_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        form = self._form(page)

        start_label = QtWidgets.QLabel("起始序号")
        start_label.setObjectName("FieldLabel")
        self.start_input = ModernNumberStepper(0, 999999, 1)
        start_label.setBuddy(self.start_input.spin)
        self.start_input.valueChanged.connect(self._emit_changed)

        width_label = QtWidgets.QLabel("最少位数")
        width_label.setObjectName("FieldLabel")
        self.width_input = ModernNumberStepper(1, 12, 3)
        width_label.setBuddy(self.width_input.spin)
        self.width_input.valueChanged.connect(self._emit_changed)

        separator_label = QtWidgets.QLabel("分隔符")
        separator_label.setObjectName("FieldLabel")
        self.separator_input = QtWidgets.QLineEdit("_")
        self.separator_input.setPlaceholderText("可留空")
        self.separator_input.textChanged.connect(self._emit_changed)

        self.keep_original_box = ModernCheckBox("保留原文件名", self._theme)
        self.keep_original_box.setChecked(True)
        self.keep_original_box.toggled.connect(self._emit_changed)

        form.addRow(start_label, self.start_input)
        form.addRow(width_label, self.width_input)
        form.addRow(separator_label, self.separator_input)
        form.addRow(self.keep_original_box)
        return page

    def _build_date_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        form = self._form(page)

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
        self.date_prefer_exif = ModernCheckBox("优先使用拍摄时间（EXIF）", self._theme)
        self.date_prefer_exif.setObjectName("PreferExifDate")
        self.date_prefer_exif.setToolTip("读取 JPEG 或 TIFF 的拍摄日期。读不到时，使用所选的修改日期或创建日期。")
        self.date_prefer_exif.toggled.connect(self._emit_changed)
        form.addRow(source_label, self.date_source)
        form.addRow(position_label, self.date_position)
        form.addRow(self.date_prefer_exif)
        return page

    def _build_remove_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        form = self._form(page)

        self.remove_origin = ModernComboBox()
        self.remove_origin.setAccessibleName("删除方向")
        self.remove_origin.addItem("不按位置", REMOVE_NONE)
        self.remove_origin.addItem("从开头数", REMOVE_FROM_START)
        self.remove_origin.addItem("从末尾数", REMOVE_FROM_END)
        self.remove_start = ModernNumberStepper(1, MAX_NAME_POSITION, 1)
        self.remove_end = ModernNumberStepper(1, MAX_NAME_POSITION, 1)
        self.remove_brackets = ModernCheckBox("移除括号内容", self._theme)
        self.remove_brackets.setToolTip("移除成对括号及其中内容，例如 […]、【…】、(…) 或（…）。")

        form.addRow(self.remove_origin)
        for text, stepper in (("起始位", self.remove_start), ("结束位", self.remove_end)):
            label = QtWidgets.QLabel(text)
            label.setObjectName("FieldLabel")
            label.setBuddy(stepper.spin)
            stepper.spin.setAccessibleName(text)
            stepper.valueChanged.connect(self._emit_changed)
            form.addRow(label, stepper)
        form.addRow(self.remove_brackets)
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
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.ai_style = ModernComboBox()
        self.ai_style.setObjectName("AiStyleCombo")
        for value, label in NAMING_STYLES.items():
            self.ai_style.addItem(label, value)
        style_label = QtWidgets.QLabel("命名风格")
        style_label.setObjectName("FieldLabel")
        style_label.setBuddy(self.ai_style)
        layout.addWidget(style_label)
        layout.addWidget(self.ai_style)

        self.ai_custom_prompt = QtWidgets.QPlainTextEdit()
        self.ai_custom_prompt.setObjectName("AiPrompt")
        self.ai_custom_prompt.setPlaceholderText("例如：用中文简述画面主体")
        self.ai_custom_prompt.setFixedHeight(68)
        self.ai_custom_prompt.setTabChangesFocus(True)
        self.ai_custom_prompt.setWordWrapMode(QtGui.QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.ai_prompt_label = QtWidgets.QLabel("自定义要求")
        self.ai_prompt_label.setObjectName("FieldLabel")
        self.ai_prompt_label.setBuddy(self.ai_custom_prompt)
        layout.addWidget(self.ai_prompt_label)
        layout.addWidget(self.ai_custom_prompt)
        self.ai_style.currentIndexChanged.connect(self._update_ai_style)
        self.ai_custom_prompt.textChanged.connect(self._emit_changed)
        self._update_ai_style()
        layout.addSpacing(4)

        self.ai_settings_button = QtWidgets.QPushButton("AI 设置")
        self.ai_generate_button = QtWidgets.QPushButton("AI 生成建议名称")
        self.ai_retry_button = QtWidgets.QPushButton("重试失败项")
        self.ai_stop_button = QtWidgets.QPushButton("停止")
        for button in (self.ai_settings_button, self.ai_generate_button, self.ai_retry_button, self.ai_stop_button):
            button.setObjectName("SecondaryButton")
            button.setProperty("compact", True)
            button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        layout.addWidget(self.ai_generate_button)
        layout.addWidget(self.ai_retry_button)
        actions = QtWidgets.QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(self.ai_settings_button, 1)
        actions.addWidget(self.ai_stop_button, 1)
        layout.addLayout(actions)
        self.ai_generate_button.setEnabled(False)
        self.set_ai_retry_available(False)
        self.ai_stop_button.setEnabled(False)
        return page

    def _update_ai_style(self) -> None:
        custom = self.ai_style.currentData() == STYLE_CUSTOM
        self.ai_prompt_label.setVisible(custom)
        self.ai_custom_prompt.setVisible(custom)
        self.stack.updateGeometry()
        self.changed.emit()

    def set_ai_naming(self, style: str, custom_prompt: str) -> None:
        with QtCore.QSignalBlocker(self):
            self.ai_style.setCurrentIndex(self.ai_style.findData(style))
            self.ai_custom_prompt.setPlainText(custom_prompt)
        self.changed.emit()

    def set_ai_running(self, running: bool) -> None:
        for control in (
            self.segment_bar, self.extension_mode, self.extension_input, self.preset_bar, self.ai_settings_button,
            self.ai_style, self.ai_custom_prompt,
        ):
            control.setEnabled(not running)
        self.ai_generate_button.setEnabled(False)
        self.set_ai_retry_available(False)
        self.ai_stop_button.setEnabled(running)

    def set_ai_retry_available(self, available: bool) -> None:
        self.ai_retry_button.setEnabled(available)
        self.ai_retry_button.setVisible(available)

    def set_theme(self, theme: ThemePalette) -> None:
        self._theme = theme
        self.preset_bar.set_theme(theme)
        for mode, button in self._mode_buttons.items():
            foreground = theme.input_focus_border if mode == AI_NAME else theme.text_secondary
            button.setIcon(themed_icon(_RULE_ICONS[mode], foreground, theme.secondary_disabled_text))
        self.case_sensitive_box.set_theme(theme)
        self.use_regex_box.set_theme(theme)
        self.keep_original_box.set_theme(theme)
        self.remove_brackets.set_theme(theme)
        self.date_prefer_exif.set_theme(theme)

    def _emit_changed(self, *_args) -> None:
        self.changed.emit()

    def _select_mode(self, mode: str, emit: bool = True) -> None:
        self._mode = mode
        self._mode_buttons[mode].setChecked(True)
        if mode == FIND_REPLACE:
            self.stack.setCurrentIndex(0)
            self.rule_hint.setText("查找替换只处理文件名部分。支持正则表达式和捕获组。")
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
            self.rule_hint.setText("插入日期，例如 2026-12-06。")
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
            return RenameOptions(
                self._mode, ai_style=self.ai_style.currentData(),
                ai_custom_prompt=self.ai_custom_prompt.toPlainText(), **common,
            )
        if self._mode == FIND_REPLACE:
            return RenameOptions(
                self._mode, find=self.find_input.text(), replacement=self.replace_input.text(),
                case_sensitive=self.case_sensitive_box.isChecked(), use_regex=self.use_regex_box.isChecked(), **common,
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
                date_as_suffix=self.date_position.currentData(),
                date_prefer_exif=self.date_prefer_exif.isChecked(), **common,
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
            if options.mode == AI_NAME:
                self.set_ai_naming(options.ai_style, options.ai_custom_prompt)
            elif options.mode == FIND_REPLACE:
                self.find_input.setText(options.find)
                self.replace_input.setText(options.replacement)
                self.case_sensitive_box.setChecked(options.case_sensitive)
                self.use_regex_box.setChecked(options.use_regex)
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
                self.date_prefer_exif.setChecked(options.date_prefer_exif)
            elif options.mode == REMOVE_CHARS:
                self.remove_origin.setCurrentIndex(self.remove_origin.findData(options.remove_origin))
                self.remove_start.setValue(options.remove_start)
                self.remove_end.setValue(options.remove_end)
                self.remove_brackets.setChecked(options.remove_brackets)
        self.changed.emit()
