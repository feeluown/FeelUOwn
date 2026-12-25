from datetime import date

import pytest
from PyQt6.QtCore import Qt, QTime
from PyQt6.QtGui import QColor, QImage, QPainter, QPalette

from feeluown.gui import new_year
from feeluown.gui.components.btns import MediaButtonsV2
from feeluown.gui.widgets.sidebar_icons import collection_pixel_colors


@pytest.mark.parametrize("before, after", [
    (date(2026, 12, 31), date(2027, 1, 1)),
    (date(2027, 1, 1), date(2027, 1, 2)),
])
def test_timer_switches_at_midnight(qtbot, monkeypatch, mocker, before, after):
    monkeypatch.setattr(new_year, "preview", None)
    today = mocker.patch.object(new_year, "date").today
    clock = mocker.patch.object(new_year, "QTime").currentTime
    today.return_value = before
    clock.return_value = QTime(23, 59, 59, 980)
    timer = new_year.NewYearTimer(None)
    assert timer.interval() == 20
    with qtbot.waitSignal(timer.changed, timeout=1000):
        today.return_value = after
        clock.return_value = QTime(0, 0)
    assert timer.isActive()
    assert timer.interval() == 60_000


def test_timer_rechecks_on_activation_and_respects_preview(qapp, monkeypatch, mocker):
    monkeypatch.setattr(new_year, "preview", None)
    today = mocker.patch.object(new_year, "date").today
    today.return_value = date(2026, 12, 31)
    timer = new_year.NewYearTimer(None)
    changed = mocker.Mock()
    timer.changed.connect(changed)

    today.return_value = date(2027, 1, 1)
    qapp.applicationStateChanged.emit(Qt.ApplicationState.ApplicationActive)
    changed.assert_called_once_with()

    new_year.preview = True
    timer.sync()
    today.return_value = date(2027, 1, 2)
    qapp.applicationStateChanged.emit(Qt.ApplicationState.ApplicationActive)
    assert not timer.isActive()
    changed.assert_called_once_with()

    new_year.preview = None
    timer.sync()
    assert timer.isActive()
    assert changed.call_count == 2


def test_preview_overrides_and_restores_calendar(qapp, monkeypatch, mocker):
    today = mocker.patch.object(new_year, "date").today
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Text, QColor("black"))
    for day, preview, festive in [
        (1, False, False), (1, None, True), (2, True, True), (2, None, False)
    ]:
        today.return_value = date(2027, 1, day)
        monkeypatch.setattr(new_year, "preview", preview)
        colors = collection_pixel_colors("vinyl", palette=palette)
        assert (colors["x"].saturation() > 0) == festive
        assert (new_year.sunrise_color("play", palette, False) is not None) == festive


def _button_colors(button):
    # Paint onto an image because widget paint events are disabled under pytest.
    # Keep enough precision for the translucent hover tint.
    image = QImage(button.size(), QImage.Format.Format_RGBA64_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    with QPainter(image) as painter:
        painter.setPen(QColor("black"))
        button._prepare_painter(painter)
        return painter.pen().color(), image.pixelColor(image.rect().center())


@pytest.mark.parametrize("dark", [False, True])
def test_sunrise_controls(qtbot, app_mock, monkeypatch, dark):
    monkeypatch.setattr(new_year, "preview", True)
    controls = MediaButtonsV2(app_mock)
    qtbot.addWidget(controls)
    assert _button_colors(controls.pp_btn)[0] == QColor("black")
    controls.setup_sunrise()
    palette = controls.palette()
    palette.setColor(QPalette.ColorRole.Window, QColor("black" if dark else "white"))
    previous, play, following = controls.previous_btn, controls.pp_btn, controls.next_btn
    for button in (previous, play, following):
        button.setPalette(palette)
    group = play.parentWidget()
    hover = Qt.WidgetAttribute.WA_UnderMouse
    assert _button_colors(previous)[0] == _button_colors(following)[0] == QColor("black")
    coral = _button_colors(play)[0]
    assert coral.name() == ("#ff9073" if dark else "#cd4b2c")

    group.setAttribute(hover, True)
    following.setAttribute(hover, True)
    play.setChecked(True)
    assert _button_colors(play)[0] == coral
    assert _button_colors(previous)[0].name() == ("#b79bf9" if dark else "#8059b4")
    assert _button_colors(previous)[1].alpha() == 0
    gold, tint = _button_colors(following)
    assert gold.name() == ("#f3be6a" if dark else "#b87400")
    assert tint.name() == gold.name()
    assert tint.alphaF() == pytest.approx(0.12, abs=0.003)

    following.setAttribute(hover, False)
    group.setAttribute(hover, False)
    assert _button_colors(following)[0] == QColor("black")
    monkeypatch.setattr(new_year, "preview", False)
    assert _button_colors(play)[0] == QColor("black")
