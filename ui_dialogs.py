"""Shared themed surfaces for confirmations, text entry and error messages."""

from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from ui_theme import ThemePalette, themed_icon


class ThemedDialog(QtWidgets.QDialog):
    def __init__(
        self, parent: QtWidgets.QWidget, theme: ThemePalette, title: str, message: str, *,
        icon: str, confirm_text: str, cancellable: bool = False, caution: bool = False,
    ) -> None:
        super().__init__(parent, QtCore.Qt.WindowType.Dialog | QtCore.Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(title)
        self.setAccessibleName(title)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        self.setFixedWidth(460)

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.surface = QtWidgets.QFrame()
        self.surface.setProperty("dialogSurface", True)
        outer.addWidget(self.surface)
        self._content = QtWidgets.QVBoxLayout(self.surface)
        self._content.setContentsMargins(24, 24, 24, 24)
        self._content.setSpacing(16)

        header = QtWidgets.QHBoxLayout()
        header.setSpacing(12)
        self.icon_label = QtWidgets.QLabel()
        self.icon_label.setFixedSize(32, 32)
        foreground = theme.status_problem_fg if caution else theme.primary_bg
        self.icon_label.setPixmap(themed_icon(icon, foreground, theme.secondary_disabled_text, 32).pixmap(
            QtCore.QSize(32, 32), self.devicePixelRatioF()
        ))
        header.addWidget(self.icon_label, 0, QtCore.Qt.AlignmentFlag.AlignTop)

        heading = QtWidgets.QVBoxLayout()
        heading.setSpacing(4)
        self.title_label = QtWidgets.QLabel(title)
        self.title_label.setProperty("dialogTitle", True)
        heading.addWidget(self.title_label)
        self.summary = QtWidgets.QLabel(message)
        self.summary.setObjectName("MutedText")
        self.summary.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.summary.setWordWrap(True)
        heading.addWidget(self.summary)
        header.addLayout(heading, 1)
        self._content.addLayout(header)

        actions = QtWidgets.QHBoxLayout()
        actions.setSpacing(8)
        actions.addStretch()
        if cancellable:
            self.cancel_button = QtWidgets.QPushButton("取消")
            self.cancel_button.setObjectName("SecondaryButton")
            self.cancel_button.setAutoDefault(caution)
            self.cancel_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            self.cancel_button.clicked.connect(self.reject)
            actions.addWidget(self.cancel_button)
        self.confirm_button = QtWidgets.QPushButton(confirm_text)
        self.confirm_button.setObjectName("PrimaryButton")
        self.confirm_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.confirm_button.clicked.connect(self.accept)
        actions.addWidget(self.confirm_button)
        self._content.addLayout(actions)

        if cancellable and caution:
            # Avoid accepting a destructive action until its button is chosen.
            self.cancel_button.setDefault(True)
            self.cancel_button.setFocus()
        else:
            self.confirm_button.setDefault(True)
            self.confirm_button.setFocus()

    def add_content(self, widget: QtWidgets.QWidget) -> None:
        self._content.insertWidget(self._content.count() - 1, widget)


class PresetNameDialog(ThemedDialog):
    def __init__(self, parent: QtWidgets.QWidget, theme: ThemePalette) -> None:
        super().__init__(
            parent, theme, "保存预设", "为当前改名规则和扩展名设置命名。",
            icon="preset-save", confirm_text="保存", cancellable=True,
        )
        self.name_edit = QtWidgets.QLineEdit()
        self.name_edit.setAccessibleName("预设名称")
        self.name_edit.setPlaceholderText("输入预设名称")
        self.name_edit.textChanged.connect(lambda text: self.confirm_button.setEnabled(bool(text.strip())))
        self.add_content(self.name_edit)
        self.confirm_button.setEnabled(False)
        self.name_edit.setFocus()


def show_message(
    parent: QtWidgets.QWidget, theme: ThemePalette, title: str, message: str, *, critical: bool = False,
) -> None:
    long_message = len(message) > 320 or message.count("\n") > 4
    dialog = ThemedDialog(
        parent, theme, title, "" if long_message else message,
        icon="error" if critical else "warning", confirm_text="确定" if critical else "知道了", caution=True,
    )
    if long_message:
        dialog.summary.hide()
        details = QtWidgets.QPlainTextEdit(message)
        details.setObjectName("DialogDetails")
        details.setReadOnly(True)
        details.setAccessibleName("错误详情")
        details.setFixedHeight(120)
        dialog.add_content(details)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()
