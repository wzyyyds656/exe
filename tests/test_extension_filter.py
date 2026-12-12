import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6 import QtCore, QtTest, QtWidgets

from ai_config import AiConfigStore
from app import FileRenamerWindow
from app_config import AppStateStore
from presets import PresetStore
from renamer import AI_NAME, CONFLICT, EXTENSION_REPLACE, NUMBER, PREFIX, READY, RenameOptions
from ui_confirm import ConfirmRenameDialog
from ui_controls import ModernCheckBox
from ui_theme import get_theme


class ExtensionFilterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.folder = root / "files"
        self.folder.mkdir()
        self.window = FileRenamerWindow(
            preset_store=PresetStore(root / "presets.json"),
            ai_config_store=AiConfigStore(root / "ai_config.json"),
            state_store=AppStateStore(root / "app_state.json"),
        )
        self.addCleanup(self.window.close)
        self.panel = self.window.preview_panel
        self.button = self.panel.extension_filter

    def write_files(self, *names):
        for name in names:
            path = self.folder / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.touch()

    def visible_names(self):
        return [entry.source.path.name for entry in self.window.entries]

    def test_trigger_click_toggles_filter_and_next_click_preserves_selection(self):
        self.write_files("a.jpg", "b.png")
        self.window.load_folder_path(self.folder)
        self.window.show()
        self.window.activateWindow()
        self.app.processEvents()
        self.button.set_selected_extensions({".png"})
        changed = QtTest.QSignalSpy(self.panel.filter_changed)
        point = self.button.mapToGlobal(self.button.rect().center())
        for expanded in (True, False, True):
            target = self.app.activePopupWidget() or self.window
            QtTest.QTest.mouseClick(target.windowHandle(), QtCore.Qt.MouseButton.LeftButton, pos=target.mapFromGlobal(point))
            self.app.processEvents()
            self.assertIs(self.app.activePopupWidget(), self.button._popup if expanded else None)
            self.assertEqual(self.button.isDown(), expanded)
            self.assertEqual(self.panel.selected_extensions(), {".png"})
        self.assertEqual(changed.count(), 0)

    def test_invalid_replacement_keeps_table_and_valid_text_reenables_apply(self):
        self.write_files("a.JPG", "b.bin", "hidden.txt")
        self.window.load_folder_path(self.folder)
        self.window.show()
        self.button.set_selected_extensions({".jpg", ".bin"})
        self.window.rule_panel.set_options(RenameOptions(PREFIX, text="new-", extension_mode=EXTENSION_REPLACE))
        for invalid in ("", "b/ad"):
            with self.subTest(extension=invalid):
                self.window.rule_panel.extension_input.setText(invalid)
                self.window._refresh_preview()
                self.assertIs(self.panel.stack.currentWidget(), self.panel.table)
                self.assertTrue(self.panel.table.isVisible())
                self.assertEqual(self.panel.table.rowCount(), 2)
                self.assertEqual([entry.target_name for entry in self.window.entries], ["new-a.JPG", "new-b.bin"])
                self.assertFalse(self.window.apply_button.isEnabled())
                self.assertIn("请输入有效的目标扩展名", self.panel.summary_label.text())
        self.window.theme_button.click()
        self.assertIn("请输入有效的目标扩展名", self.panel.summary_label.text())
        self.window.rule_panel.extension_input.setText(".png")
        QtTest.QTest.qWait(self.window._preview_timer.interval() + 50)
        self.assertTrue(self.window.apply_button.isEnabled())
        self.assertEqual([entry.target_name for entry in self.window.entries], ["new-a.png", "new-b.png"])
        self.assertNotIn("请输入有效的目标扩展名", self.panel.summary_label.text())

    def test_ai_extension_only_preview_keeps_rename_status_when_ai_was_skipped(self):
        self.write_files("a.JPG")
        self.window.load_folder_path(self.folder)
        self.window.rule_panel.set_options(RenameOptions(AI_NAME, extension_mode=EXTENSION_REPLACE, extension="png"))
        self.window.ai_session.skipped[self.window.contents.files[0]] = "测试跳过"
        self.window._refresh_preview()
        self.assertEqual(self.panel.table.item(0, 2).text(), "a.png")
        self.assertEqual(self.panel.table.item(0, 3).text(), READY)
        self.assertEqual(self.panel.table.item(0, 3).toolTip(), "测试跳过")
        self.assertTrue(self.window.apply_button.isEnabled())

    def test_popup_combines_types_and_handles_empty_selection(self):
        self.write_files("a.PNG", "b.jpg", "c.txt", "README")
        self.window.load_folder_path(self.folder)
        self.window.resize(self.window.minimumSize())
        self.window.show()
        self.app.processEvents()
        self.assertEqual(self.button.height(), self.panel.sort_field.height())
        self.assertEqual(self.button.text(), "全部文件")
        self.assertIsNone(self.panel.selected_extensions())

        changed = QtTest.QSignalSpy(self.panel.filter_changed)
        self.button.click()
        popup = QtWidgets.QApplication.activePopupWidget()
        self.assertIsNotNone(popup)
        self.assertEqual(popup.objectName(), "ExtensionFilterPopup")
        image = popup.grab().toImage()
        background = image.pixelColor(image.width() - 6, image.height() // 2)
        self.assertEqual((background.name(), background.alpha()), (get_theme(False).input_bg, 255))
        boxes = {box.text(): box for box in popup.findChildren(ModernCheckBox)}
        self.assertEqual(list(boxes), [".jpg", ".png", ".txt", "无扩展名"])
        for label in (".txt", "无扩展名"):
            QtTest.QTest.mouseClick(boxes[label], QtCore.Qt.MouseButton.LeftButton, pos=boxes[label].rect().center())
            self.assertTrue(popup.isVisible())
        self.assertEqual(changed.count(), 2)
        self.assertEqual(self.panel.selected_extensions(), {".jpg", ".png"})
        self.assertEqual(self.visible_names(), ["a.PNG", "b.jpg"])
        self.assertEqual(self.button.text(), "已选 2 项 (.jpg, .png)")
        self.assertIn(".jpg, .png", self.button.toolTip())

        actions = {button.text(): button for button in popup.findChildren(QtWidgets.QPushButton)}
        actions["清空"].click()
        self.assertEqual(changed.count(), 3)
        self.assertEqual(self.panel.selected_extensions(), set())
        self.assertEqual(self.visible_names(), [])
        self.assertEqual(self.panel.empty_title.text(), "未选类型")
        self.assertEqual(self.panel.summary_label.text(), "筛选出 0 个文件 · 预计修改 0 个")
        self.assertFalse(self.panel.drop_zone.isVisible())
        boxes["无扩展名"].click()
        self.assertEqual(self.panel.selected_extensions(), {""})
        self.assertEqual(self.visible_names(), ["README"])
        boxes["无扩展名"].click()
        boxes[".png"].click()
        self.assertEqual(self.visible_names(), ["a.PNG"])
        self.assertEqual(self.button.text(), "仅 .png")
        actions["全部文件"].click()
        self.assertIsNone(self.panel.selected_extensions())
        self.assertEqual(len(self.visible_names()), 4)
        self.assertTrue(popup.isVisible())
        QtTest.QTest.keyClick(QtWidgets.QApplication.focusWidget(), QtCore.Qt.Key.Key_Escape)
        self.assertFalse(popup.isVisible())

    def test_popup_matches_short_trigger_and_expands_for_long_extensions(self):
        self.write_files("a.png", "b.jpg")
        self.window.load_folder_path(self.folder)
        self.window.show()
        self.window.move(self.window.screen().availableGeometry().topLeft() + QtCore.QPoint(24, 24))
        self.app.processEvents()
        edge = self.button.mapToGlobal(QtCore.QPoint(0, self.button.height() + 4))

        self.button.click()
        popup = self.app.activePopupWidget()
        self.assertIsNotNone(popup)
        self.assertEqual(popup.geometry().topLeft(), edge)
        self.assertEqual(popup.width(), self.button.width())
        self.assertEqual(popup.findChild(QtWidgets.QFrame, "ExtensionFilterSurface").geometry(), popup.rect())
        self.assertTrue(popup.windowFlags() & QtCore.Qt.WindowType.NoDropShadowWindowHint)
        self.assertEqual(popup.grab().toImage().pixelColor(0, 0).alpha(), 0)
        popup.hide()

        self.button.set_extensions({".jpg", "." + "longextension" * 5})
        self.button.click()
        self.assertIs(self.app.activePopupWidget(), popup)
        self.assertEqual(popup.geometry().topLeft(), edge)
        self.assertGreater(popup.width(), self.button.width())

    def test_refresh_recursion_fallback_and_folder_reset(self):
        self.write_files("a.png", "b.jpg", "c.txt", "sub/a.webp", "sub/b.gif")
        self.window.load_folder_path(self.folder)
        self.button.set_selected_extensions({".png", ".jpg"})
        self.write_files("d.bmp")
        self.window.reload_button.click()
        self.assertEqual(self.panel.selected_extensions(), {".png", ".jpg"})

        self.window.include_subfolders.click()
        self.assertEqual(self.panel.selected_extensions(), {".png", ".jpg"})
        self.button.set_selected_extensions({".png", ".webp"})
        self.window.include_subfolders.click()
        self.assertEqual(self.panel.selected_extensions(), {".png"})
        self.assertEqual(self.visible_names(), ["a.png"])

        self.window.include_subfolders.click()
        self.button.set_selected_extensions({".gif", ".webp"})
        self.window.include_subfolders.click()
        self.assertIsNone(self.panel.selected_extensions())
        self.assertEqual(len(self.visible_names()), 4)

        self.button.set_selected_extensions(set())
        self.window.reload_button.click()
        self.assertEqual(self.panel.selected_extensions(), set())
        self.button.set_selected_extensions({".png", ".jpg"})
        other = self.folder.parent / "other"
        other.mkdir()
        for name in ("a.png", "b.jpg", "c.txt"):
            (other / name).touch()
        self.window.load_folder_path(other)
        self.assertIsNone(self.panel.selected_extensions())
        self.assertEqual(self.visible_names(), ["a.png", "b.jpg", "c.txt"])

    def test_rename_preserves_filtered_extensions(self):
        self.write_files("a.jpg", "b.jpg", "ignore.txt")
        self.window.load_folder_path(self.folder)
        self.button.set_selected_extensions({".jpg"})
        self.window.rule_panel.set_options(RenameOptions(PREFIX, text="new-"))
        self.window._refresh_preview()
        with patch.object(ConfirmRenameDialog, "exec", return_value=QtWidgets.QDialog.DialogCode.Accepted):
            self.window.apply_button.click()

        self.assertEqual(self.panel.selected_extensions(), {".jpg"})
        self.assertEqual(self.visible_names(), ["new-a.jpg", "new-b.jpg"])
        self.assertTrue((self.folder / "ignore.txt").exists())

    def test_extension_filter_follows_rename_undo_and_redo(self):
        self.write_files("a.JPG", "b.jpg", "ignore.txt")
        self.window.load_folder_path(self.folder)
        self.button.set_selected_extensions({".jpg"})
        self.window.rule_panel.set_options(RenameOptions(PREFIX, extension_mode=EXTENSION_REPLACE, extension="png"))
        self.window._refresh_preview()
        with patch.object(ConfirmRenameDialog, "exec", return_value=QtWidgets.QDialog.DialogCode.Accepted):
            self.window.apply_button.click()
        self.assertEqual(self.panel.selected_extensions(), {".png"})
        self.assertEqual(self.visible_names(), ["a.png", "b.png"])
        self.assertEqual(self.button.text(), "仅 .png")

        self.window.undo_button.click()
        self.assertEqual(self.panel.selected_extensions(), {".jpg"})
        self.assertEqual(self.visible_names(), ["a.JPG", "b.jpg"])
        self.window.redo_button.click()
        self.assertEqual(self.panel.selected_extensions(), {".png"})
        self.assertEqual(self.visible_names(), ["a.png", "b.png"])

    def test_extension_filter_migrates_only_disappearing_types(self):
        self.write_files("a.jpg", "b.jpg", "c.png", "README", "ignore.txt")
        self.window.load_folder_path(self.folder)
        self.button.set_selected_extensions({".jpg", ".png", ""})
        sources = {entry.source.path.name: entry.source for entry in self.window.entries}
        self.window._edit_name(sources["a.jpg"], "a.webp")
        self.window._edit_name(sources["README"], "README.md")
        self.window._refresh_preview()
        with patch.object(ConfirmRenameDialog, "exec", return_value=QtWidgets.QDialog.DialogCode.Accepted):
            self.window.apply_button.click()

        self.assertEqual(self.panel.selected_extensions(), {".jpg", ".png", ".md"})
        self.assertEqual(self.visible_names(), ["b.jpg", "c.png", "README.md"])
        self.assertTrue((self.folder / "a.webp").exists())
        self.window.undo_button.click()
        self.assertEqual(self.panel.selected_extensions(), {".jpg", ".png", ""})
        self.assertEqual(self.visible_names(), ["a.jpg", "b.jpg", "c.png", "README"])

    def test_confirmation_keys_cancel_or_apply_the_preview(self):
        self.write_files("a.jpg", "unchecked.jpg")
        self.window.load_folder_path(self.folder)
        self.window.rule_panel.set_options(RenameOptions(PREFIX, text="new-"))
        self.panel.table.item(1, 0).setCheckState(QtCore.Qt.CheckState.Unchecked)
        self.window._refresh_preview()

        def exec_with_key(dialog, key):
            self.assertIn("即将重命名 1 个文件", dialog.summary.text())
            self.assertEqual(dialog.preview_table.rowCount(), 1)
            self.assertEqual(dialog.preview_table.item(0, 0).text(), "a.jpg")
            self.assertTrue(dialog.extension_notice.isHidden())
            QtCore.QTimer.singleShot(0, dialog, lambda: QtTest.QTest.keyClick(dialog, key))
            return QtWidgets.QDialog.exec(dialog)

        with patch.object(ConfirmRenameDialog, "exec",
                          lambda dialog: exec_with_key(dialog, QtCore.Qt.Key.Key_Escape)):
            self.window.apply_button.click()
        self.assertTrue((self.folder / "a.jpg").is_file())
        self.assertFalse((self.folder / "new-a.jpg").exists())
        self.assertIsNone(self.window.last_rename)

        with patch.object(ConfirmRenameDialog, "exec",
                          lambda dialog: exec_with_key(dialog, QtCore.Qt.Key.Key_Return)):
            self.window.apply_button.click()
        self.assertFalse((self.folder / "a.jpg").exists())
        self.assertTrue((self.folder / "new-a.jpg").is_file())
        self.assertTrue((self.folder / "unchecked.jpg").is_file())
        self.assertTrue(self.window.undo_button.isEnabled())

    def test_checking_numbering_movement_and_conflicts_use_visible_scope(self):
        self.write_files("1.png", "2.txt", "3.JPG", "4.png", "5.txt")
        self.window.load_folder_path(self.folder)
        hidden_unchecked = self.window.entries[1].source.path
        self.panel.table.item(1, 0).setCheckState(QtCore.Qt.CheckState.Unchecked)
        self.window.rule_panel.set_options(RenameOptions(NUMBER, width=2, keep_original=False))
        self.button.set_selected_extensions({".png", ".jpg"})
        self.panel.clear_all_button.click()
        self.assertEqual([entry.checked for entry in self.window.entries], [False, False, False])
        self.panel.select_all_button.click()
        self.assertEqual([entry.target_name for entry in self.window.entries], ["01.png", "02.JPG", "03.png"])
        self.assertEqual(self.panel.summary_label.text(), "筛选出 3 个文件 · 预计修改 3 个")

        self.panel.table.item(1, 0).setCheckState(QtCore.Qt.CheckState.Unchecked)
        self.window._refresh_preview()
        self.assertEqual([entry.target_name for entry in self.window.entries], ["01.png", "3.JPG", "02.png"])
        self.panel.table.selectRow(2)
        self.panel.move_up_button.click()
        self.assertEqual(self.visible_names(), ["1.png", "4.png", "3.JPG"])
        self.panel.move_up_button.click()
        self.assertEqual(self.visible_names(), ["4.png", "1.png", "3.JPG"])
        self.assertEqual([entry.target_name for entry in self.window.entries], ["01.png", "02.png", "3.JPG"])

        sources = {entry.source.path.name: entry.source for entry in self.window.entries}
        self.window._edit_name(sources["4.png"], "2.txt")
        self.window._edit_name(sources["1.png"], "5.txt")
        self.window._refresh_preview()
        self.assertEqual([entry.status for entry in self.window.entries[:2]], [CONFLICT, CONFLICT])
        self.assertFalse(self.window.apply_button.isEnabled())
        self.button.set_selected_extensions(None)
        self.assertEqual(
            {entry.source.path.name: entry.checked for entry in self.window.entries if entry.source.path.suffix == ".txt"},
            {hidden_unchecked.name: False, "5.txt": True},
        )
