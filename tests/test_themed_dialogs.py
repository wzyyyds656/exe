"""Exercise themed dialogs through preset actions and message presentation."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6 import QtCore, QtTest, QtWidgets

from presets import PresetStore
from renamer import PREFIX, RenameOptions
from ui_dialogs import PresetNameDialog, ThemedDialog, show_message
from ui_presets import PresetBar
from ui_theme import build_stylesheet, get_theme


class ThemedDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = PresetStore(Path(directory.name) / "presets.json")
        self.options = RenameOptions(PREFIX, text="new_")
        self.bar = PresetBar(self.store, lambda: self.options, get_theme(False))
        self.bar.show()
        self.addCleanup(self.bar.close)
        self.app.processEvents()

    def set_theme(self, dark):
        self.theme = get_theme(dark)
        self.bar.setStyleSheet(build_stylesheet(self.theme))
        self.bar.set_theme(self.theme)

    def show_dialog(self, dialog):
        self.assertTrue(dialog.windowFlags() & QtCore.Qt.WindowType.FramelessWindowHint)
        self.assertTrue(dialog.testAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground))
        self.assertEqual(dialog.windowModality(), QtCore.Qt.WindowModality.WindowModal)
        self.assertFalse(dialog.icon_label.pixmap().isNull())
        self.assertEqual(dialog.confirm_button.objectName(), "PrimaryButton")
        dialog.show()
        dialog.activateWindow()
        self.app.processEvents()
        pixel = dialog.surface.grab().toImage().pixelColor(16, 16)
        self.assertEqual((pixel.name(), pixel.alpha()), (self.theme.input_bg, 255))

    def enter_name(self, dialog):
        self.show_dialog(dialog)
        self.assertIs(dialog.focusWidget(), dialog.name_edit)
        self.assertEqual(dialog.cancel_button.text(), "取消")
        self.assertEqual(dialog.confirm_button.text(), "保存")
        self.assertFalse(dialog.confirm_button.isEnabled())
        dialog.name_edit.setText("   ")
        self.assertFalse(dialog.confirm_button.isEnabled())
        dialog.name_edit.setText("  test <&>  ")
        self.assertTrue(dialog.confirm_button.isEnabled())
        QtTest.QTest.keyClick(dialog.name_edit, QtCore.Qt.Key.Key_Return)
        self.assertFalse(dialog.isVisible())
        return dialog.result()

    def test_preset_input_replace_and_delete_in_both_themes(self):
        def enter_name(dialog):
            return self.enter_name(dialog)

        for dark in (False, True):
            with self.subTest(dark=dark):
                self.set_theme(dark)
                original = RenameOptions(PREFIX, text="original_")
                self.options = original
                self.store.path.unlink(missing_ok=True)
                with patch.object(PresetNameDialog, "exec", enter_name):
                    self.bar.save_button.click()
                self.assertEqual(self.store.load(), {"test <&>": original})

                self.options = RenameOptions(PREFIX, text="new_")
                for confirm_text, key in (
                    ("确认替换", QtCore.Qt.Key.Key_Escape),
                    ("确认替换", QtCore.Qt.Key.Key_Return),
                    ("确认删除", QtCore.Qt.Key.Key_Escape),
                    ("确认删除", QtCore.Qt.Key.Key_Return),
                ):
                    def respond(dialog):
                        self.show_dialog(dialog)
                        self.assertIn("test <&>", dialog.summary.text())
                        self.assertEqual(dialog.summary.textFormat(), QtCore.Qt.TextFormat.PlainText)
                        self.assertEqual(dialog.cancel_button.objectName(), "SecondaryButton")
                        self.assertEqual(dialog.confirm_button.text(), confirm_text)
                        self.assertIs(dialog.focusWidget(), dialog.cancel_button)
                        target = dialog.cancel_button
                        if key == QtCore.Qt.Key.Key_Return:
                            QtTest.QTest.keyClick(target, QtCore.Qt.Key.Key_Tab)
                            target = dialog.confirm_button
                            self.assertIs(dialog.focusWidget(), target)
                        QtTest.QTest.keyClick(target, key)
                        self.assertFalse(dialog.isVisible())
                        return dialog.result()

                    with patch.object(ThemedDialog, "exec", respond), patch.object(PresetNameDialog, "exec", enter_name):
                        if confirm_text == "确认替换":
                            self.bar.save_button.click()
                            expected = self.options if key == QtCore.Qt.Key.Key_Return else original
                            self.assertEqual(self.store.load(), {"test <&>": expected})
                        else:
                            self.bar.delete_button.click()
                            expected = {} if key == QtCore.Qt.Key.Key_Return else {"test <&>": self.options}
                            self.assertEqual(self.store.load(), expected)

    def test_message_dialogs_preserve_plain_text_and_dismiss_with_keyboard(self):
        message = "无法读取 C:/资料 & 报告/<文件名>"
        for dark in (False, True):
            self.set_theme(dark)
            for critical, text, key in (
                (False, "知道了", QtCore.Qt.Key.Key_Escape),
                (True, "确定", QtCore.Qt.Key.Key_Return),
            ):
                with self.subTest(dark=dark, critical=critical):
                    titles = []

                    def dismiss(dialog):
                        titles.append(dialog.windowTitle())
                        self.show_dialog(dialog)
                        self.assertEqual(dialog.summary.text(), message)
                        self.assertEqual(dialog.summary.textFormat(), QtCore.Qt.TextFormat.PlainText)
                        self.assertEqual(dialog.confirm_button.text(), text)
                        QtTest.QTest.keyClick(dialog.confirm_button, key)
                        self.assertFalse(dialog.isVisible())
                        return dialog.result()

                    with patch.object(ThemedDialog, "exec", dismiss):
                        show_message(self.bar, self.theme, "读取文件夹失败", message, critical=critical)
                    self.assertEqual(titles, ["读取文件夹失败"])
