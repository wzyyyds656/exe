"""Cancellable sequential naming requests running in a Qt worker thread."""

from __future__ import annotations

from dataclasses import dataclass
from threading import Event

from PySide6 import QtCore

from ai_config import AiSettings
from ai_documents import DocumentError, NoDocumentText, extract_document_text
from ai_network import AiHttpClient
from ai_protocol import AiNamingError, naming_prompt, parse_response, text_request_body
from ai_vision import build_request_body, prepare_image
from renamer import SourceFile, is_ai_image


_REQUEST_TIMEOUT_MS = 90_000


@dataclass(frozen=True)
class AiResult:
    source: SourceFile
    stem: str = ""
    error: str = ""
    skipped: str = ""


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
        self._stopped = False

    @QtCore.Slot()
    def start(self) -> None:
        self._http = AiHttpClient(self, _REQUEST_TIMEOUT_MS)
        self._http.completed.connect(self._request_finished)
        self._next()

    @QtCore.Slot()
    def cancel(self) -> None:
        self._cancelled.set()
        self._http.cancel()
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
        image = is_ai_image(source)
        try:
            if image:
                body = build_request_body(self._settings, source, prepare_image(source))
            else:
                excerpt = extract_document_text(source)
                prompt = naming_prompt(self._settings, source, image=False)
                body = text_request_body(self._settings, prompt, excerpt)
        except NoDocumentText as skip:
            self._advance(AiResult(source, skipped=str(skip)))
            return
        except (AiNamingError, DocumentError) as error:
            self._advance(AiResult(source, error=str(error)))
            return
        if self._cancelled.is_set():
            self._finish()
            return

        self._http.request(self._url, self._settings.api_key, body, image_input=image)

    def _request_finished(self, data: bytes, error: str) -> None:
        if self._cancelled.is_set():
            self._finish()
            return
        source = self._sources[self._cursor]
        if error:
            result = AiResult(source, error=error)
        else:
            try:
                stem = parse_response(
                    self._settings.provider, data, source.path.suffix, api_key=self._settings.api_key,
                )
                result = AiResult(source, stem=stem)
            except AiNamingError as failure:
                result = AiResult(source, error=str(failure))
        self._advance(result)

    def _advance(self, result: AiResult) -> None:
        if self._cancelled.is_set():
            self._finish()
            return
        self._cursor += 1
        self.result.emit(result)
        QtCore.QTimer.singleShot(0, self._next)
