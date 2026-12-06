"""Model catalog parsing and background diagnostics for AI settings."""

import json

from PySide6 import QtCore, QtGui

from ai_config import OLLAMA_NATIVE, AiSettings
from ai_network import AiHttpClient
from ai_vision import VisionError, parse_response, vision_request_body


_VISION_HINTS = ("vl", "vision", "4o", "gemini", "claude", "llava", "pixtral", "minicpm-v")


def parse_model_list(provider: str, data: bytes) -> list[str]:
    try:
        payload = json.loads(data)
        ollama = provider == OLLAMA_NATIVE
        models = payload["models" if ollama else "data"]
        if not isinstance(models, list):
            raise TypeError
        names = set()
        for item in models:
            if not isinstance(item, dict):
                continue
            name = (item.get("name") or item.get("model")) if ollama else item.get("id")
            if isinstance(name, str) and name.strip():
                names.add(name.strip())
        if models and not names:
            raise ValueError
    except (ValueError, KeyError, TypeError, RecursionError):
        raise VisionError("接口未返回有效的模型列表，请检查接口类型和服务地址。") from None

    def priority(name: str) -> tuple[bool, str, str]:
        normalized = name.casefold()
        return (not any(hint in normalized for hint in _VISION_HINTS), normalized, name)

    return sorted(names, key=priority)


def _sample_image() -> bytes:
    image = QtGui.QImage(64, 64, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor("#2463eb"))
    buffer = QtCore.QBuffer()
    if not buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly) or not image.save(buffer, "JPEG"):
        raise VisionError("无法创建用于测试的样例图片。")
    return bytes(buffer.data())


class AiSettingsWorker(QtCore.QObject):
    result = QtCore.Signal(object, str, bool)
    finished = QtCore.Signal()

    def __init__(self, settings: AiSettings, test: bool) -> None:
        super().__init__()
        self._settings = settings
        self._test = test
        self._test_image = test and bool(settings.model)
        self._cancelled = False

    @QtCore.Slot()
    def start(self) -> None:
        self._http = AiHttpClient(self, 90_000 if self._test_image else 30_000)
        self._http.completed.connect(self._receive)
        settings = self._settings
        try:
            if self._test_image:
                body = vision_request_body(settings, "请用一个词描述图片的主要颜色。", _sample_image())
                self._http.request(settings.endpoint(), settings.api_key, body)
            else:
                self._http.request(settings.models_endpoint(), settings.api_key)
        except (ValueError, VisionError) as error:
            self.result.emit(None, str(error), True)
            self.finished.emit()

    @QtCore.Slot()
    def cancel(self) -> None:
        self._cancelled = True
        self._http.cancel()

    def _receive(self, data: bytes, error: str) -> None:
        if not self._cancelled:
            if error:
                self.result.emit(None, error, True)
            else:
                try:
                    self._parse(data)
                except VisionError as failure:
                    self.result.emit(None, str(failure), True)
        self.finished.emit()

    def _parse(self, data: bytes) -> None:
        if self._test_image:
            parse_response(self._settings.provider, data)
            self.result.emit(None, "连接成功，当前模型已通过样例图片识别测试。", False)
            return
        models = parse_model_list(self._settings.provider, data)
        if self._test:
            message = f"连接成功，接口返回 {len(models)} 个模型。填写模型后可测试图片识别。"
        else:
            message = f"已获取 {len(models)} 个模型。" if models else "服务返回了空模型列表，可手动填写模型。"
        self.result.emit(models, message, False)
