"""The confirmation shown before applying a batch of renames."""

from __future__ import annotations

from html import escape
from pathlib import Path

from PySide6 import QtCore, QtWidgets

from ui_dialogs import ThemedDialog
from ui_theme import ThemePalette


class ConfirmRenameDialog(ThemedDialog):
    def __init__(
        self, parent: QtWidgets.QWidget, theme: ThemePalette, changes: list[tuple[str, str]]
    ) -> None:
        super().__init__(
            parent, theme, "确认执行改名",
            f"即将重命名 {len(changes)} 个文件，完成后可通过底部撤销按钮还原。",
            icon="rename", confirm_text="确认改名", cancellable=True,
        )
        self.surface.setObjectName("ConfirmRenameSurface")
        self.title_label.setObjectName("ConfirmRenameTitle")

        self.extension_notice = QtWidgets.QLabel("注意：本次操作将修改部分文件的扩展名")
        self.extension_notice.setObjectName("ConfirmRenameNotice")
        self.extension_notice.setWordWrap(True)
        self.extension_notice.setVisible(any(Path(old).suffix != Path(new).suffix for old, new in changes))
        self.add_content(self.extension_notice)

        card = QtWidgets.QFrame()
        card.setObjectName("ConfirmRenameCard")
        card_layout = QtWidgets.QVBoxLayout(card)
        card_layout.setContentsMargins(6, 4, 6, 4)
        self.preview_table = self._build_preview(changes)
        card_layout.addWidget(self.preview_table)
        self.add_content(card)

    def _build_preview(self, changes: list[tuple[str, str]]) -> QtWidgets.QTableWidget:
        table = QtWidgets.QTableWidget(len(changes), 3)
        table.setObjectName("ConfirmRenamePreview")
        table.setAccessibleName("改名前后文件名")
        table.setHorizontalHeaderLabels(["原文件名", "变更方向", "新文件名"])
        header = table.horizontalHeader()
        header.hide()
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.Stretch)
        table.setColumnWidth(1, 32)
        table.verticalHeader().hide()
        row_height = max(28, table.fontMetrics().height() + 8)
        table.verticalHeader().setDefaultSectionSize(row_height)
        table.setFixedHeight(row_height * min(len(changes), 6))
        table.setShowGrid(False)
        table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
        table.setWordWrap(False)
        table.setTextElideMode(QtCore.Qt.TextElideMode.ElideMiddle)
        for row, (old, new) in enumerate(changes):
            for column, name in ((0, old), (2, new)):
                item = QtWidgets.QTableWidgetItem(name)
                item.setToolTip(f"<p>{escape(name)}</p>")
                table.setItem(row, column, item)
            arrow = QtWidgets.QTableWidgetItem("→")
            arrow.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            table.setItem(row, 1, arrow)
        return table
