"""Asynchronous, local image previews for the original-name column."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass

from PySide6 import QtCore, QtGui, QtWidgets

from renamer import RenameTransactionError, SourceFile, verify_source
from ui_theme import ThemePalette, thumbnail_stylesheet


IMAGE_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"})
IMAGE_EDGE = 400
HOVER_DELAY = 280


@dataclass(frozen=True)
class ThumbnailRequest:
    source: SourceFile
    ratio: float

    @property
    def edge(self) -> int:
        return round(IMAGE_EDGE * self.ratio)


@dataclass(frozen=True)
class Thumbnail:
    image: QtGui.QImage
    original_size: QtCore.QSize


def read_thumbnail(request: ThumbnailRequest) -> Thumbnail | None:
    source = request.source
    try:
        verify_source(source)
        reader = QtGui.QImageReader(str(source.path))
        original_size = reader.size()
        if not original_size.isValid() or original_size.isEmpty():
            return None
        if max(original_size.width(), original_size.height()) > request.edge:
            scaled_size = original_size.scaled(
                request.edge, request.edge, QtCore.Qt.AspectRatioMode.KeepAspectRatio
            )
            reader.setScaledSize(QtCore.QSize(max(1, scaled_size.width()), max(1, scaled_size.height())))
        rotation = QtGui.QImageIOHandler.Transformation.TransformationRotate90
        if reader.transformation().value & rotation.value:
            original_size.transpose()
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            return None
        if max(image.width(), image.height()) > request.edge:
            image = image.scaled(
                request.edge, request.edge, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                QtCore.Qt.TransformationMode.SmoothTransformation,
            )
        verify_source(source)
    except (OSError, RenameTransactionError):
        return None
    return Thumbnail(image, original_size)


class ThumbnailCache(OrderedDict[ThumbnailRequest, Thumbnail]):
    def __init__(self, capacity: int = 32) -> None:
        super().__init__()
        self.capacity = capacity

    def __getitem__(self, request: ThumbnailRequest) -> Thumbnail:
        result = super().__getitem__(request)
        self.move_to_end(request)
        return result

    def __setitem__(self, request: ThumbnailRequest, result: Thumbnail) -> None:
        super().__setitem__(request, result)
        self.move_to_end(request)
        if len(self) > self.capacity:
            self.popitem(last=False)


class _ThumbnailJob(QtCore.QRunnable):
    def __init__(
        self, request: ThumbnailRequest, cached: Thumbnail | None, completed: QtCore.SignalInstance,
    ) -> None:
        super().__init__()
        self.request = request
        self.cached = cached
        self.completed = completed

    def run(self) -> None:
        if self.cached is None:
            result = read_thumbnail(self.request)
        else:
            try:
                verify_source(self.request.source)
                result = self.cached
            except (OSError, RenameTransactionError):
                result = None
        self.completed.emit(self.request, result)


class ThumbnailPopup(QtWidgets.QWidget):
    def __init__(self, parent: QtWidgets.QWidget) -> None:
        super().__init__(
            parent,
            QtCore.Qt.WindowType.ToolTip | QtCore.Qt.WindowType.FramelessWindowHint
            | QtCore.Qt.WindowType.NoDropShadowWindowHint
            | QtCore.Qt.WindowType.WindowDoesNotAcceptFocus | QtCore.Qt.WindowType.WindowTransparentForInput,
        )
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        surface = QtWidgets.QFrame()
        surface.setObjectName("ThumbnailSurface")
        outer.addWidget(surface)
        layout = self._content = QtWidgets.QVBoxLayout(surface)
        layout.setContentsMargins(9, 9, 9, 9)
        layout.setSpacing(4)
        self.image = QtWidgets.QLabel()
        self.image.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.name = QtWidgets.QLabel()
        self.name.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.name.setObjectName("ThumbnailName")
        self.info = QtWidgets.QLabel()
        self.info.setObjectName("ThumbnailDetails")
        layout.addWidget(self.image)
        layout.addWidget(self.name)
        layout.addWidget(self.info)

    def show_thumbnail(
        self, request: ThumbnailRequest, thumbnail: Thumbnail, name: str,
        anchor: QtCore.QRect, screen: QtGui.QScreen,
    ) -> None:
        self.ensurePolished()
        available = screen.availableGeometry()
        margins = self._content.contentsMargins()
        width = max(1, min(IMAGE_EDGE, available.width() - margins.left() - margins.right()))
        name = name.replace("\r", " ").replace("\n", " ")
        self.name.setText(self.name.fontMetrics().elidedText(name, QtCore.Qt.TextElideMode.ElideMiddle, width))
        size = thumbnail.original_size
        file_size = QtCore.QLocale().formattedDataSize(request.source.stamp.size)
        details = f"{size.width()} × {size.height()} px · {file_size}"
        self.info.setText(self.info.fontMetrics().elidedText(details, QtCore.Qt.TextElideMode.ElideRight, width))

        below = anchor.bottom() + 8
        above = anchor.top() - 8
        below_space = available.bottom() + 1 - below
        above_space = above - available.top()
        chrome = (
            margins.top() + margins.bottom() + 2 * self._content.spacing()
            + self.name.sizeHint().height() + self.info.sizeHint().height()
        )
        height = max(1, min(available.height(), max(below_space, above_space, chrome + 1)) - chrome)
        pixel_width = max(1, round(width * request.ratio))
        pixel_height = max(1, round(height * request.ratio))
        pixmap = QtGui.QPixmap.fromImage(thumbnail.image)
        if pixmap.width() > pixel_width or pixmap.height() > pixel_height:
            pixmap = pixmap.scaled(
                pixel_width, pixel_height, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                QtCore.Qt.TransformationMode.SmoothTransformation,
            )
        pixmap.setDevicePixelRatio(request.ratio)
        self.image.setPixmap(pixmap)
        self.adjustSize()
        x = min(max(available.left(), anchor.left()), max(available.left(), available.right() - self.width() + 1))
        y = below if self.height() <= below_space else above - self.height()
        y = min(max(available.top(), y), max(available.top(), available.bottom() - self.height() + 1))
        self.move(x, y)
        self.show()


class ThumbnailHover(QtCore.QObject):
    """Track one hovered cell and bound background work to one decode at a time."""

    _completed = QtCore.Signal(object, object)

    def __init__(self, table: QtWidgets.QTableWidget, theme: ThemePalette) -> None:
        super().__init__(table)
        self.table = table
        self.viewport = table.viewport()
        self.popup = ThumbnailPopup(table)
        self.set_theme(theme)
        self.cache = ThumbnailCache()
        self._index = QtCore.QModelIndex()
        self._position = QtCore.QPoint()
        self._request: ThumbnailRequest | None = None
        self._screen: QtGui.QScreen | None = None
        self._running = False
        self._pool = QtCore.QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._completed.connect(self._finished, QtCore.Qt.ConnectionType.QueuedConnection)
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(QtCore.Qt.TimerType.PreciseTimer)
        self._timer.setInterval(HOVER_DELAY)
        self._timer.timeout.connect(self._begin)
        table.setMouseTracking(True)
        self.viewport.installEventFilter(self)
        table.installEventFilter(self)
        table.verticalScrollBar().valueChanged.connect(self.dismiss)
        table.horizontalScrollBar().valueChanged.connect(self.dismiss)
        QtWidgets.QApplication.instance().aboutToQuit.connect(self.clear)

    def watch_window(self, window: QtWidgets.QWidget) -> None:
        window.installEventFilter(self)

    def set_theme(self, theme: ThemePalette) -> None:
        self.popup.setStyleSheet(thumbnail_stylesheet(theme))

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        kind = event.type()
        types = QtCore.QEvent.Type
        if kind == types.MouseMove and watched is self.viewport:
            position = event.position().toPoint()
            index = self.table.indexAt(position)
            self._hover(index, position)
        elif kind in (
            types.Leave, types.Wheel, types.MouseButtonPress, types.MouseButtonDblClick,
            types.KeyPress, types.FocusOut, types.Hide, types.WindowDeactivate,
        ):
            self.dismiss()
        return False

    def _hover(self, index: QtCore.QModelIndex, position: QtCore.QPoint) -> None:
        self._position = position
        if index == self._index:
            return
        self.dismiss()
        if index.column() == 1 and index.data(QtCore.Qt.ItemDataRole.UserRole) is not None:
            self._index = index
            self._timer.start()

    def dismiss(self) -> None:
        self._timer.stop()
        self._index = QtCore.QModelIndex()
        self._request = None
        self._screen = None
        self.popup.hide()

    def clear(self) -> None:
        self.clear_folder()
        self._pool.waitForDone()

    def clear_folder(self) -> None:
        self.dismiss()
        self.cache.clear()

    def _begin(self) -> None:
        if not self._index.isValid() or not self.table.window().isActiveWindow():
            return
        point = self.table.viewport().mapToGlobal(self._position)
        self._screen = QtGui.QGuiApplication.screenAt(point) or self.table.screen()
        source = self._index.data(QtCore.Qt.ItemDataRole.UserRole)
        self._request = ThumbnailRequest(source, self._screen.devicePixelRatio())
        self._start()

    def _start(self) -> None:
        request = self._request
        if request is None or self._running:
            return
        cached = self.cache[request] if request in self.cache else None
        self._running = True
        self._pool.start(_ThumbnailJob(request, cached, self._completed))

    @QtCore.Slot(object, object)
    def _finished(self, request: ThumbnailRequest, thumbnail: Thumbnail | None) -> None:
        self._running = False
        if request is not self._request:
            self._start()
            return
        if thumbnail is None:
            self.cache.pop(request, None)
            return
        self.cache[request] = thumbnail
        if self.table.window().isActiveWindow():
            rect = self.table.visualRect(self._index).intersected(self.table.viewport().rect())
            if not rect.isEmpty():
                rect.moveTopLeft(self.table.viewport().mapToGlobal(rect.topLeft()))
                self.popup.show_thumbnail(request, thumbnail, self._index.data(), rect, self._screen)
