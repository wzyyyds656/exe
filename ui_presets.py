"""Controls for picking, saving and deleting local rename presets."""

from __future__ import annotations

from collections.abc import Callable

from PySide6 import QtCore, QtWidgets

from presets import PresetStore
from renamer import RenameOptions
from ui_controls import ModernComboBox
from ui_dialogs import PresetNameDialog, ThemedDialog, show_message
from ui_theme import ThemePalette


class PresetBar(QtWidgets.QWidget):
    picked = QtCore.Signal(object)

    def __init__(self, store: PresetStore, current_options: Callable[[], RenameOptions], theme: ThemePalette) -> None:
        super().__init__()
        self._store = store
        self._current_options = current_options
        self.set_theme(theme)
        self._presets: dict[str, RenameOptions] = {}
        self._build_ui()
        try:
            self._set_presets(store.load())
        except (OSError, ValueError) as error:
            self.combo.setItemText(0, "预设读取失败")
            self.combo.setToolTip(str(error))

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(4)
        label = QtWidgets.QLabel("常用预设")
        label.setObjectName("FieldLabel")
        self.combo = ModernComboBox()
        self.combo.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo.setMinimumContentsLength(8)
        self.combo.addItem("选择预设")
        label.setBuddy(self.combo)
        self.combo.activated.connect(self._pick)
        self.combo.currentIndexChanged.connect(self._update_actions)

        self.save_button = QtWidgets.QPushButton("保存规则")
        self.save_button.clicked.connect(self._save)
        self.delete_button = QtWidgets.QPushButton("删除预设")
        self.delete_button.clicked.connect(self._delete)
        self.delete_button.setEnabled(False)
        for button in (self.save_button, self.delete_button):
            button.setObjectName("SecondaryButton")
            button.setProperty("compact", True)
            button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

        layout.addWidget(label)
        layout.addWidget(self.combo)
        actions = QtWidgets.QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(self.save_button, 1)
        actions.addWidget(self.delete_button, 1)
        layout.addLayout(actions)

    def _set_presets(self, presets: dict[str, RenameOptions], selected: str | None = None) -> None:
        self._presets = presets
        with QtCore.QSignalBlocker(self.combo):
            self.combo.clear()
            self.combo.addItem("选择预设" if presets else "暂无预设")
            for name in sorted(presets, key=str.casefold):
                self.combo.addItem(name, name)
            self.combo.setCurrentIndex(max(0, self.combo.findData(selected)))
        self.combo.setToolTip("套用改名规则、扩展名选项及 AI 命名风格")
        self._update_actions()

    def _update_actions(self) -> None:
        self.delete_button.setEnabled(self.combo.currentData() is not None)

    def set_theme(self, theme: ThemePalette) -> None:
        self._theme = theme

    def _pick(self, index: int) -> None:
        name = self.combo.itemData(index)
        if name is not None:
            self.picked.emit(self._presets[name])

    def _save(self) -> None:
        dialog = PresetNameDialog(self.window(), self._theme)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            name = dialog.name_edit.text().strip()
        finally:
            dialog.deleteLater()
        options = self._current_options()
        try:
            try:
                presets = self._store.save(name, options)
            except FileExistsError:
                if not self._confirm_change(
                    "替换预设", f"已存在同名预设“{name}”。替换后将使用当前设置。", "确认替换", "replace",
                ):
                    return
                presets = self._store.save(name, options, overwrite=True)
        except (OSError, ValueError) as error:
            show_message(self.window(), self._theme, "保存预设失败", str(error))
            return
        self._set_presets(presets, name)

    def _delete(self) -> None:
        name = self.combo.currentData()
        if name is None:
            return
        if not self._confirm_change(
            "删除预设", f"删除预设“{name}”后无法恢复。", "确认删除", "trash",
        ):
            return
        try:
            presets = self._store.delete(name)
        except (OSError, ValueError) as error:
            show_message(self.window(), self._theme, "删除预设失败", str(error))
            return
        self._set_presets(presets)

    def _confirm_change(self, title: str, message: str, button_text: str, icon: str) -> bool:
        dialog = ThemedDialog(
            self.window(), self._theme, title, message, icon=icon,
            confirm_text=button_text, cancellable=True, caution=True,
        )
        try:
            return dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
        finally:
            dialog.deleteLater()
