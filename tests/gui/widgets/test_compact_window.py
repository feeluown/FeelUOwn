from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtWidgets import QPushButton, QWidget

from feeluown.gui.widgets.compact_window import CompactWindowFrame
from feeluown.gui.widgets.size_grip import CornerSizeGrip


def test_compact_frame_preserves_window_and_pin(qtbot):
    widget = QWidget()
    qtbot.addWidget(widget)
    frame = CompactWindowFrame(widget)
    widget.show()
    window = widget.windowHandle()
    original = window.flags()
    pin = Qt.WindowType.WindowStaysOnTopHint
    frame.set_compact(True)
    assert widget.isVisible() and widget.windowHandle() is window
    assert window.flags() != original
    grip = widget.findChild(CornerSizeGrip)
    if grip is not None:
        assert window.flags() & Qt.WindowType.FramelessWindowHint
        widget.resize(320, 220)
        assert grip.isVisible()
        assert grip.geometry().bottomRight() == widget.rect().bottomRight()
    else:
        assert window.flags() & Qt.WindowType.ExpandedClientAreaHint
        assert not widget.testAttribute(
            Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea
        )

    window.setFlag(pin, True)
    frame.set_compact(False)
    assert window.flags() == original | pin
    assert widget.isVisible() and widget.windowHandle() is window
    if grip is not None:
        assert not grip.isVisible()
    frame.set_compact(True)
    window.setFlag(pin, False)
    frame.set_compact(False)
    assert window.flags() == original


def test_only_unused_header_space_starts_drag(qtbot, mocker):
    widget = QWidget()
    qtbot.addWidget(widget)
    frame = CompactWindowFrame(widget)
    header = QWidget(widget)
    header.setGeometry(0, 0, 320, 48)
    button = QPushButton(header)
    button.setGeometry(0, 0, 40, 32)
    widget.show()
    window = widget.windowHandle()
    move = mocker.patch.object(window, "startSystemMove", return_value=True)
    frame.set_compact(True)
    with qtbot.waitSignal(button.clicked):
        qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    qtbot.mouseClick(widget, Qt.MouseButton.LeftButton, pos=QPoint(70, 72))
    move.assert_not_called()
    qtbot.mouseClick(header, Qt.MouseButton.LeftButton, pos=QPoint(70, 22))
    move.assert_called_once()
    frame.set_compact(False)
    qtbot.mouseClick(header, Qt.MouseButton.LeftButton, pos=QPoint(70, 22))
    move.assert_called_once()
