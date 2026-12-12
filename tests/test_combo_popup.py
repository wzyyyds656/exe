"""Exercise the shared dropdown through Qt mouse and keyboard events."""

import unittest

from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from ui_controls import ModernComboBox
from ui_theme import build_stylesheet, get_theme


class ComboPopupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        self.window = QtWidgets.QWidget()
        self.window.setStyleSheet(build_stylesheet(get_theme(False)))
        self.window.resize(320, 136)
        self.combo = ModernComboBox(self.window)
        self.combo.setGeometry(12, 12, 156, 32)
        self.combo.addItem("第一项", "first")
        self.combo.addItem("第二项", "second")
        self.combo.addItem("第三项", "third")
        self.window.show()
        self.window.activateWindow()
        self.app.processEvents()
        self.addCleanup(self.window.close)

    def open_popup(self, position=None):
        QtTest.QTest.mouseClick(self.combo, QtCore.Qt.MouseButton.LeftButton,
                                pos=position or self.combo.rect().center())
        self.app.processEvents()
        popup = self.app.activePopupWidget()
        self.assertIsNotNone(popup)
        self.assertEqual(popup.objectName(), "ComboBoxPopup")
        self.assertTrue(popup.testAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground))
        self.assertTrue(popup.windowFlags() & QtCore.Qt.WindowType.FramelessWindowHint)
        self.assertTrue(popup.windowFlags() & QtCore.Qt.WindowType.NoDropShadowWindowHint)
        self.assertIs(self.combo.view().window(), popup)
        return popup

    def choose(self, row):
        view = self.combo.view()
        index = self.combo.model().index(row, self.combo.modelColumn(), self.combo.rootModelIndex())
        QtTest.QTest.mouseClick(view.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=view.visualRect(index).center())

    def click_at(self, global_position):
        target = self.app.activePopupWidget() or self.window
        QtTest.QTest.mouseClick(target.windowHandle(), QtCore.Qt.MouseButton.LeftButton,
                                pos=target.mapFromGlobal(global_position))
        self.app.processEvents()

    def test_trigger_click_toggles_popup_and_next_click_reopens_it(self):
        point = self.combo.mapToGlobal(self.combo.rect().center())
        for expanded in (True, False, True):
            self.click_at(point)
            self.assertIs(self.app.activePopupWidget(), self.combo._popup if expanded else None)

    def test_editable_trigger_toggles_and_text_area_still_accepts_mouse_input(self):
        self.combo.setEditable(True)
        line = self.combo.lineEdit()
        arrow = self.combo.mapToGlobal(QtCore.QPoint(self.combo.width() - 8, self.combo.height() // 2))
        for expanded in (True, False, True):
            self.click_at(arrow)
            self.assertIs(self.app.activePopupWidget(), self.combo._popup if expanded else None)

        self.click_at(line.mapToGlobal(line.rect().center()))
        self.assertIsNone(self.app.activePopupWidget())
        self.assertTrue(line.hasFocus())
        line.selectAll()
        QtTest.QTest.keyClicks(line, "edited-model")
        self.assertEqual(self.combo.currentText(), "edited-model")

    def test_mouse_choice_emits_qcombobox_signals_and_uses_same_model(self):
        changed = QtTest.QSignalSpy(self.combo.currentIndexChanged)
        activated = QtTest.QSignalSpy(self.combo.activated)
        text_activated = QtTest.QSignalSpy(self.combo.textActivated)
        popup = self.open_popup()
        self.assertIs(self.combo.view().model(), self.combo.model())
        self.choose(1)
        self.assertFalse(popup.isVisible())
        self.assertEqual(self.combo.currentData(), "second")
        self.assertEqual(changed.count(), 1)
        self.assertEqual(changed.at(0), [1])
        self.assertEqual(activated.at(0), [1])
        self.assertEqual(text_activated.at(0), ["第二项"])
        self.open_popup()
        self.choose(1)
        self.assertEqual(changed.count(), 1)
        self.assertEqual(activated.count(), 2)

    def test_keyboard_navigation_confirms_or_cancels_and_skips_disabled_rows(self):
        self.combo.model().item(1).setEnabled(False)
        self.combo.setFocus()
        QtTest.QTest.keyClick(self.combo, QtCore.Qt.Key.Key_F4)
        popup = self.app.activePopupWidget()
        self.assertIsNotNone(popup)
        view = self.combo.view()
        highlighted = QtTest.QSignalSpy(self.combo.highlighted)
        QtTest.QTest.keyClick(view, QtCore.Qt.Key.Key_Down)
        self.assertEqual(view.currentIndex().row(), 2)
        self.assertEqual(highlighted.at(0), [2])
        self.assertEqual(self.combo.currentIndex(), 0)
        QtTest.QTest.keyClick(view, QtCore.Qt.Key.Key_Escape)
        self.assertFalse(popup.isVisible())
        self.assertEqual(self.combo.currentIndex(), 0)
        self.assertTrue(self.combo.hasFocus())
        self.open_popup()
        QtTest.QTest.keyClick(view, QtCore.Qt.Key.Key_Down)
        QtTest.QTest.keyClick(view, QtCore.Qt.Key.Key_Return)
        self.assertFalse(popup.isVisible())
        self.assertEqual(self.combo.currentIndex(), 2)

    def test_editable_arrow_backfills_even_when_choosing_current_index(self):
        self.combo.setEditable(True)
        self.combo.setInsertPolicy(QtWidgets.QComboBox.InsertPolicy.NoInsert)
        line = self.combo.lineEdit()
        QtTest.QTest.mouseClick(line, QtCore.Qt.MouseButton.LeftButton)
        line.selectAll()
        QtTest.QTest.keyClicks(line, "typed-model")
        self.assertEqual(self.combo.currentText(), "typed-model")
        self.assertIsNone(self.app.activePopupWidget())
        arrow = QtCore.QPoint(self.combo.width() - 8, self.combo.height() // 2)
        changed = QtTest.QSignalSpy(self.combo.currentIndexChanged)
        activated = QtTest.QSignalSpy(self.combo.activated)
        popup = self.open_popup(arrow)
        self.choose(0)
        self.assertFalse(popup.isVisible())
        self.assertEqual(line.text(), "第一项")
        self.assertEqual(changed.count(), 0)
        self.assertEqual(activated.at(0), [0])
        self.open_popup(arrow)
        self.choose(2)
        self.assertEqual(line.text(), "第三项")
        self.assertEqual(changed.at(0), [2])
        self.assertEqual(activated.at(1), [2])

    def test_compact_dropdown_aligns_left_and_grows_only_to_the_right(self):
        self.combo.setProperty("previewFilter", True)
        self.combo.setFixedWidth(94)
        self.window.move(self.window.screen().availableGeometry().topLeft() + QtCore.QPoint(40, 40))
        self.app.processEvents()
        expected_top_left = self.combo.mapToGlobal(QtCore.QPoint(0, self.combo.height() + 4))

        popup = self.open_popup()
        self.assertEqual(popup.geometry().topLeft(), expected_top_left)
        self.assertEqual(popup.width(), self.combo.width())
        self.assertEqual(popup.findChild(QtWidgets.QFrame, "ComboBoxSurface").geometry(), popup.rect())
        self.combo.hidePopup()

        self.combo.addItem("较长的选项 " * 5)
        popup = self.open_popup()
        self.assertEqual(popup.geometry().topLeft(), expected_top_left)
        self.assertGreater(popup.width(), self.combo.width())

    def test_theme_screen_clamping_and_scroll(self):
        self.combo.addItem("较长的选项 " * 20)
        self.combo.addItems([f"模型 {i}" for i in range(32)])
        self.combo.setMaxVisibleItems(6)
        screen = self.window.screen().availableGeometry()
        self.window.move(screen.right() - self.window.width(), screen.bottom() - self.window.height() + 64)
        for dark in (False, True):
            with self.subTest(dark=dark):
                theme = get_theme(dark)
                self.window.setStyleSheet(build_stylesheet(theme))
                popup = self.open_popup()
                self.assertTrue(screen.contains(popup.geometry()))
                self.assertEqual(popup.geometry().bottom() + 5, self.combo.mapToGlobal(QtCore.QPoint()).y())
                self.assertEqual(popup.geometry().right(), screen.right())
                self.assertLess(popup.x(), self.combo.mapToGlobal(QtCore.QPoint()).x())
                self.assertGreater(popup.width(), self.combo.width())
                self.assertGreater(self.combo.view().verticalScrollBar().maximum(), 0)
                image = popup.grab().toImage()
                ratio = image.devicePixelRatio()
                self.assertEqual(image.pixelColor(round(3 * ratio), image.height() // 2).name(), theme.input_bg)
                self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
                colored = image.pixelColor(round(11 * ratio), round(12 * ratio)).name()
                self.assertEqual(colored, theme.table_selected_bg)
                self.combo.hidePopup()

    def test_custom_view_and_model_share_qcombobox_item_data(self):
        view = QtWidgets.QListView()
        self.combo.setView(view)
        model = QtGui.QStandardItemModel(self.combo)
        model.appendRow(QtGui.QStandardItem("替换条目"))
        self.combo.setModel(model)
        self.combo.setItemData(0, "custom")
        popup = self.open_popup()
        self.assertIs(self.combo.view(), view)
        self.assertIs(view.model(), model)
        self.choose(0)
        self.assertFalse(popup.isVisible())
        self.assertEqual(self.combo.currentText(), "替换条目")
        self.assertEqual(self.combo.currentData(), "custom")
