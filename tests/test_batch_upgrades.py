"""Regressions for regex previews, direct file drops, and durable rename batches."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6 import QtCore, QtGui, QtWidgets

from ai_config import AiConfigStore
from app import FileRenamerWindow
from app_config import AppStateStore
from presets import PresetStore
from renamer import CONFLICT, FIND_REPLACE, PREFIX, RenameOptions
from ui_confirm import ConfirmRenameDialog
from ui_controls import ModernCheckBox


class BatchUpgradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = self.root / "files"
        self.folder.mkdir()

    def window(self) -> FileRenamerWindow:
        window = FileRenamerWindow(
            state_store=AppStateStore(self.root / "app_state.json"),
            preset_store=PresetStore(self.root / "presets.json"),
            ai_config_store=AiConfigStore(self.root / "ai_config.json"),
        )
        self.addCleanup(window.close)
        return window

    def apply(self, window: FileRenamerWindow) -> None:
        self.assertTrue(window.apply_button.isEnabled())
        with patch.object(ConfirmRenameDialog, "exec", return_value=QtWidgets.QDialog.DialogCode.Accepted):
            window.apply_button.click()

    def drop(self, window: FileRenamerWindow, paths: list[Path]) -> bool:
        mime_data = QtCore.QMimeData()
        mime_data.setUrls([QtCore.QUrl.fromLocalFile(str(path)) for path in paths])
        point = window.preview_panel.mapTo(window, window.preview_panel.rect().center())
        actions = QtCore.Qt.DropAction.CopyAction | QtCore.Qt.DropAction.MoveAction
        buttons = QtCore.Qt.MouseButton.LeftButton
        modifiers = QtCore.Qt.KeyboardModifier.ShiftModifier
        drag = QtGui.QDragEnterEvent(point, actions, mime_data, buttons, modifiers)
        window.dragEnterEvent(drag)
        if not drag.isAccepted():
            return False
        drop = QtGui.QDropEvent(QtCore.QPointF(point), actions, mime_data, buttons, modifiers)
        window.dropEvent(drop)
        self.assertEqual(drop.dropAction(), QtCore.Qt.DropAction.CopyAction)
        return drop.isAccepted()

    def test_regex_preview_and_preset_use_capture_groups(self) -> None:
        (self.folder / "PHOTO2026.jpg").touch()
        window = self.window()
        window.load_folder_path(self.folder)
        options = RenameOptions(
            FIND_REPLACE, find=r"^(photo)(\d+)$", replacement=r"$2_\1",
            use_regex=True, case_sensitive=False,
        )
        presets = PresetStore(self.root / "presets.json")
        presets.save("照片年份", options)
        window.rule_panel.set_options(presets.load()["照片年份"])
        window._refresh_preview()
        self.assertEqual(window.entries[0].target_name, "2026_PHOTO.jpg")

        for find, replacement, expected in (
            ("(", "$1", "正则表达式无效"),
            ("does-not-match", "$2", "正则替换内容无效"),
        ):
            with self.subTest(find=find):
                window.rule_panel.set_options(RenameOptions(
                    FIND_REPLACE, find=find, replacement=replacement, use_regex=True
                ))
                window._refresh_preview()
                self.assertFalse(window.apply_button.isEnabled())
                self.assertIn(expected, window.preview_panel.empty_hint.text())

    def test_regex_controls_fit_sidebar_and_show_errors_as_plain_text(self) -> None:
        (self.folder / "photo.txt").touch()
        window = self.window()
        window.resize(window.minimumSize())
        window.show()
        window.load_folder_path(self.folder)
        window.rule_panel.set_options(RenameOptions(FIND_REPLACE, find="(", use_regex=True))
        window._refresh_preview()
        for dark in (False, True):
            with self.subTest(dark=dark):
                if dark:
                    window.theme_button.click()
                self.app.processEvents()
                box = window.rule_panel.use_regex_box
                self.assertIsInstance(box, ModernCheckBox)
                self.assertGreaterEqual(box.width(), box.sizeHint().width())
                self.assertTrue(window.rule_panel.rect().contains(box.mapTo(window.rule_panel, box.rect().bottomRight())))
                self.assertEqual(window.preview_panel.empty_hint.textFormat(), QtCore.Qt.TextFormat.PlainText)
                self.assertIn("正则表达式无效", window.preview_panel.empty_hint.text())
                self.assertFalse(window.apply_button.isEnabled())

    def test_invalid_drag_selections_do_not_load_a_partial_scope(self) -> None:
        first = self.folder / "a.txt"
        first.touch()
        other = self.root / "other"
        other.mkdir()
        window = self.window()
        window.load_folder_path(self.folder)
        current = window.contents
        for selection in ([first, self.folder / "missing.txt"], [self.folder, other], [first, other]):
            with self.subTest(selection=selection):
                self.assertFalse(self.drop(window, selection))
                self.assertIs(window.contents, current)
                self.assertIsNone(window._dropped_files)

    @unittest.skipUnless(os.name == "nt", "FileRenamer performs file moves on Windows")
    def test_selected_file_scope_survives_reload_rename_and_undo(self) -> None:
        first = self.folder / "a.txt"
        second = self.folder / "b.txt"
        neighbor = self.folder / "new-a.txt"
        for path in (first, second, neighbor):
            path.write_text(path.name)
        elsewhere = self.root / "other.txt"
        elsewhere.touch()
        window = self.window()
        window.load_folder_path(self.folder)
        window.include_subfolders.setChecked(True)
        self.assertFalse(self.drop(window, [first, elsewhere]))
        self.assertTrue(self.drop(window, [first, second, first]))
        self.assertFalse(window.include_subfolders.isEnabled())
        self.assertEqual([e.source.path for e in window.entries], [first, second])
        window.rule_panel.set_options(RenameOptions(PREFIX, text="new-"))
        window._refresh_preview()
        self.assertEqual(window.entries[0].status, CONFLICT)
        self.assertFalse(window.apply_button.isEnabled())

        window.rule_panel.set_options(RenameOptions(PREFIX, text="renamed-"))
        window._refresh_preview()
        self.apply(window)
        self.assertEqual(neighbor.read_text(), neighbor.name)
        window.reload_button.click()
        self.assertEqual([e.source.path.name for e in window.entries], ["renamed-a.txt", "renamed-b.txt"])
        window.undo_button.click()
        self.assertEqual([e.source.path for e in window.entries], [first, second])
        window.redo_button.click()
        self.assertEqual([e.source.path.name for e in window.entries], ["renamed-a.txt", "renamed-b.txt"])
        window.load_folder_path(self.folder)
        self.assertTrue(window.include_subfolders.isEnabled())
        self.assertEqual(len(window.entries), 3)

    @unittest.skipUnless(os.name == "nt", "FileRenamer performs file moves on Windows")
    def test_history_will_not_replay_a_partial_batch_from_dropped_files(self) -> None:
        first = self.folder / "a.txt"
        second = self.folder / "b.txt"
        renamed_first = self.folder / "renamed-a.txt"
        renamed_second = self.folder / "renamed-b.txt"
        first.touch()
        second.touch()
        window = self.window()
        window.load_folder_path(self.folder)
        window.rule_panel.set_options(RenameOptions(PREFIX, text="renamed-"))
        window._refresh_preview()
        self.apply(window)

        self.assertTrue(self.drop(window, [renamed_first]))
        self.assertFalse(window.undo_button.isEnabled())
        self.assertIn("未拖入的文件", window.undo_button.toolTip())
        with patch("app.show_message") as warning:
            window._undo()
        self.assertEqual(warning.call_args.args[2], "撤销失败")
        self.assertTrue(renamed_first.exists() and renamed_second.exists())

        window.load_folder_path(self.folder)
        self.assertTrue(window.undo_button.isEnabled())
        window.undo_button.click()
        self.assertTrue(first.exists() and second.exists())
        self.assertTrue(self.drop(window, [first]))
        self.assertFalse(window.redo_button.isEnabled())
        with patch("app.show_message") as warning:
            window._redo()
        self.assertEqual(warning.call_args.args[2], "重做失败")
        self.assertTrue(first.exists() and second.exists())

        self.assertTrue(self.drop(window, [first, second]))
        self.assertTrue(window.redo_button.isEnabled())
        window.redo_button.click()
        self.assertTrue(renamed_first.exists() and renamed_second.exists())

    @unittest.skipUnless(os.name == "nt", "FileRenamer performs file moves on Windows")
    def test_two_batches_and_redo_survive_restarting_and_reject_occupied_names(self) -> None:
        original = self.folder / "a.txt"
        original.write_text("original")
        window = self.window()
        window.load_folder_path(self.folder)
        for prefix in ("one-", "two-"):
            window.rule_panel.set_options(RenameOptions(PREFIX, text=prefix))
            window._refresh_preview()
            self.apply(window)
        window.close()

        intermediate = self.folder / "one-a.txt"
        current = self.folder / "two-one-a.txt"
        window = self.window()
        window.load_folder_path(self.folder)
        self.assertTrue(window.undo_button.isEnabled())
        self.assertTrue(current.exists())
        intermediate.write_text("occupant")
        with patch("app.show_message") as warning:
            window.undo_button.click()
        self.assertEqual(warning.call_args.args[2], "撤销失败")
        self.assertEqual(current.read_text(), "original")
        self.assertEqual(intermediate.read_text(), "occupant")
        self.assertTrue(window.undo_button.isEnabled())
        intermediate.unlink()
        window.undo_button.click()
        window.undo_button.click()
        self.assertEqual(original.read_text(), "original")
        self.assertFalse(window.undo_button.isEnabled())
        self.assertTrue(window.redo_button.isEnabled())
        window.close()

        window = self.window()
        window.load_folder_path(self.folder)
        self.assertTrue(window.redo_button.isEnabled())
        window.redo_button.click()
        window.redo_button.click()
        self.assertFalse(window.redo_button.isEnabled())
        self.assertEqual(list(self.folder.iterdir()), [current])
        self.assertEqual(current.read_text(), "original")
