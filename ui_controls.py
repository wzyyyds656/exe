"""Reusable themed PySide6 input controls."""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from ui_theme import ThemePalette


class ModernComboBox(QtWidgets.QComboBox):
    """Draw the dropdown chevron over the themed combo box."""

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        super().paintEvent(event)
        option = QtWidgets.QStyleOptionComboBox()
        self.initStyleOption(option)
        arrow = self.style().subControlRect(
            QtWidgets.QStyle.ComplexControl.CC_ComboBox,
            option,
            QtWidgets.QStyle.SubControl.SC_ComboBoxArrow,
            self,
        )
        center = QtCore.QRectF(arrow).center()
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        pen = QtGui.QPen(option.palette.color(QtGui.QPalette.ColorRole.ButtonText), 1.5)
        pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        path = QtGui.QPainterPath()
        path.moveTo(center.x() - 3.5, center.y() - 1.5)
        path.lineTo(center.x(), center.y() + 2.0)
        path.lineTo(center.x() + 3.5, center.y() - 1.5)
        painter.drawPath(path)


class ModernCheckBox(QtWidgets.QCheckBox):
    """Custom-painted checkbox with crisp rounded box and drawn checkmark."""

    def __init__(self, text: str, theme: ThemePalette, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._theme = theme
        self._hovered = False
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

    def set_theme(self, theme: ThemePalette) -> None:
        self._theme = theme
        self.update()

    def enterEvent(self, event: QtGui.QEnterEvent) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QtCore.QEvent) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def sizeHint(self) -> QtCore.QSize:
        metrics = self.fontMetrics()
        text_width = metrics.horizontalAdvance(self.text())
        return QtCore.QSize(26 + text_width, max(24, metrics.height() + 6))

    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)

        box_size = 18
        box_y = (self.height() - box_size) / 2.0
        box_rect = QtCore.QRectF(1.0, box_y, box_size, box_size)

        if self.isChecked():
            fill = QtGui.QColor(self._theme.primary_hover if self._hovered else self._theme.primary_bg)
            border = fill
        else:
            fill = QtGui.QColor(self._theme.checkbox_bg)
            border = QtGui.QColor(self._theme.primary_bg if self._hovered else self._theme.checkbox_border)

        painter.setPen(QtGui.QPen(border, 1.5))
        painter.setBrush(fill)
        painter.drawRoundedRect(box_rect, 4.5, 4.5)

        if self.isChecked():
            check_pen = QtGui.QPen(QtGui.QColor("#ffffff"), 2.0)
            check_pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
            check_pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
            painter.setPen(check_pen)
            path = QtGui.QPainterPath()
            path.moveTo(box_rect.left() + 4.3, box_rect.top() + 9.2)
            path.lineTo(box_rect.left() + 7.6, box_rect.top() + 12.6)
            path.lineTo(box_rect.left() + 13.7, box_rect.top() + 5.7)
            painter.drawPath(path)

        text_rect = QtCore.QRectF(box_size + 9.0, 0.0, self.width() - box_size - 9.0, float(self.height()))
        painter.setPen(QtGui.QColor(self._theme.text_primary))
        painter.setFont(self.font())
        painter.drawText(
            text_rect,
            int(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter),
            self.text(),
        )


class ModernNumberStepper(QtWidgets.QFrame):
    """Numeric input with crisp minus/plus buttons and keyboard/wheel support."""

    valueChanged = QtCore.Signal(int)

    def __init__(
        self,
        minimum: int,
        maximum: int,
        value: int,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("StepperBox")
        self.setFixedHeight(34)

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(3, 2, 3, 2)
        layout.setSpacing(2)

        self.minus_button = QtWidgets.QToolButton()
        self.minus_button.setObjectName("StepperButton")
        self.minus_button.setText("−")
        self.minus_button.setFixedSize(26, 26)
        self.minus_button.setAutoRepeat(True)
        self.minus_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.minus_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

        self.spin = QtWidgets.QSpinBox()
        self.spin.setObjectName("StepperSpin")
        self.spin.setButtonSymbols(QtWidgets.QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.spin.setRange(minimum, maximum)
        self.spin.setValue(value)
        self.spin.setFrame(False)
        self.spin.installEventFilter(self)

        self.plus_button = QtWidgets.QToolButton()
        self.plus_button.setObjectName("StepperButton")
        self.plus_button.setText("+")
        self.plus_button.setFixedSize(26, 26)
        self.plus_button.setAutoRepeat(True)
        self.plus_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.plus_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

        layout.addWidget(self.minus_button)
        layout.addWidget(self.spin, 1)
        layout.addWidget(self.plus_button)

        self.minus_button.clicked.connect(lambda: self._step(-1))
        self.plus_button.clicked.connect(lambda: self._step(1))
        self.spin.valueChanged.connect(self._on_value_changed)
        self._sync_buttons(value)

    def _step(self, delta: int) -> None:
        if delta < 0:
            self.spin.stepDown()
        else:
            self.spin.stepUp()
        if not self.spin.hasFocus():
            self.spin.lineEdit().deselect()

    def _on_value_changed(self, value: int) -> None:
        self._sync_buttons(value)
        if not self.spin.hasFocus():
            self.spin.lineEdit().deselect()
        self.valueChanged.emit(value)

    def _sync_buttons(self, value: int) -> None:
        self.minus_button.setEnabled(value > self.spin.minimum())
        self.plus_button.setEnabled(value < self.spin.maximum())

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if watched is self.spin:
            if event.type() == QtCore.QEvent.Type.FocusIn:
                self._set_focused(True)
            elif event.type() == QtCore.QEvent.Type.FocusOut:
                self._set_focused(False)
        return super().eventFilter(watched, event)

    def _set_focused(self, focused: bool) -> None:
        self.setProperty("focused", focused)
        self.style().unpolish(self)
        self.style().polish(self)

    def value(self) -> int:
        return self.spin.value()

    def setValue(self, value: int) -> None:
        self.spin.setValue(value)
