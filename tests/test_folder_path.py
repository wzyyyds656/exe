"""Exercise editing and selecting a folder through the toolbar path field."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from ai_config import AiConfigStore
from app import FileRenamerWindow
from app_config import AppStateStore
from presets import PresetStore
from ui_theme import get_theme


class FolderPathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.first = self.root / "initial folder"
        self.second = self.root / "photo folder"
        for folder in (self.first, self.second):
            folder.mkdir()
            (folder / f"{folder.name}.txt").touch()
        self.state = AppStateStore(self.root / "app_state.json")
        self.window = FileRenamerWindow(state_store=self.state,
                                       preset_store=PresetStore(self.root / "presets.json"),
                                       ai_config_store=AiConfigStore(self.root / "ai_config.json"))
        self.window.show()
        self.window.activateWindow()
        self.app.processEvents()
        self.addCleanup(self.window.close)
        self.capsule = self.window.folder_input
        self.edit = self.capsule.line_edit

    def type_path(self, value):
        QtTest.QTest.mouseClick(self.edit, QtCore.Qt.MouseButton.LeftButton)
        self.edit.selectAll()
        QtTest.QTest.keyClicks(self.edit, value)

    def enter(self):
        QtTest.QTest.keyClick(self.edit, QtCore.Qt.Key.Key_Return)
        self.app.processEvents()

    def test_tab_and_quoted_path_submission_keep_the_full_path(self):
        self.assertIs(self.window.choose_button, self.capsule)
        self.assertFalse(self.capsule.history.isEnabled())
        self.assertEqual(self.edit.placeholderText(), "输入、粘贴或选择文件夹")
        self.window.centralWidget().setFocus()
        QtTest.QTest.keyClick(self.window.centralWidget(), QtCore.Qt.Key.Key_Tab)
        self.assertTrue(self.edit.hasFocus())
        self.type_path(f'  "{self.second}"  ')
        self.assertEqual(self.capsule.text(), "")
        self.enter()
        self.assertEqual(self.capsule.text(), str(self.second))
        self.assertEqual(self.edit.text(), str(self.second))
        self.assertIn(str(self.second), self.edit.toolTip())
        self.assertEqual([entry.source.path.parent for entry in self.window.entries], [self.second])
        self.assertEqual(self.state.load_recent_folders(), [str(self.second)])

    def test_invalid_path_warns_without_changing_preview_or_history(self):
        self.window.load_folder_path(self.first)
        contents = self.window.contents
        for invalid in (self.root / "missing", next(self.second.iterdir())):
            with self.subTest(path=invalid), patch("app.show_message") as warning:
                self.type_path(str(invalid))
                self.enter()
                warning.assert_called_once()
                self.assertIn("不是文件夹", warning.call_args.args[3])
                self.assertEqual(self.edit.text(), str(self.first))
                self.assertEqual(self.capsule.text(), str(self.first))
                self.assertIs(self.window.contents, contents)
                self.assertEqual(self.state.load_recent_folders(), [str(self.first)])

    def test_esc_and_focus_out_restore_draft_and_first_focus_selects_all(self):
        self.window.load_folder_path(self.first)
        QtTest.QTest.mouseClick(self.edit, QtCore.Qt.MouseButton.LeftButton)
        self.app.processEvents()
        self.assertEqual(self.edit.selectedText(), str(self.first))
        self.type_path("cancel this draft")
        QtTest.QTest.keyClick(self.edit, QtCore.Qt.Key.Key_Escape)
        self.assertEqual(self.edit.text(), str(self.first))
        self.type_path("discard on blur")
        self.window.centralWidget().setFocus(QtCore.Qt.FocusReason.TabFocusReason)
        self.app.processEvents()
        self.assertEqual(self.edit.text(), str(self.first))

    def test_history_and_browse_load_directories_and_disable_during_ai(self):
        self.window.load_folder_path(self.first)
        self.window.load_folder_path(self.second)
        history = self.capsule.history
        QtTest.QTest.mouseClick(history, QtCore.Qt.MouseButton.LeftButton)
        self.assertEqual(self.app.activePopupWidget().objectName(), "ComboBoxPopup")
        view = history.view()
        row = history.model().index(1, 0)
        QtTest.QTest.mouseClick(view.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=view.visualRect(row).center())
        self.assertEqual(self.capsule.text(), str(self.first))
        self.assertEqual(history.itemData(0), str(self.first))
        self.assertEqual(self.state.load_recent_folders(), [str(self.first), str(self.second)])

        with patch.object(QtWidgets.QFileDialog, "getExistingDirectory", return_value=str(self.second)) as browse:
            self.capsule.browse_button.click()
            browse.assert_called_once()
            self.assertEqual(browse.call_args.args[2], str(self.first))
        self.assertEqual(self.capsule.text(), str(self.second))
        self.type_path("discard when AI starts")
        self.window._set_ai_running_controls(True)
        self.assertEqual(self.edit.text(), str(self.second))
        self.assertTrue(all(not control.isEnabled() for control in (
            self.edit, self.capsule.folder_button, self.capsule.browse_button, history,
        )))
        self.window._set_ai_running_controls(False)
        self.assertTrue(history.isEnabled())

    def test_recent_folder_arrow_toggles_without_selecting_a_folder(self):
        self.window.load_folder_path(self.first)
        self.window.load_folder_path(self.second)
        history = self.capsule.history
        point = history.mapToGlobal(history.rect().center())
        activated = QtTest.QSignalSpy(history.activated)
        for expanded in (True, False, True):
            target = self.app.activePopupWidget() or self.window
            QtTest.QTest.mouseClick(target.windowHandle(), QtCore.Qt.MouseButton.LeftButton,
                                    pos=target.mapFromGlobal(point))
            self.app.processEvents()
            self.assertIs(self.app.activePopupWidget(), history._popup if expanded else None)
            self.assertEqual(self.capsule.text(), str(self.second))
        self.assertEqual(activated.count(), 0)

    def test_filesystem_completion_offers_directories_and_keeps_draft_until_enter(self):
        self.window.load_folder_path(self.first)
        (self.root / "photo file.txt").touch()
        self.type_path(str(self.root / "pho"))
        completer = self.edit.completer()
        self.assertIsNotNone(completer)
        popup = completer.popup()
        for _ in range(40):
            if popup.isVisible() and completer.completionCount() == 1:
                break
            QtTest.QTest.qWait(25)
        self.assertTrue(popup.isVisible())
        self.assertEqual(completer.completionCount(), 1)
        index = popup.model().index(0, 0)
        QtTest.QTest.mouseClick(popup.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=popup.visualRect(index).center())
        self.assertEqual(Path(self.edit.text()), self.second)
        self.assertEqual(self.capsule.text(), str(self.first))
        self.enter()
        self.assertEqual(self.capsule.text(), str(self.second))

    def test_enter_submits_the_keyboard_selected_completion(self):
        self.window.load_folder_path(self.first)
        self.type_path(str(self.root / "pho"))
        popup = self.edit.completer().popup()
        for _ in range(40):
            if popup.isVisible():
                break
            QtTest.QTest.qWait(25)
        self.assertTrue(popup.isVisible())
        QtTest.QTest.keyClick(popup, QtCore.Qt.Key.Key_Down)
        self.assertTrue(popup.currentIndex().isValid())
        QtTest.QTest.keyClick(popup, QtCore.Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertFalse(popup.isVisible())
        self.assertEqual(self.capsule.text(), str(self.second))

    def test_path_completion_popup_inherits_the_rounded_card_theme(self):
        for dark in (False, True):
            with self.subTest(dark=dark):
                if dark:
                    self.window.theme_button.click()
                self.type_path(str(self.root / "pho"))
                popup = self.edit.completer().popup()
                for _ in range(40):
                    if popup.isVisible():
                        break
                    QtTest.QTest.qWait(25)
                self.assertTrue(popup.isVisible())
                self.assertTrue(popup.windowFlags() & QtCore.Qt.WindowType.NoDropShadowWindowHint)
                image = popup.grab().toImage()
                self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
                self.assertEqual(image.pixelColor(image.width() - 10, image.height() // 2).name(), get_theme(dark).input_bg)
                popup.hide()

    def test_folder_drop_over_path_bar_loads_folder(self):
        self.assertFalse(self.edit.acceptDrops())
        mime = QtCore.QMimeData()
        mime.setUrls([QtCore.QUrl.fromLocalFile(str(self.second))])
        point = self.edit.mapTo(self.window, self.edit.rect().center())
        action = QtCore.Qt.DropAction.CopyAction
        button = QtCore.Qt.MouseButton.LeftButton
        modifiers = QtCore.Qt.KeyboardModifier.NoModifier
        drag = QtGui.QDragEnterEvent(point, action, mime, button, modifiers)
        self.app.sendEvent(self.window, drag)
        self.assertTrue(drag.isAccepted())
        self.assertTrue(self.capsule.property("dragActive"))
        drop = QtGui.QDropEvent(QtCore.QPointF(point), action, mime, button, modifiers)
        self.app.sendEvent(self.window, drop)
        self.assertTrue(drop.isAccepted())
        self.assertFalse(self.capsule.property("dragActive"))
        self.assertEqual(self.capsule.text(), str(self.second))
