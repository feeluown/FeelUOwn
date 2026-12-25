from datetime import date

import pytest
from PyQt6.QtCore import QEvent, Qt, QTime
from PyQt6.QtGui import QColor, QHelpEvent, QImage, QPainter, QPalette
from PyQt6.QtWidgets import QToolTip, QWidget

from feeluown.gui import festival
from feeluown.gui.components.btns import MediaButtonsV2
from feeluown.gui.widgets.festival import Celebration, FestivalGreeting
from feeluown.gui.widgets.magicbox import MagicBox
from feeluown.gui.widgets.progress_slider import MainProgressSlider
from feeluown.gui.widgets.sidebar_icons import collection_pixel_colors
from feeluown.player import State


@pytest.fixture(autouse=True)
def today(monkeypatch, mocker):
    monkeypatch.delenv("FEELUOWN_NEW_YEAR", raising=False)
    monkeypatch.delenv("FEELUOWN_FESTIVAL", raising=False)
    monkeypatch.setattr(festival, "current", None)
    clock = mocker.patch.object(festival, "date").today
    clock.return_value = date(2026, 12, 25)
    return clock


@pytest.mark.parametrize("before, after, expected", [
    (date(2026, 12, 24), date(2026, 12, 25), festival.CHRISTMAS),
    (date(2026, 12, 25), date(2026, 12, 26), None),
    (date(2026, 12, 31), date(2027, 1, 1), festival.NEW_YEAR),
    (date(2027, 1, 1), date(2027, 1, 2), None),
])
def test_timer_switches_at_midnight(qtbot, today, mocker, before, after, expected):
    clock = mocker.patch.object(festival, "QTime").currentTime
    today.return_value = before
    clock.return_value = QTime(23, 59, 59, 980)
    timer = festival.FestivalTimer(None)
    midnight = mocker.Mock()
    timer.midnight.connect(midnight)
    assert timer.interval() == 20
    with qtbot.waitSignal(timer.changed, timeout=1000):
        today.return_value = after
        clock.return_value = QTime(0, 0)
    assert timer.isActive()
    assert timer.interval() == 60_000
    assert festival.current == expected
    assert midnight.called == (expected == festival.NEW_YEAR)


def test_timer_rechecks_on_activation_and_respects_preview(qapp, today, mocker):
    timer = festival.FestivalTimer(None)
    changed = mocker.Mock()
    timer.changed.connect(changed)
    today.return_value = date(2027, 1, 1)
    qapp.applicationStateChanged.emit(Qt.ApplicationState.ApplicationActive)
    changed.assert_called_once_with()
    assert festival.current == festival.NEW_YEAR

    timer.preview = festival.NEW_YEAR
    timer.sync()
    today.return_value = date(2027, 1, 2)
    qapp.applicationStateChanged.emit(Qt.ApplicationState.ApplicationActive)
    assert not timer.isActive()
    changed.assert_called_once_with()
    timer.preview = None
    timer.sync()
    assert timer.isActive()
    assert changed.call_count == 2


def test_first_foreground_only(qtbot, qapp, mocker, today):
    window = QWidget()
    qtbot.addWidget(window)
    timer = festival.FestivalTimer(window)
    played = mocker.Mock()
    timer.celebrate.connect(played)
    qapp.processEvents()
    played.assert_not_called()
    assert timer.last_shown is None
    mocker.patch.object(window, "isActiveWindow", return_value=True)
    window.showMinimized()
    qapp.processEvents()
    played.assert_not_called()
    window.showNormal()
    qtbot.waitUntil(lambda: played.call_count == 1)
    assert timer.last_shown == "2026-12-25"

    window.hide()
    window.show()
    timer.set_enabled(False)
    assert festival.current is None and not timer.isActive()
    timer.set_enabled(True)
    qapp.processEvents()
    played.assert_called_once_with(festival.CHRISTMAS)

    today.return_value = date(2027, 1, 1)
    timer.sync()
    qtbot.waitUntil(lambda: played.call_count == 2)
    assert timer.last_shown == "2027-01-01"


def test_background_rollover_waits_for_activation(qtbot, qapp, today, mocker):
    window = QWidget()
    qtbot.addWidget(window)
    active = mocker.patch.object(window, "isActiveWindow", return_value=False)
    today.return_value = date(2026, 12, 24)
    timer = festival.FestivalTimer(window)
    played = mocker.Mock()
    timer.celebrate.connect(played)
    window.show()
    today.return_value = date(2026, 12, 25)
    timer.sync()
    qapp.processEvents()
    played.assert_not_called()
    active.return_value = True
    qapp.sendEvent(window, QEvent(QEvent.Type.WindowActivate))
    qtbot.waitUntil(lambda: played.call_count == 1)


