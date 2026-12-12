"""Exercise retry, shortcuts, row actions, and UI state through the window."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from ai_config import AiConfigStore, AiSettings
from app import FileRenamerWindow
from app_config import AppStateStore, WindowState
from presets import PresetStore
from renamer import AI_NAME, FILE_DATE, FIND_REPLACE, PREFIX, RenameOptions
from ui_confirm import ConfirmRenameDialog


class ReleaseExperienceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.files = self.root / "files"
        self.files.mkdir()
        self.state = AppStateStore(self.root / "state.json")
        self.ai = AiConfigStore(self.root / "ai.json")

    def window(self):
        window = FileRenamerWindow(
            state_store=self.state, ai_config_store=self.ai, preset_store=PresetStore(self.root / "presets.json"),
        )
        self.addCleanup(window.close)
        window.show()
        window.activateWindow()
        self.app.processEvents()
        window.load_folder_path(self.files)
        return window

    def pump_until(self, condition):
        for _ in range(100):
            if condition():
                return
            QtTest.QTest.qWait(20)
        self.assertTrue(condition())

    def test_retry_uses_only_visible_checked_existing_failures_and_keeps_other_results(self):
        for filename in ("good.txt", "retry.txt", "unchecked.txt", "hidden.md", "removed.txt", "skipped.txt"):
            (self.files / filename).write_text(filename if filename != "skipped.txt" else "", encoding="utf-8")
        self.ai.save(AiSettings(model="fixture"))
        window = self.window()
        panel = window.rule_panel
        panel.set_options(RenameOptions(AI_NAME))
        window._refresh_preview()
        requests = []

        class MockHttp(QtCore.QObject):
            completed = QtCore.Signal(bytes, str)

            def __init__(self, parent, timeout):
                super().__init__(parent)

            def request(self, url, key, body, *, image_input):
                document = json.loads(body)["messages"][-1]["content"]
                requests.append(document)
                if document != "good.txt" and requests.count(document) == 1:
                    self.completed.emit(b"", "temporary error")
                else:
                    payload = {"choices": [{"message": {"content": "named-" + Path(document).stem}}]}
                    self.completed.emit(json.dumps(payload).encode(), "")

            def cancel(self):
                pass

        with patch("ai_worker.AiHttpClient", MockHttp):
            panel.ai_generate_button.click()
            self.pump_until(lambda: not window.ai_session.running)
            self.assertEqual(len(window.ai_session.suggestions), 1)
            self.assertEqual(len(window.ai_session.skipped), 1)
            self.assertEqual(len(window.ai_session.errors), 4)
            window._excluded_paths.add(self.files / "unchecked.txt")
            (self.files / "removed.txt").unlink()
            filter_button = window.preview_panel.extension_filter
            filter_button.set_selected_extensions({".txt"})
            self.assertTrue(panel.ai_retry_button.isEnabled())
            before = len(requests)
            panel.ai_retry_button.click()
            self.pump_until(lambda: not window.ai_session.running)

        self.assertEqual(requests[before:], ["retry.txt"])
        self.assertEqual(set(window.ai_session.suggestions.values()), {"named-good", "named-retry"})
        self.assertEqual(len(window.ai_session.skipped), 1)
        self.assertEqual(len(window.ai_session.errors), 3)
        self.assertEqual(window.status_label.text(), "处理完成 · 2 条建议 · 1 个跳过 · 3 个失败")

    def test_stop_retry_restores_the_unfinished_failure(self):
        (self.files / "retry.txt").write_text("fixture", encoding="utf-8")
        self.ai.save(AiSettings(model="fixture"))
        window = self.window()
        options = RenameOptions(AI_NAME)
        window.rule_panel.set_options(options)
        window._ai_result_naming = window._ai_naming_key(options)
        source = window.contents.files[0]
        window.ai_session.errors[source] = "original failure"
        requested = []

        class PendingHttp(QtCore.QObject):
            completed = QtCore.Signal(bytes, str)

            def __init__(self, parent, timeout):
                super().__init__(parent)

            def request(self, *args, **kwargs):
                requested.append(True)

            def cancel(self):
                pass

        window._refresh_preview()
        with patch("ai_worker.AiHttpClient", PendingHttp):
            window.rule_panel.ai_retry_button.click()
            try:
                self.pump_until(lambda: bool(requested))
                self.assertNotIn(source, window.ai_session.errors)
            finally:
                window.rule_panel.ai_stop_button.click()
                self.pump_until(lambda: not window.ai_session.running)
        self.assertEqual(window.ai_session.errors[source], "original failure")
        self.assertTrue(window.rule_panel.ai_retry_button.isEnabled())
        self.assertIn("1 个失败", window.status_label.text())

    def test_shortcuts_keep_editor_undo_and_block_refresh_during_cell_edit_and_ai(self):
        (self.files / "one.txt").touch()
        window = self.window()
        undo, redo, refresh = window.undo_button, window.redo_button, window.reload_button
        window.rule_panel.set_options(RenameOptions(PREFIX, text="renamed-"))
        window._refresh_preview()
        with patch.object(ConfirmRenameDialog, "exec", return_value=QtWidgets.QDialog.DialogCode.Accepted):
            window.apply_button.click()
        undo_spy, redo_spy, refresh_spy = (QtTest.QSignalSpy(button.clicked) for button in (undo, redo, refresh))
        key, mod = QtCore.Qt.Key, QtCore.Qt.KeyboardModifier

        window.rule_panel.set_options(RenameOptions(FIND_REPLACE))
        field = window.rule_panel.find_input
        field.setFocus()
        QtTest.QTest.keyClicks(field, "draft")
        QtTest.QTest.keyClick(field, key.Key_Z, mod.ControlModifier)
        self.assertEqual(field.text(), "")
        QtTest.QTest.keyClick(field, key.Key_Y, mod.ControlModifier)
        QtTest.QTest.keyClick(field, key.Key_Z, mod.ControlModifier | mod.ShiftModifier)
        self.assertEqual((undo_spy.count(), redo_spy.count()), (0, 0))

        table = window.preview_panel.table
        table.setCurrentCell(0, 2)
        table.setFocus()
        QtTest.QTest.keyClick(table, key.Key_F2)
        self.assertTrue(window.preview_panel.is_editing())
        editor = self.app.focusWidget()
        QtTest.QTest.keyClick(editor, key.Key_F5)
        self.assertEqual(refresh_spy.count(), 0)
        QtTest.QTest.keyClick(editor, key.Key_Escape)
        self.assertFalse(window.preview_panel.is_editing())
        window.busy = True
        QtTest.QTest.keyClick(table, key.Key_F5)
        QtTest.QTest.keyClick(table, key.Key_Z, mod.ControlModifier)
        self.assertEqual((undo_spy.count(), refresh_spy.count()), (0, 0))
        window.busy = False
        QtTest.QTest.keyClick(table, key.Key_Z, mod.ControlModifier)
        self.assertTrue((self.files / "one.txt").exists())
        QtTest.QTest.keyClick(table, key.Key_Y, mod.ControlModifier)
        self.assertTrue((self.files / "renamed-one.txt").exists())
        QtTest.QTest.keyClick(table, key.Key_Z, mod.ControlModifier)
        QtTest.QTest.keyClick(table, key.Key_Z, mod.ControlModifier | mod.ShiftModifier)
        self.assertTrue((self.files / "renamed-one.txt").exists())
        QtTest.QTest.keyClick(table, key.Key_F5)
        self.assertEqual((undo_spy.count(), redo_spy.count(), refresh_spy.count()), (2, 2, 1))

    def test_context_menu_selects_clicked_row_and_can_restore_manual_name_in_both_themes(self):
        for name in ("one.txt", "two.txt"):
            (self.files / name).touch()
        window = self.window()
        panel = window.preview_panel
        table = panel.table
        viewport = table.viewport()

        def right_click(point):
            event = QtGui.QContextMenuEvent(
                QtGui.QContextMenuEvent.Reason.Mouse, point, viewport.mapToGlobal(point),
            )
            QtCore.QCoreApplication.sendEvent(viewport, event)
            self.app.processEvents()

        for dark in (False, True):
            with self.subTest(dark=dark):
                if dark:
                    window.theme_button.click()
                table.selectRow(0)
                right_click(table.visualItemRect(table.item(1, 1)).center())
                popup = self.app.activePopupWidget()
                self.assertEqual(popup.objectName(), "PreviewFileMenuPopup")
                self.assertEqual(panel.selected_row(), 1)
                self.assertFalse(panel._file_menu_buttons[-1].isEnabled())
                QtTest.QTest.keyClick(self.app.focusWidget(), QtCore.Qt.Key.Key_Escape)
                self.assertFalse(popup.isVisible())
                source = window.entries[1].source
                window._edit_name(source, "manual.txt")
                self.app.processEvents()
                right_click(table.visualItemRect(table.item(1, 1)).center())
                self.assertTrue(panel._file_menu_buttons[-1].isEnabled())
                panel._file_menu_buttons[-1].click()
                self.assertEqual(window.entries[1].target_name, "two.txt")
                self.assertNotIn(source, window._manual_names)
                right_click(QtCore.QPoint(8, viewport.height() - 4))
                self.assertIsNone(self.app.activePopupWidget())

    def test_window_state_merges_with_folder_history_and_restores_on_screen(self):
        self.state.path.write_text(json.dumps({
            "version": 1, "last_folder": str(self.files), "future": "preserve",
        }), encoding="utf-8")
        self.assertEqual(self.state.load_window_state(), WindowState())
        self.state.save_window_state(WindowState(True, 900, 680, True, -30000, 30000))
        self.state.save_last_folder(self.files)
        saved = self.state.load_window_state()
        self.assertEqual(saved, WindowState(True, 900, 680, True, -30000, 30000))
        self.assertEqual(self.state.load_last_folder(), str(self.files))
        self.assertEqual(json.loads(self.state.path.read_text(encoding="utf-8"))["future"], "preserve")
        window = self.window()
        self.assertTrue(window._dark_mode)
        self.assertTrue(window.isMaximized())
        window.showNormal()
        self.app.processEvents()
        self.assertEqual(window.size(), QtCore.QSize(900, 680))
        self.assertTrue(window.screen().availableGeometry().contains(window.geometry().center()))
        window.theme_button.click()
        self.assertFalse(self.state.load_window_state().dark_mode)
        window.resize(920, 690)
        origin = window.pos()
        window.close()
        self.assertEqual(self.state.load_window_state().width, 920)
        self.assertEqual(self.state.load_window_state().height, 690)
        self.assertEqual(self.window().pos(), origin)

    def test_exif_checkbox_round_trips_and_fits_sidebar(self):
        window = self.window()
        window.resize(820, 660)
        for dark in (False, True):
            if dark:
                window.theme_button.click()
            options = RenameOptions(FILE_DATE, date_use_created=True, date_prefer_exif=True)
            window.rule_panel.set_options(options)
            self.app.processEvents()
            box = window.rule_panel.date_prefer_exif
            self.assertTrue(box.isVisible())
            self.assertGreaterEqual(box.width(), box.sizeHint().width())
            self.assertEqual(window.rule_panel.build_options(), options)
