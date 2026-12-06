"""Settings dialog for AI image naming."""

from __future__ import annotations

from PySide6 import QtWidgets

from ai_config import DEFAULT_URLS, NAMING_STYLES, OLLAMA_NATIVE, OPENAI_COMPATIBLE, STYLE_CUSTOM
from ai_config import AiConfigStore, AiSettings
from ui_controls import ModernComboBox


class AiSettingsDialog(QtWidgets.QDialog):
    def __init__(
        self, parent: QtWidgets.QWidget, store: AiConfigStore, settings: AiSettings, load_error: str = ""
    ) -> None:
        super().__init__(parent)
        self.setObjectName("AiSettingsDialog")
        self.setWindowTitle("AI 智能命名设置")
        self.setMinimumWidth(560)
        self._store = store
        self.settings = settings

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        note = QtWidgets.QLabel("点击生成时，应用会将缩放后的图片发送到这里配置的服务。")
        note.setObjectName("MutedText")
        note.setWordWrap(True)
        layout.addWidget(note)

        form = QtWidgets.QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(9)
        self.provider = ModernComboBox()
        self.provider.addItem("OpenAI 兼容", OPENAI_COMPATIBLE)
        self.provider.addItem("Ollama 原生", OLLAMA_NATIVE)
        self.provider.setCurrentIndex(self.provider.findData(settings.provider))
        self.base_url = QtWidgets.QLineEdit(settings.base_url)
        self.base_url.setPlaceholderText(DEFAULT_URLS[settings.provider])
        self.api_key = QtWidgets.QLineEdit(settings.api_key)
        self.api_key.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        self.api_key.setPlaceholderText("本地或无需认证的服务可留空")
        self.model = QtWidgets.QLineEdit(settings.model)
        self.model.setPlaceholderText("请输入服务中支持图片输入的模型名")
        self.style = ModernComboBox()
        for value, label in NAMING_STYLES.items():
            self.style.addItem(label, value)
        self.style.setCurrentIndex(self.style.findData(settings.style))
        self.custom_prompt = QtWidgets.QPlainTextEdit(settings.custom_prompt)
        self.custom_prompt.setObjectName("AiPrompt")
        self.custom_prompt.setPlaceholderText("例如：用中文描述主体和场景，控制在 15 字以内")
        self.custom_prompt.setFixedHeight(86)
        for text, widget in (
            ("接口类型", self.provider),
            ("Base URL", self.base_url),
            ("API Key", self.api_key),
            ("模型名称", self.model),
            ("命名风格", self.style),
        ):
            self._add_field(form, text, widget)
        self.custom_label = self._add_field(form, "自定义要求", self.custom_prompt)
        layout.addLayout(form)

        self.error_label = QtWidgets.QLabel(load_error)
        self.error_label.setObjectName("AiSettingsError")
        self.error_label.setWordWrap(True)
        self.error_label.setVisible(bool(load_error))
        layout.addWidget(self.error_label)

        actions = QtWidgets.QDialogButtonBox()
        save = actions.addButton("保存", QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        save.setObjectName("PrimaryButton")
        save.setDefault(True)
        cancel = actions.addButton("取消", QtWidgets.QDialogButtonBox.ButtonRole.RejectRole)
        cancel.setObjectName("SecondaryButton")
        actions.accepted.connect(self.accept)
        actions.rejected.connect(self.reject)
        layout.addWidget(actions)

        self.provider.currentIndexChanged.connect(self._provider_changed)
        self.style.currentIndexChanged.connect(self._update_prompt)
        self._update_prompt()

    @staticmethod
    def _add_field(form: QtWidgets.QFormLayout, text: str, field: QtWidgets.QWidget) -> QtWidgets.QLabel:
        label = QtWidgets.QLabel(text)
        label.setObjectName("FieldLabel")
        label.setBuddy(field)
        form.addRow(label, field)
        return label

    def _provider_changed(self) -> None:
        url = DEFAULT_URLS[self.provider.currentData()]
        if not self.base_url.text().strip() or self.base_url.text() in DEFAULT_URLS.values():
            self.base_url.setText(url)
        self.base_url.setPlaceholderText(url)

    def _update_prompt(self) -> None:
        custom = self.style.currentData() == STYLE_CUSTOM
        self.custom_label.setVisible(custom)
        self.custom_prompt.setVisible(custom)

    def accept(self) -> None:
        settings = AiSettings(
            provider=self.provider.currentData(),
            base_url=self.base_url.text().strip(),
            api_key=self.api_key.text().strip(),
            model=self.model.text().strip(),
            style=self.style.currentData(),
            custom_prompt=self.custom_prompt.toPlainText().strip(),
        )
        try:
            self._store.save(settings)
        except (OSError, ValueError) as error:
            self.error_label.setText(str(error))
            self.error_label.show()
            return
        self.settings = settings
        super().accept()
