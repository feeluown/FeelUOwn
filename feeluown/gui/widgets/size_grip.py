from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtWidgets import QSizeGrip
from PyQt6.QtGui import QTextOption, QPainter, QPalette


class CornerSizeGrip(QSizeGrip):
    """A visible resize handle even on platforms without a native grip icon."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = self.palette().color(QPalette.ColorRole.WindowText)
        color.setAlpha(140)
        painter.setPen(color)
        for offset in (4, 8, 12):
            painter.drawLine(self.width() - offset, self.height() - 2,
                             self.width() - 2, self.height() - offset)


class SizeGrip(QSizeGrip):
    def __init__(self, parent=None):
        super().__init__(parent)

    def paintEvent(self, e):
        painter = QPainter(self)
        option = QTextOption()
        option.setAlignment(
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
        )
        painter.drawText(QRectF(self.rect()), "●", option)
