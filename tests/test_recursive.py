"""Recursive snapshots, directory-local conflicts, and cross-directory UI state."""

from __future__ import annotations

import os
import stat
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PySide6 import QtCore, QtWidgets

import renamer as r
from ai_config import AiConfigStore
from app import FileRenamerWindow
from app_config import AppStateStore
from ui_confirm import ConfirmRenameDialog
from presets import PresetStore


class RecursiveTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name)
        self.root = self.workspace / "files"
        self.root.mkdir()

    def write(self, relative: str, data: bytes = b"sample") -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def read(self) -> r.FolderContents:
        return r.read_folder(self.root, include_subfolders=True)

    def snapshot(self) -> dict[str, bytes]:
        return {f.path.relative_to(self.root).as_posix(): f.path.read_bytes() for f in self.read().files}

    def test_default_and_recursive_natural_order(self) -> None:
        expected = [self.write(name) for name in ("1.txt", "sub2/2.jpg", "sub2/10.jpg", "sub10/1.jpg")]
        self.assertEqual([f.path for f in r.read_folder(self.root).files], expected[:1])
        recursive = self.read()
        self.assertEqual([f.path for f in recursive.files], expected)
        self.assertEqual(
            [f.path for f in r.sort_files(recursive.files, descending=True, root=self.root)], expected[::-1],
        )
        self.assertEqual(recursive.names_by_parent[self.root / "sub2"]["10.jpg"], 1)

    @unittest.skipUnless(os.name == "nt", "Windows directory junction test")
    def test_junction_is_reserved_without_traversing_it(self) -> None:
        original = self.write("a/1.jpg")
        junction = self.root / "a" / "back"
        subprocess.run(
            ["cmd.exe", "/c", "mklink", "/J", str(junction), str(self.root)],
            capture_output=True, check=True,
        )
        self.addCleanup(junction.rmdir)
        scan = self.read()
        self.assertEqual([f.path for f in scan.files], [original])
        self.assertEqual(scan.names_by_parent[original.parent]["back"], 1)

    def test_symbolic_file_and_directory_are_not_sources(self) -> None:
        original = self.write("a/1.jpg")
        simulated_links = set()
        for relative, target, is_dir in (("linked.jpg", original, False), ("linked-dir", original.parent, True)):
            link = self.root / relative
            try:
                link.symlink_to(target, target_is_directory=is_dir)
            except OSError as error:
                if os.name != "nt" or error.winerror != 1314:
                    raise
                link.touch()
                simulated_links.add(link)
            self.addCleanup(link.unlink)
        lstat = Path.lstat

        def link_stat(path: Path):
            return SimpleNamespace(st_mode=stat.S_IFLNK) if path in simulated_links else lstat(path)

        with patch.object(Path, "lstat", link_stat):
            scan = self.read()
        self.assertEqual([f.path for f in scan.files], [original])
        self.assertEqual(scan.names["linked.jpg"], 1)

    def test_conflicts_are_local_and_hidden_names_remain_reserved(self) -> None:
        first = self.write("a/photo.jpg")
        second = self.write("b/photo.jpg")
        options = r.RenameOptions(r.PREFIX, text="new-")
        self.assertEqual([e.status for e in r.build_preview(self.read(), options)], [r.READY, r.READY])
        self.write("a/NEW-photo.jpg")
        scan = self.read()
        visible = replace(scan, files=tuple(f for f in scan.files if f.path in (first, second)))
        self.assertEqual([e.status for e in r.build_preview(visible, options)], [r.CONFLICT, r.READY])
        manual = {
            f: "merged.jpg" for f in scan.files if f.path.parent == first.parent
        }
        self.assertEqual([e.status for e in r.build_preview(scan, options, manual_names=manual)],
                         [r.CONFLICT, r.CONFLICT, r.READY])

    def test_numbering_and_both_exclusion_formats(self) -> None:
        first = self.write("a/1.jpg")
        self.write("b/1.jpg")
        self.write("b/2.jpg")
        snapshot = self.read()
        options = r.RenameOptions(r.NUMBER, keep_original=False)
        for exclusion in (first, str(first)):
            with self.subTest(exclusion=exclusion):
                entries = r.build_preview(snapshot, options, {exclusion})
                self.assertEqual([e.target_name for e in entries], ["1.jpg", "001.jpg", "002.jpg"])
                self.assertEqual([e.checked for e in entries], [False, True, True])
        self.assertEqual([e.checked for e in r.build_preview(snapshot, options, {"1.jpg"})],
                         [False, False, True])

    def test_batch_undo_redo_and_failure_rollback_across_subfolders(self) -> None:
        self.write("a/1.txt", b"A")
        self.write("b/1.txt", b"B")
        before = self.snapshot()
        options = r.RenameOptions(r.PREFIX, text="new-")
        entries = r.build_preview(self.read(), options)
        plan = r.apply_preview(entries)
        after = {"a/new-1.txt": b"A", "b/new-1.txt": b"B"}
        self.assertEqual(self.snapshot(), after)
        redo = r.undo_rename(plan)
        self.assertEqual(self.snapshot(), before)
        r.undo_rename(r.redo_rename(redo))
        self.assertEqual(self.snapshot(), before)

        move = r._move

        def fail_second_commit(source: Path, target: Path, stamp: r.FileStamp) -> None:
            if target == self.root / "b/new-1.txt":
                raise OSError("test failure")
            move(source, target, stamp)

        with patch.object(r, "_move", fail_second_commit), self.assertRaises(r.RenameTransactionError):
            r.apply_preview(r.build_preview(self.read(), options))
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(list(self.root.rglob(".renamer-*.tmp")))

    def window(self) -> FileRenamerWindow:
        self.qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        window = FileRenamerWindow(
            preset_store=PresetStore(self.workspace / "presets.json"),
            ai_config_store=AiConfigStore(self.workspace / "ai.json"),
            state_store=AppStateStore(self.workspace / "state.json"),
        )
        self.addCleanup(window.close)
        window.load_folder_path(self.root)
        return window

    def test_ui_same_names_selection_manual_edits_and_history(self) -> None:
        first = self.write("a/1.txt", b"A")
        second = self.write("b/1.txt", b"B")
        window = self.window()
        self.assertFalse(window.include_subfolders.isChecked())
        window.include_subfolders.click()
        panel = window.preview_panel
        table = panel.table
        self.assertEqual([table.item(i, 1).text() for i in range(2)], ["a/1.txt", "b/1.txt"])
        table.item(0, 0).setCheckState(QtCore.Qt.CheckState.Unchecked)
        window._refresh_preview()
        self.assertEqual([e.checked for e in window.entries], [False, True])
        table.selectRow(1)
        window._move_selected_file(-1)
        self.assertEqual(panel.selected_path(), second)
        self.assertEqual(window._manual_order, [second, first])
        table.item(0, 2).setText("bad/path.txt")
        window._refresh_preview()
        self.assertEqual(window.entries[0].status, r.INVALID)
        table.item(0, 2).setText("edited.txt")
        window._refresh_preview()
        window._manual_names[window.entries[1].source] = "keep-this-edit.txt"
        with patch.object(ConfirmRenameDialog, "exec", return_value=QtWidgets.QDialog.DialogCode.Accepted):
            window._apply()
        renamed = second.with_name("edited.txt")
        self.assertEqual(panel.selected_path(), renamed)
        self.assertEqual(window._manual_order, [renamed, first])
        self.assertEqual(list(window._manual_names.values()), ["keep-this-edit.txt"])
        window.include_subfolders.click()
        window._undo()
        self.assertTrue(second.exists())
        self.assertTrue(window.redo_button.isEnabled())
        window.include_subfolders.click()
        self.assertEqual(window._manual_order, [second, first])
        self.assertEqual([e.checked for e in window.entries], [True, False])
        window._redo()
        self.assertTrue(renamed.exists())

    def test_permission_error_keeps_selected_folder_and_can_retry_without_recursion(self) -> None:
        first = self.write("top.txt")
        blocked = self.write("blocked/a.txt").parent
        window = self.window()
        iterdir = Path.iterdir

        def simulate_permission(path: Path):
            if path == blocked:
                self.assertEqual(self.qt_app.overrideCursor().shape(), QtCore.Qt.CursorShape.WaitCursor)
                raise PermissionError(13, "Access denied", str(path))
            return iterdir(path)

        with patch.object(Path, "iterdir", simulate_permission), patch("app.show_message") as error:
            window.include_subfolders.click()
            self.assertIsNone(window.contents)
            self.assertIsNone(self.qt_app.overrideCursor())
            self.assertIn(str(blocked), error.call_args.args[3])
            self.assertTrue(error.call_args.kwargs["critical"])
            self.assertEqual(window.folder_input.text(), str(self.root))
            window.include_subfolders.click()
            self.assertEqual([e.source.path for e in window.entries], [first])
        window._set_ai_running_controls(True)
        self.assertFalse(window.include_subfolders.isEnabled())
        window._set_ai_running_controls(False)
        self.assertTrue(window.include_subfolders.isEnabled())

    def test_recursive_ai_error_and_empty_state(self) -> None:
        window = self.window()
        window.include_subfolders.click()
        self.assertIn("已检查所选文件夹及其子文件夹", window.preview_panel.empty_hint.text())
        photo = self.write("a/photo.jpg")
        window.reload_button.click()
        window.rule_panel.set_mode(r.AI_NAME)
        window.ai_session.errors[window.contents.files[0]] = "请求失败"
        window._refresh_preview()
        self.assertEqual(window.entries[0].source.path, photo)
        self.assertIn("a/photo.jpg", window.ai_error_label.text())
