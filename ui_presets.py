"""Controls for picking, saving and deleting local rename presets."""

from __future__ import annotations

from collections.abc import Callable

from PySide6 import QtCore, QtWidgets

from presets import PresetStore
from renamer import RenameOptions
from ui_controls import ModernComboBox


class PresetBar(QtWidgets.QWidget):
    picked = QtCore.Signal(object)

    def __init__(self, store: PresetStore, current_options: Callable[[], RenameOptions]) -> None:
        super().__init__()
        self._store = store
        self._current_options = current_options
        self._presets: dict[str, RenameOptions] = {}
        self._build_ui()
        try:
            self._set_presets(store.load())
        except (OSError, ValueError) as error:
            self.combo.setItemText(0, "预设读取失败")
            self.combo.setToolTip(str(error))

    def _build_ui(self) -> None:
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        label = QtWidgets.QLabel("常用预设")
        label.setObjectName("FieldLabel")
        label.setFixedWidth(76)
        self.combo = ModernComboBox()
        self.combo.setFixedWidth(220)
        self.combo.addItem("选择预设")
        self.combo.setToolTip("选择后立即套用到改名规则和扩展名选项")
        label.setBuddy(self.combo)
        self.combo.activated.connect(self._pick)
        self.combo.currentIndexChanged.connect(self._update_actions)

        self.save_button = QtWidgets.QPushButton("保存当前规则")
        self.save_button.clicked.connect(self._save)
        self.delete_button = QtWidgets.QPushButton("删除选中预设")
        self.delete_button.clicked.connect(self._delete)
        self.delete_button.setEnabled(False)
        for button in (self.save_button, self.delete_button):
            button.setObjectName("SecondaryButton")
            button.setProperty("compact", True)
            button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

        row.addWidget(label)
        row.addWidget(self.combo)
        row.addWidget(self.save_button)
        row.addWidget(self.delete_button)
        row.addStretch(1)

    def _set_presets(self, presets: dict[str, RenameOptions], selected: str | None = None) -> None:
        self._presets = presets
        with QtCore.QSignalBlocker(self.combo):
            self.combo.clear()
            self.combo.addItem("选择预设" if presets else "暂无预设")
            for name in sorted(presets, key=str.casefold):
                self.combo.addItem(name, name)
            self.combo.setCurrentIndex(max(0, self.combo.findData(selected)))
        self.combo.setToolTip("选择后立即套用到改名规则和扩展名选项")
        self._update_actions()

    def _update_actions(self) -> None:
        self.delete_button.setEnabled(self.combo.currentData() is not None)

    def _pick(self, index: int) -> None:
        name = self.combo.itemData(index)
        if name is not None:
            self.picked.emit(self._presets[name])

    def _save(self) -> None:
        name, accepted = QtWidgets.QInputDialog.getText(self, "保存预设", "预设名称")
        if not accepted:
            return
        name = name.strip()
        options = self._current_options()
        try:
            try:
                presets = self._store.save(name, options)
            except FileExistsError:
                answer = QtWidgets.QMessageBox.question(
                    self, "替换预设", f"已存在同名预设“{name}”，是否替换？",
                    defaultButton=QtWidgets.QMessageBox.StandardButton.No,
                )
                if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                    return
                presets = self._store.save(name, options, overwrite=True)
        except (OSError, ValueError) as error:
            QtWidgets.QMessageBox.warning(self, "保存预设失败", str(error))
            return
        self._set_presets(presets, name)

    def _delete(self) -> None:
        name = self.combo.currentData()
        if name is None:
            return
        answer = QtWidgets.QMessageBox.question(
            self, "删除预设", f"是否删除预设“{name}”？",
            defaultButton=QtWidgets.QMessageBox.StandardButton.No,
        )
        if answer != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        try:
            presets = self._store.delete(name)
        except (OSError, ValueError) as error:
            QtWidgets.QMessageBox.warning(self, "删除预设失败", str(error))
            return
        self._set_presets(presets)