def test_no_replay_after_restart(qtbot, qapp, mocker):
    window = QWidget()
    qtbot.addWidget(window)
    mocker.patch.object(window, "isActiveWindow", return_value=True)
    timer = festival.FestivalTimer(window)
    timer.last_shown = "2026-12-25"
    played = mocker.Mock()
    timer.celebrate.connect(played)
    window.show()
    qapp.processEvents()
    played.assert_not_called()


def test_preview_overrides_and_restores_calendar(qtbot, today, monkeypatch):
    monkeypatch.setenv("FEELUOWN_NEW_YEAR", "1")
    timer = festival.FestivalTimer(None)
    assert festival.current == festival.NEW_YEAR
    greeting = FestivalGreeting()
    qtbot.addWidget(greeting)
    timer.changed.connect(greeting.refresh)
    greeting.refresh()
    assert "2027" in greeting.accessibleName()
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Text, QColor("black"))
    for preview, expected in [
        ("off", None), (None, festival.CHRISTMAS), ("new-year", festival.NEW_YEAR)
    ]:
        timer.preview = preview
        timer.sync()
        assert festival.current == expected
        assert bool(greeting.accessibleName()) == bool(expected)
        colors = collection_pixel_colors("vinyl", palette=palette)
        assert (colors["x"].saturation() > 0) == bool(expected)


def test_magicbox_replays_without_changing_the_day(qtbot, app_mock):
    window = QWidget()
    qtbot.addWidget(window)
    box = MagicBox(app_mock, window)
    assert "> snow" not in box.toolTip() and "> fireworks" not in box.toolTip()
    animation = Celebration(window)
    origin = window.rect().center()
    box.celebration_requested.connect(lambda day: animation.start(day, origin))
    assert festival.current is None
    qtbot.keyClicks(box, "> snow")
    qtbot.keyClick(box, Qt.Key.Key_Return)
    assert animation.day == festival.CHRISTMAS
    animation.timeline.setCurrentTime(1200)
    qtbot.keyClick(box, Qt.Key.Key_Return)
    assert animation.timeline.currentTime() == 0
    assert festival.current is None

    festival.current = festival.CHRISTMAS
    qtbot.keyClicks(box, "> fireworks")
    qtbot.keyClick(box, Qt.Key.Key_Return)
    assert animation.day == festival.NEW_YEAR
    assert festival.current == festival.CHRISTMAS
    app_mock.browser.goto.assert_not_called()
    app_mock.playlist.play_model.assert_not_called()

    app_mock.browser.local_storage = {}
    qtbot.keyClicks(box, "> snow patrol")
    qtbot.keyClick(box, Qt.Key.Key_Return)
    app_mock.browser.goto.assert_called_once_with(
        page="/search", query={"q": "> snow patrol"}
    )


def test_midnight_star_tracks_song_not_seek(qtbot, qapp, app_mock, mocker):
    slider = MainProgressSlider(app_mock)
    qtbot.addWidget(slider)
    slider.update_total(244)
    app_mock.player.state = State.paused
    slider.mark_midnight()
    assert slider._midnight is None
    app_mock.player.state = State.playing
    app_mock.player.position = 137.5
    slider.mark_midnight()
    slider.update_progress(169)
    assert slider._midnight == 137
    point = slider.handle_center(137)
    assert point.x() < slider.handle_center().x()
    show = mocker.patch.object(QToolTip, "showText")
    qapp.sendEvent(slider, QHelpEvent(QEvent.Type.ToolTip, point, point))
    assert "02:17" in show.call_args.args[1]
    assert "2027" in show.call_args.args[1]
    slider.on_media_changed(None)
    assert slider._midnight is None
    assert app_mock.player.position == 137.5
    app_mock.player.resume.assert_not_called()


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
def test_festival_controls(qtbot, app_mock, dark):
    festival.current = festival.NEW_YEAR
    controls = MediaButtonsV2(app_mock)
    qtbot.addWidget(controls)
    assert _button_colors(controls.pp_btn)[0] == QColor("black")
    controls.setup_festival_colors()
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
    festival.current = festival.CHRISTMAS
    assert _button_colors(play)[0] != coral
    festival.current = None
    assert _button_colors(play)[0] == QColor("black")
