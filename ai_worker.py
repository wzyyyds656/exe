"""Cancellable sequential vision requests running in a Qt worker thread."""

from __future__ import annotations

from dataclasses import dataclass
from threading import Event

from PySide6 import QtCore, QtNetwork

from ai_config import AiSettings
from ai_vision import VisionError, build_request_body, parse_response, prepare_image
from renamer import SourceFile


_REQUEST_TIMEOUT_MS = 90_000
_MAX_RESPONSE_BYTES = 1_048_576


@dataclass(frozen=True)
class AiResult:
    source: SourceFile
    stem: str = ""
    error: str = ""


class AiNamingWorker(QtCore.QObject):
    progress = QtCore.Signal(int, int)
    result = QtCore.Signal(object)
    finished = QtCore.Signal()

    def __init__(self, settings: AiSettings, sources: tuple[SourceFile, ...], cancelled: Event) -> None:
        super().__init__()
        settings.validate()
        self._settings = settings
        self._url = settings.endpoint()
        self._sources = sources
        self._cancelled = cancelled
        self._cursor = 0
        self._reply: QtNetwork.QNetworkReply | None = None
        self._stopped = False

    @QtCore.Slot()
    def start(self) -> None:
        self._manager = QtNetwork.QNetworkAccessManager(self)
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._timeout)
        self._next()

    @QtCore.Slot()
    def cancel(self) -> None:
        self._cancelled.set()
        if self._reply is not None:
            self._reply.abort()
        else:
            self._finish()

    def _finish(self) -> None:
        if not self._stopped:
            self._stopped = True
            self.finished.emit()

    def _next(self) -> None:
        if self._stopped:
            return
        if self._cancelled.is_set() or self._cursor == len(self._sources):
            self._finish()
            return
        source = self._sources[self._cursor]
        self.progress.emit(self._cursor + 1, len(self._sources))
        try:
            jpeg = prepare_image(source)
            body = build_request_body(self._settings, source, jpeg)
        except VisionError as error:
            self._advance(AiResult(source, error=str(error)))
            return
        if self._cancelled.is_set():
            self._finish()
            return

        request = QtNetwork.QNetworkRequest(QtCore.QUrl(self._url))
        request.setHeader(QtNetwork.QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        # A redirect must not forward the image or credentials to a different endpoint.
        request.setAttribute(
            QtNetwork.QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QtNetwork.QNetworkRequest.RedirectPolicy.ManualRedirectPolicy,
        )
        if self._settings.api_key:
            request.setRawHeader(b"Authorization", b"Bearer " + self._settings.api_key.encode("ascii"))

        self._data = bytearray()
        self._request_error = ""
        self._reply = self._manager.post(request, body)
        self._reply.readyRead.connect(self._read)
        self._reply.finished.connect(self._reply_finished)
        self._timer.start(_REQUEST_TIMEOUT_MS)

    def _read(self) -> None:
        reply = self._reply
        if reply is None:
            return
        remaining = _MAX_RESPONSE_BYTES - len(self._data)
        if reply.bytesAvailable() > remaining:
            self._request_error = "接口响应过大。"
            reply.abort()
        else:
            self._data.extend(bytes(reply.readAll()))

    def _timeout(self) -> None:
        if self._reply is not None:
            self._request_error = "接口请求超时。"
            self._reply.abort()

    def _reply_finished(self) -> None:
        reply = self._reply
        if reply is None:
            return
        self._reply = None
        self._timer.stop()
        source = self._sources[self._cursor]
        try:
            if self._cancelled.is_set():
                self._finish()
                return
            if self._request_error:
                raise VisionError(self._request_error)
            status = reply.attribute(QtNetwork.QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if isinstance(status, int) and not 200 <= status < 300:
                raise VisionError(_http_error(status))
            if reply.error() != QtNetwork.QNetworkReply.NetworkError.NoError:
                raise VisionError("无法连接接口，请检查服务地址、网络或 TLS 配置。")
            if reply.bytesAvailable() > _MAX_RESPONSE_BYTES - len(self._data):
                raise VisionError("接口响应过大。")
            self._data.extend(bytes(reply.readAll()))
            stem = parse_response(self._settings.provider, bytes(self._data))
            result = AiResult(source, stem=stem)
        except VisionError as error:
            result = AiResult(source, error=str(error))
        finally:
            reply.deleteLater()
        self._advance(result)

    def _advance(self, result: AiResult) -> None:
        if self._cancelled.is_set():
            self._finish()
            return
        self._cursor += 1
        self.result.emit(result)
        QtCore.QTimer.singleShot(0, self._next)


def _http_error(status: int) -> str:
    if status in (401, 403):
        return "接口拒绝访问，请检查 API Key 和模型权限。"
    if status == 404:
        return "接口或模型不存在，请检查地址和模型名称。"
    if status == 429:
        return "接口请求受限，请检查额度或稍后重试。"
    if 300 <= status < 400:
        return "接口返回重定向，请在设置中填写最终服务地址。"
    return f"接口请求失败（HTTP {status}）。"
