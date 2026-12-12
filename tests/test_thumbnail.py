"""Local image decoding and hover behavior."""

from __future__ import annotations

import base64
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from renamer import FIND_REPLACE, RenameOptions, build_preview, read_folder
from ui_preview import PreviewPanel
from ui_theme import LIGHT_THEME
from ui_thumbnail import ThumbnailCache, ThumbnailPopup, ThumbnailRequest, read_thumbnail


def add_exif_orientation(path: Path, orientation: int) -> None:
    jpeg = path.read_bytes()
    tiff = b"II" + struct.pack("<HIHHHIHI", 42, 8, 1, 0x0112, 3, 1, orientation, 0) + b"\0\0"
    exif = b"Exif\0\0" + tiff
    path.write_bytes(jpeg[:2] + b"\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif + jpeg[2:])


class ThumbnailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.image = QtGui.QImage(720, 480, QtGui.QImage.Format.Format_RGB32)
        self.image.fill(QtGui.QColor("#496aa4"))

    def request(self, path: Path, ratio: float = 1) -> ThumbnailRequest:
        source = next(item for item in read_folder(self.root).files if item.path == path)
        return ThumbnailRequest(source, ratio)

    def test_original_resolution_rotates_for_exif_and_decode_uses_dpi(self) -> None:
        for orientation in (6, 8):
            with self.subTest(orientation=orientation):
                jpeg = self.root / f"{orientation}.jpg"
                self.assertTrue(self.image.save(str(jpeg)))
                add_exif_orientation(jpeg, orientation)
                thumbnail = read_thumbnail(self.request(jpeg, 1.5))
                self.assertIsNotNone(thumbnail)
                self.assertEqual(thumbnail.original_size, QtCore.QSize(480, 720))
                self.assertEqual(thumbnail.image.size(), QtCore.QSize(400, 600))

    def test_supported_decoders_and_corrupt_missing_or_unreadable_image(self) -> None:
        for suffix in ("jpg", "png", "webp", "bmp", "gif"):
            with self.subTest(format=suffix):
                image = self.root / f"photo.{suffix}"
                if suffix == "gif":
                    image.write_bytes(base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"))
                else:
                    self.assertTrue(self.image.save(str(image)))
                request = self.request(image)
                self.assertIsNotNone(read_thumbnail(request))
                with patch("ui_thumbnail.verify_source", side_effect=PermissionError):
                    self.assertIsNone(read_thumbnail(request))
                image.unlink()
                self.assertIsNone(read_thumbnail(request))
        corrupt = self.root / "broken.png"
        corrupt.write_bytes(b"invalid image")
        self.assertIsNone(read_thumbnail(self.request(corrupt)))

    def test_cache_lru_keys_change_with_file_snapshot_or_dpi(self) -> None:
        photo = self.root / "photo.png"
        self.assertTrue(self.image.save(str(photo)))
        first = self.request(photo)
        second = self.request(photo, 2)
        thumbnail = read_thumbnail(first)
        cache = ThumbnailCache(2)
        cache[first] = thumbnail
        cache[second] = thumbnail
        self.assertIs(cache[first], thumbnail)
        with photo.open("ab") as stream:
            stream.write(b"changed")
        third = self.request(photo)
        cache[third] = thumbnail
        self.assertEqual(list(cache), [first, third])
        self.assertIsNone(read_thumbnail(first))

    def test_popup_fits_screen_edges_and_shrinks_only_when_needed(self) -> None:
        path = self.root / "portrait.png"
        self.assertTrue(self.image.transformed(QtGui.QTransform().rotate(90)).save(str(path)))
        request = self.request(path, 1.5)
        portrait = read_thumbnail(request)
        self.popup_parent = QtWidgets.QWidget()
        popup = ThumbnailPopup(self.popup_parent)
        self.addCleanup(popup.close)
        available = QtCore.QRect(-850, 30, 850, 590)
        screen = SimpleNamespace(availableGeometry=lambda: available)
        for y in (40, 300, 580):
            with self.subTest(anchor_y=y):
                anchor = QtCore.QRect(-90, y, 85, 32)
                popup.show_thumbnail(request, portrait, path.name, anchor, screen)
                self.assertTrue(available.contains(popup.geometry()), popup.geometry())
                self.assertFalse(anchor.intersects(popup.geometry()))
                image_height = popup.image.pixmap().deviceIndependentSize().height()
                if y == 300:
                    self.assertLess(image_height, 400)
                else:
                    self.assertEqual(image_height, 400)
        small = QtGui.QImage(80, 50, QtGui.QImage.Format.Format_RGB32)
        small.fill(0)
        self.assertTrue(small.save(str(path)))
        request = self.request(path, 1.5)
        popup.show_thumbnail(request, read_thumbnail(request), path.name, anchor, screen)
        self.assertEqual(popup.image.pixmap().size(), small.size())

    def test_hover_delay_focus_scroll_stale_result_and_tooltip(self) -> None:
        photo = self.root / "photo.png"
        self.assertTrue(self.image.save(str(photo)))
        (self.root / "text.txt").touch()
        entries = build_preview(read_folder(self.root), RenameOptions(FIND_REPLACE, text="z"))
        panel = PreviewPanel(LIGHT_THEME)
        hover = panel.thumbnail_hover
        hover.watch_window(panel)
        self.addCleanup(panel.close)
        self.addCleanup(hover.clear)
        panel.show_entries(entries)
        panel.show()
        panel.activateWindow()
        self.assertTrue(QtTest.QTest.qWaitForWindowActive(panel))
        table = panel.table
        self.assertEqual(table.item(0, 1).toolTip(), "")
        self.assertEqual(table.item(1, 1).toolTip(), "text.txt")
        old_name = table.visualItemRect(table.item(0, 1)).center()
        new_name = table.visualItemRect(table.item(0, 2)).center()
        view = table.viewport()
        for point in (new_name, old_name):
            mouse = QtGui.QMouseEvent(
                QtCore.QEvent.Type.MouseMove, QtCore.QPointF(point), QtCore.QPointF(view.mapToGlobal(point)),
                QtCore.Qt.MouseButton.NoButton, QtCore.Qt.MouseButton.NoButton, QtCore.Qt.KeyboardModifier.NoModifier,
            )
            self.app.sendEvent(view, mouse)
        QtTest.QTest.qWait(100)
        self.assertFalse(hover.popup.isVisible())
        for _ in range(100):
            if hover.popup.isVisible():
                break
            QtTest.QTest.qWait(10)
        self.assertTrue(hover.popup.isVisible())
        self.assertTrue(panel.isActiveWindow())
        self.assertIn("720 × 480", hover.popup.info.text())
        self.assertEqual(hover.popup.image.pixmap().devicePixelRatio(), panel.screen().devicePixelRatio())
        request = hover._request
        thumbnail = hover.cache[request]
        table.verticalScrollBar().valueChanged.emit(1)
        self.assertFalse(hover.popup.isVisible())
        hover.clear_folder()
        hover._finished(request, thumbnail)
        self.assertFalse(hover.popup.isVisible())
        self.assertFalse(hover.cache)
        panel.show_empty("0", "空", "")
        self.assertFalse(hover.popup.isVisible())
