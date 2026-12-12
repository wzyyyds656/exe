"""Manage one AI naming pass and deliver results on the GUI thread."""

from __future__ import annotations

from stat import S_ISREG
from threading import Event

from PySide6 import QtCore

from ai_config import AiSettings
from ai_worker import AiNamingWorker, AiResult
from renamer import SourceFile


def _source_exists(source: SourceFile) -> bool:
    try:
        return S_ISREG(source.path.lstat().st_mode)
    except OSError:
        return False


class AiSession(QtCore.QObject):
    progress = QtCore.Signal(int, int)
    updated = QtCore.Signal()
    finished = QtCore.Signal(bool, int, int, int)
    _cancel_worker = QtCore.Signal()

    def __init__(self, parent: QtCore.QObject) -> None:
        super().__init__(parent)
        self.suggestions: dict[SourceFile, str] = {}
        self.errors: dict[SourceFile, str] = {}
        self.skipped: dict[SourceFile, str] = {}
        self._retry_pending: dict[SourceFile, str] = {}
        self._thread: QtCore.QThread | None = None
        self._worker: AiNamingWorker | None = None
        self._cancelled = Event()

    @property
    def running(self) -> bool:
        return self._thread is not None

    def clear(self) -> None:
        self.suggestions.clear()
        self.errors.clear()
        self.skipped.clear()
        self._retry_pending.clear()

    def start(
        self, settings: AiSettings, sources: tuple[SourceFile, ...], *, retry_failed: bool = False,
    ) -> bool:
        if self.running:
            return False
        if retry_failed:
            sources = tuple(source for source in sources if source in self.errors and _source_exists(source))
        if not sources:
            return False
        self._cancelled = Event()
        worker = AiNamingWorker(settings, sources, self._cancelled)
        if retry_failed:
            self._retry_pending = {source: self.errors.pop(source) for source in sources}
        else:
            self.clear()
        thread = QtCore.QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.start)
        worker.progress.connect(self._progress)
        worker.result.connect(self._result)
        worker.finished.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(self._thread_finished)
        self._cancel_worker.connect(worker.cancel, QtCore.Qt.ConnectionType.QueuedConnection)
        self._worker = worker
        self._thread = thread
        thread.start()
        return True

    def cancel(self) -> None:
        if self.running and not self._cancelled.is_set():
            self._cancelled.set()
            self._cancel_worker.emit()

    @QtCore.Slot(int, int)
    def _progress(self, current: int, total: int) -> None:
        if not self._cancelled.is_set():
            self.progress.emit(current, total)

    @QtCore.Slot(object)
    def _result(self, result: AiResult) -> None:
        if self._cancelled.is_set():
            return
        self._retry_pending.pop(result.source, None)
        if result.error:
            self.errors[result.source] = result.error
        elif result.skipped:
            self.skipped[result.source] = result.skipped
        else:
            self.suggestions[result.source] = result.stem
        self.updated.emit()

    @QtCore.Slot()
    def _thread_finished(self) -> None:
        thread = self._thread
        # Let Qt finish the worker's deferred deletion before dropping its Python reference.
        thread.wait()
        self._thread = None
        self._worker = None
        thread.deleteLater()
        self.errors.update(self._retry_pending)
        self._retry_pending.clear()
        self.finished.emit(self._cancelled.is_set(), len(self.suggestions), len(self.errors), len(self.skipped))
