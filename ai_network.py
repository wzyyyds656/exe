"""Bounded Qt HTTP requests shared by AI naming and connection checks."""

import json
from PySide6 import QtCore, QtNetwork

from ai_protocol import server_error_summary


_MAX_RESPONSE_BYTES = 1_048_576


class AiHttpClient(QtCore.QObject):
    completed = QtCore.Signal(bytes, str)

    def __init__(self, parent: QtCore.QObject, timeout_ms: int) -> None:
        super().__init__(parent)
        self._manager = QtNetwork.QNetworkAccessManager(self)
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(timeout_ms)
        self._timer.timeout.connect(self._timeout)
        self._reply: QtNetwork.QNetworkReply | None = None

    def request(self, url: str, api_key: str, body: bytes | None = None, *, image_input: bool = False) -> None:
        request = QtNetwork.QNetworkRequest(QtCore.QUrl(url))
        # A redirect must not forward file content or credentials to a different endpoint.
        request.setAttribute(
            QtNetwork.QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QtNetwork.QNetworkRequest.RedirectPolicy.ManualRedirectPolicy,
        )
        if api_key:
            request.setRawHeader(b"Authorization", b"Bearer " + api_key.encode("ascii"))
        self._data = bytearray()
        self._error = ""
        self._image_input = image_input
        self._api_key = api_key
        if body is None:
            reply = self._manager.get(request)
        else:
            request.setHeader(QtNetwork.QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
            reply = self._manager.post(request, body)
        self._reply = reply
        reply.readyRead.connect(self._read)
        reply.finished.connect(self._finished)
        self._timer.start()

    def cancel(self) -> None:
        if self._reply is not None:
            self._reply.abort()

    def _timeout(self) -> None:
        self._error = "接口请求超时。"
        self.cancel()

    def _read(self) -> None:
        reply = self._reply
        if reply is not None and not self._collect(reply):
            reply.abort()

    def _collect(self, reply: QtNetwork.QNetworkReply) -> bool:
        if reply.bytesAvailable() > _MAX_RESPONSE_BYTES - len(self._data):
            self._error = "接口响应过大。"
            return False
        self._data.extend(bytes(reply.readAll()))
        return True

    def _finished(self) -> None:
        reply = self._reply
        self._reply = None
        self._timer.stop()
        status = reply.attribute(QtNetwork.QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if not self._error:
            if isinstance(status, int) and not 200 <= status < 300:
                listing_models = reply.operation() == QtNetwork.QNetworkAccessManager.Operation.GetOperation
                message = _http_error(status, listing_models, self._image_input)
                if 400 <= status < 600 and self._collect(reply):
                    summary = _http_error_summary(self._data, self._api_key)
                    if summary:
                        message += f" 服务端返回：{summary}"
                self._error = self._error or message
            elif reply.error() != QtNetwork.QNetworkReply.NetworkError.NoError:
                self._error = "无法连接接口，请检查服务地址、网络或 TLS 配置。"
            else:
                self._collect(reply)
        self._api_key = ""
        reply.deleteLater()
        self.completed.emit(bytes(self._data), self._error)


def _http_error_summary(data: bytearray, api_key: str) -> str:
    try:
        payload = json.loads(data)
    except (ValueError, RecursionError):
        return ""
    return server_error_summary(payload, api_key)


def _http_error(status: int, listing_models: bool, image_input: bool) -> str:
    if status in (401, 403):
        return f"接口拒绝访问（HTTP {status}），请检查 API Key 和模型权限。"
    if listing_models and status in (404, 405, 501):
        return f"模型列表不可用（HTTP {status}），请检查地址，或手动填写模型名称后测试连接。"
    if status == 404:
        return "接口或模型不存在（HTTP 404），请检查地址和模型名称。"
    if not listing_models and status in (400, 422):
        hint = "模型是否支持图片输入" if image_input else "模型名称及聊天接口是否可用"
        return f"接口拒绝请求（HTTP {status}），请检查{hint}。"
    if status == 429:
        return "接口请求受限（HTTP 429），请检查额度或稍后重试。"
    if 300 <= status < 400:
        return "接口返回重定向，请在设置中填写最终服务地址。"
    return f"接口请求失败（HTTP {status}）。"
