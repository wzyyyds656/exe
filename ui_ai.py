"""Settings dialog for AI file naming."""

from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from ai_config import DEFAULT_URLS, NAMING_STYLES, OLLAMA_NATIVE, OPENAI_COMPATIBLE, SERVICE_TEMPLATES, STYLE_CUSTOM
from ai_config import AiConfigStore, AiSettings
from ai_models import AiSettingsWorker, SettingsCheck
from ui_controls import ModernComboBox


class AiSettingsDialog(QtWidgets.QDialog):
    _cancel_request = QtCore.Signal()

    def __init__(
        self, parent: QtWidgets.QWidget, store: AiConfigStore, settings: AiSettings, load_error: str = ""
    ) -> None:
        super().__init__(parent)
        self.setObjectName("AiSettingsDialog")
        self.setWindowTitle("AI 智能命名设置")
        self.setMinimumWidth(620)
        self._store = store
        self.settings = settings
        self._thread: QtCore.QThread | None = None
        self._worker: AiSettingsWorker | None = None
        self._closing_result: int | None = None

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        note = QtWidgets.QLabel("生成建议时，应用会向此服务发送缩放后的图片或文档开头的文字摘录。")
        note.setObjectName("MutedText")
        note.setWordWrap(True)
        layout.addWidget(note)

        form = QtWidgets.QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(9)
        self.service = ModernComboBox()
        self.service.addItem("自定义")
        for label, template in SERVICE_TEMPLATES.items():
            self.service.addItem(label, template)
        self.provider = ModernComboBox()
        self.provider.addItem("OpenAI 兼容", OPENAI_COMPATIBLE)
        self.provider.addItem("Ollama 原生", OLLAMA_NATIVE)
        self.provider.setCurrentIndex(self.provider.findData(settings.provider))
        self.base_url = QtWidgets.QLineEdit(settings.base_url)
        self.base_url.setPlaceholderText(DEFAULT_URLS[settings.provider])
        self.api_key = QtWidgets.QLineEdit(settings.api_key)
        self.api_key.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        self.api_key.setPlaceholderText("本地或无需认证的服务可留空")
        self.key_toggle = self._button("显示", self._toggle_key)
        self.model = ModernComboBox()
        self.model.setObjectName("AiModelCombo")
        self.model.setEditable(True)
        self.model.setInsertPolicy(QtWidgets.QComboBox.InsertPolicy.NoInsert)
        self.model.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        self.model.setEditText(settings.model)
        self.model.lineEdit().setPlaceholderText("选择或手动输入模型名称")
        self.fetch = self._button("获取模型", lambda: self._start_request("catalog"))
        model_hint = QtWidgets.QLabel("图片需要视觉模型（Vision / VL）。文档可使用文本或视觉模型。")
        model_hint.setObjectName("MutedText")
        model_hint.setWordWrap(True)
        self.style = ModernComboBox()
        for value, label in NAMING_STYLES.items():
            self.style.addItem(label, value)
        self.style.setCurrentIndex(self.style.findData(settings.style))
        self.custom_prompt = QtWidgets.QPlainTextEdit(settings.custom_prompt)
        self.custom_prompt.setObjectName("AiPrompt")
        self.custom_prompt.setPlaceholderText("例如：用中文描述主体和场景，控制在 15 字以内")
        self.custom_prompt.setFixedHeight(86)
        self._add_field(form, "服务商模板", self.service)
        self._add_field(form, "接口类型", self.provider)
        self._add_field(form, "Base URL", self.base_url)
        self._add_field(form, "API Key", self.api_key, self.key_toggle)
        self._add_field(form, "模型名称", self.model, self.fetch)
        form.addRow("", model_hint)
        self._add_field(form, "命名风格", self.style)
        self.custom_label = self._add_field(form, "自定义要求", self.custom_prompt)
        layout.addLayout(form)

        self.feedback = QtWidgets.QLabel()
        self.feedback.setObjectName("AiSettingsFeedback")
        self.feedback.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.feedback.setWordWrap(True)
        self._show_feedback(load_error, error=bool(load_error))
        layout.addWidget(self.feedback)

        actions = QtWidgets.QDialogButtonBox()
        self.test = self._button("测试连接", lambda: self._start_request("text"))
        self.test.setToolTip("已填写模型时发送样例文本，未填写时检查模型列表接口。")
        self.test_image = self._button("测试图片", lambda: self._start_request("image"))
        self.test_image.setToolTip("将程序生成的样例图片发送给模型，检查是否支持图片输入。")
        actions.addButton(self.test, QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        actions.addButton(self.test_image, QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self.save = actions.addButton("保存", QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        self.save.setObjectName("PrimaryButton")
        self.save.setDefault(True)
        cancel = actions.addButton("取消", QtWidgets.QDialogButtonBox.ButtonRole.RejectRole)
        cancel.setObjectName("SecondaryButton")
        actions.accepted.connect(self.accept)
        actions.rejected.connect(self.reject)
        layout.addWidget(actions)

        self._update_service()
        self.service.activated.connect(self._service_changed)
        self.provider.currentIndexChanged.connect(self._provider_changed)
        self.base_url.textChanged.connect(self._address_changed)
        self.api_key.textChanged.connect(self._clear_feedback)
        self.model.currentTextChanged.connect(self._clear_feedback)
        self.style.currentIndexChanged.connect(self._update_prompt)
        self._update_prompt()

    @staticmethod
    def _add_field(
        form: QtWidgets.QFormLayout, text: str, field: QtWidgets.QWidget, button: QtWidgets.QPushButton | None = None
    ) -> QtWidgets.QLabel:
        label = QtWidgets.QLabel(text)
        label.setObjectName("FieldLabel")
        label.setBuddy(field)
        if button is None:
            form.addRow(label, field)
        else:
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(8)
            row.addWidget(field, 1)
            row.addWidget(button)
            form.addRow(label, row)
        return label

    @staticmethod
    def _button(text: str, callback) -> QtWidgets.QPushButton:
        button = QtWidgets.QPushButton(text)
        button.setObjectName("SecondaryButton")
        button.setAutoDefault(False)
        button.clicked.connect(callback)
        return button

    def _toggle_key(self) -> None:
        show = self.api_key.echoMode() == QtWidgets.QLineEdit.EchoMode.Password
        self.api_key.setEchoMode(QtWidgets.QLineEdit.EchoMode.Normal if show else QtWidgets.QLineEdit.EchoMode.Password)
        self.key_toggle.setText("隐藏" if show else "显示")

    def _update_service(self) -> None:
        current = (self.provider.currentData(), self.base_url.text().strip().rstrip("/"))
        label = next((name for name, template in SERVICE_TEMPLATES.items() if template == current), "自定义")
        self.service.setCurrentIndex(self.service.findText(label))

    def _service_changed(self) -> None:
        template = self.service.currentData()
        if template is None:
            return
        provider, url = template
        if self.base_url.text().strip().rstrip("/") != url:
            self.api_key.clear()
            self._set_models([], "")
        with QtCore.QSignalBlocker(self.provider):
            self.provider.setCurrentIndex(self.provider.findData(provider))
        self.base_url.setText(url)
        self.base_url.setPlaceholderText(DEFAULT_URLS[provider])
        self._clear_feedback()

    def _provider_changed(self) -> None:
        url = DEFAULT_URLS[self.provider.currentData()]
        if not self.base_url.text().strip() or self.service.currentIndex() > 0:
            if self.base_url.text().strip().rstrip("/") != url:
                self.api_key.clear()
            self.base_url.setText(url)
        self.base_url.setPlaceholderText(url)
        self._address_changed()

    def _address_changed(self) -> None:
        self._update_service()
        self._set_models([], self.model.currentText())
        self._clear_feedback()

    def _update_prompt(self) -> None:
        custom = self.style.currentData() == STYLE_CUSTOM
        self.custom_label.setVisible(custom)
        self.custom_prompt.setVisible(custom)

    def _current_settings(self) -> AiSettings:
        return AiSettings(
            provider=self.provider.currentData(),
            base_url=self.base_url.text().strip(),
            api_key=self.api_key.text().strip(),
            model=self.model.currentText().strip(),
            style=self.style.currentData(),
            custom_prompt=self.custom_prompt.toPlainText().strip(),
        )

    def _set_models(self, models: list[str], text: str) -> None:
        with QtCore.QSignalBlocker(self.model):
            self.model.clear()
            self.model.addItems(models)
            self.model.setCurrentIndex(self.model.findText(text))
            self.model.setEditText(text)

    def _show_feedback(self, message: str, error: bool = False) -> None:
        self.feedback.setProperty("error", error)
        self.feedback.setText(message)
        self.feedback.setVisible(bool(message))
        self.feedback.style().unpolish(self.feedback)
        self.feedback.style().polish(self.feedback)

    def _clear_feedback(self) -> None:
        self._show_feedback("")

    def _enable_connection_fields(self, enabled: bool) -> None:
        for widget in (
            self.service, self.provider, self.base_url, self.api_key, self.model,
            self.fetch, self.test, self.test_image, self.save,
        ):
            widget.setEnabled(enabled)

    def _start_request(self, check: SettingsCheck) -> None:
        if self._thread is not None:
            return
        settings = self._current_settings()
        try:
            settings.validate_connection()
            if check == "image" and not settings.model:
                raise ValueError("请先填写需要测试的视觉模型名称。")
        except ValueError as error:
            self._show_feedback(str(error), error=True)
            return
        self._enable_connection_fields(False)
        messages = {"catalog": "正在获取模型…", "text": "正在测试连接…", "image": "正在测试图片识别…"}
        self._show_feedback(messages[check])
        worker = AiSettingsWorker(settings, check)
        thread = QtCore.QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.start)
        worker.result.connect(self._request_result)
        worker.finished.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(self._request_finished)
        self._cancel_request.connect(worker.cancel, QtCore.Qt.ConnectionType.QueuedConnection)
        self._thread, self._worker = thread, worker
        thread.start()

    @QtCore.Slot(object, str, bool)
    def _request_result(self, models: list[str] | None, message: str, error: bool) -> None:
        if self._closing_result is None:
            if models is not None:
                self._set_models(models, self.model.currentText())
            self._show_feedback(message, error)

    @QtCore.Slot()
    def _request_finished(self) -> None:
        self._thread.deleteLater()
        self._thread, self._worker = None, None
        self._enable_connection_fields(True)
        if self._closing_result is not None:
            self.done(self._closing_result)

    def done(self, result: int) -> None:
        if self._thread is not None:
            self._closing_result = result
            self._cancel_request.emit()
            return
        super().done(result)

    def accept(self) -> None:
        if self._thread is not None:
            return
        settings = self._current_settings()
        try:
            self._store.save(settings)
        except (OSError, ValueError) as error:
            self._show_feedback(str(error), error=True)
            return
        self.settings = settings
        super().accept()
