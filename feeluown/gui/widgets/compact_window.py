from PyQt6.QtCore import QT_VERSION, QEvent, QObject, Qt
from PyQt6.QtGui import QGuiApplication

from feeluown.gui.macos_titlebar import MacOSNativeTitlebarMode
from .size_grip import CornerSizeGrip


class CompactWindowFrame(QObject):
    """Temporarily use the player's own header as the window drag area."""

    def __init__(self, widget):
        super().__init__(widget)
        self._widget = widget
        self._drag_offset = None
        self._titlebar: MacOSNativeTitlebarMode | None = None
        self._grip: CornerSizeGrip | None = None
        self._safe_area = False
        if QGuiApplication.platformName() == "cocoa" and QT_VERSION >= 0x060900:
            self._titlebar = MacOSNativeTitlebarMode(widget)
        else:
            self._grip = CornerSizeGrip(widget)
            self._grip.setFixedSize(16, 16)
            self._grip.hide()

    def set_compact(self, compact):
        # Change the QWindow directly. QWidget.setWindowFlags would hide the
        # player and recreate its native window. Keep pinning independent.
        window = self._widget.windowHandle()
        flags = self._widget.windowFlags()
        hint = Qt.WindowType
        if compact:
            self._widget.installEventFilter(self)
            if self._titlebar is not None:
                # Use the safe inset for our header. Keeping a titled Cocoa
                # window preserves native rounded corners and edge resizing.
                attr = Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea
                self._safe_area = self._widget.testAttribute(attr)
                self._widget.setAttribute(attr, False)
                flags = (
                    hint.Window
                    | hint.CustomizeWindowHint
                    | hint.WindowTitleHint
                    | hint.ExpandedClientAreaHint
                    | hint.NoTitleBarBackgroundHint
                )
            else:
                flags |= hint.FramelessWindowHint
        else:
            self._widget.removeEventFilter(self)
            self._drag_offset = None
            if self._titlebar is not None:
                self._titlebar.exit()
                self._widget.setAttribute(
                    Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea,
                    self._safe_area,
                )
        if self._grip is not None:
            self._place_grip()
            self._grip.setVisible(compact)
        window.setFlags(flags | (window.flags() & hint.WindowStaysOnTopHint))
        if compact and self._titlebar is not None:
            # Even an empty Cocoa title can intercept clicks on the expand button.
            self._titlebar.enter()

    def _place_grip(self):
        grip = self._grip
        assert grip is not None
        grip.move(
            self._widget.width() - grip.width(), self._widget.height() - grip.height()
        )
        grip.raise_()

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.Type.Resize and self._grip is not None:
            self._place_grip()
        # Only unhandled presses reach the window, so buttons remain clickable.
        elif kind == QEvent.Type.MouseButtonPress:
            if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 48:
                if not obj.windowHandle().startSystemMove():
                    self._drag_offset = event.globalPosition().toPoint() - obj.pos()
                return True
        elif kind == QEvent.Type.MouseMove and self._drag_offset is not None:
            obj.move(event.globalPosition().toPoint() - self._drag_offset)
            return True
        elif kind == QEvent.Type.MouseButtonRelease:
            self._drag_offset = None
        return False
