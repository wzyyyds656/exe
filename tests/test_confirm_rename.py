"""Layout and theme checks for the batch rename confirmation."""

import unittest

from PySide6 import QtWidgets

from ui_confirm import ConfirmRenameDialog
from ui_theme import build_stylesheet, get_theme


class ConfirmRenameDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_light_and_dark_themes_show_counts_and_extension_notice(self):
        changes = [(f"sub/f{i}.jpg", f"new-{i}.jpg") for i in range(8)]
        changes.append(("sub/a & b.JPG", "a & b.png"))
        for dark in (False, True):
            with self.subTest(dark=dark):
                theme = get_theme(dark)
                parent = QtWidgets.QWidget()
                parent.setStyleSheet(build_stylesheet(theme))
                dialog = ConfirmRenameDialog(parent, theme, changes)
                try:
                    dialog.show()
                    self.app.processEvents()
                    self.assertEqual(dialog.width(), 460)
                    self.assertIn("即将重命名 9 个文件", dialog.summary.text())
                    self.assertTrue(dialog.extension_notice.isVisible())
                    self.assertIn("将修改部分文件的扩展名", dialog.extension_notice.text())
                    self.assertGreater(dialog.preview_table.verticalScrollBar().maximum(), 0)
                    self.assertEqual(dialog.preview_table.rowCount(), 9)
                    self.assertEqual(dialog.preview_table.item(8, 0).text(), "sub/a & b.JPG")
                    self.assertIn("&amp;", dialog.preview_table.item(8, 0).toolTip())
                    self.assertEqual(dialog.preview_table.item(8, 2).text(), "a & b.png")
                    self.assertEqual(dialog.cancel_button.text(), "取消")
                    self.assertEqual(dialog.confirm_button.text(), "确认改名")
                    self.assertTrue(dialog.confirm_button.isDefault())
                    surface = dialog.findChild(QtWidgets.QFrame, "ConfirmRenameSurface")
                    background = surface.grab().toImage().pixelColor(16, 16)
                    self.assertEqual((background.name(), background.alpha()), (theme.input_bg, 255))
                finally:
                    dialog.close()
                    parent.close()
