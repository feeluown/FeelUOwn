import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QWidget

from feeluown.cli.install import ICONS_DIR
from feeluown.gui import tray as tray_module
from feeluown.gui.components.desktop_radio import DesktopRadioCard
from feeluown.i18n import t
from feeluown.player import CuratedRadio, State
from feeluown.utils.dispatch import Signal


@pytest.fixture
def lyric_window(qtbot, app_mock):
    window = QWidget()
    qtbot.addWidget(window)
    app_mock.ui.lyric_window = window
    return window


@pytest.mark.parametrize("is_macos", [True, False])
def test_tray_opens_mini_player(app_mock, lyric_window, monkeypatch, is_macos):
    monkeypatch.setattr(tray_module, "IS_MACOS", is_macos)
    tray = tray_module.Tray(app_mock, parent=lyric_window)
    action = next(
        action for action in tray.contextMenu().actions()
        if action.text() == t("tray-show-mini")
    )
    app_mock.isMinimized.return_value = False
    action.trigger()
    app_mock.show.assert_called_once()
    app_mock.ui.nowplaying_overlay.open_compact.assert_called_once()
    app_mock.raise_.assert_called_once()
    app_mock.activateWindow.assert_called_once()

    # A second request must show the player, never toggle the window off.
    app_mock.isMinimized.return_value = True
    tray._app_old_state = Qt.WindowState.WindowMaximized
    action.trigger()
    app_mock.setWindowState.assert_called_once_with(Qt.WindowState.WindowMaximized)
    assert app_mock.ui.nowplaying_overlay.open_compact.call_count == 2
    app_mock.hide.assert_not_called()


@pytest.mark.parametrize("is_macos", [True, False])
def test_tray_and_menu_icons_follow_theme(app_mock, lyric_window, monkeypatch, is_macos):
    monkeypatch.setattr(tray_module, "IS_MACOS", is_macos)
    app_mock.theme_mgr.theme_changed = Signal()
    tray = tray_module.Tray(app_mock, parent=lyric_window)
    status = tray.contextMenu().actions()[0]
    # Exercise the bundled icons even when a system icon theme is installed.
    monkeypatch.setattr(QIcon, "fromTheme", lambda name, fallback: fallback)

    app_mock.theme_mgr.get_icon.return_value = str(ICONS_DIR / "tray-light.png")
    tray.initialize()
    light = tray.icon()
    assert not light.isNull()
    assert light.isMask() == is_macos
    assert status.icon().cacheKey() == light.cacheKey()

    app_mock.theme_mgr.get_icon.return_value = str(ICONS_DIR / "tray-dark.png")
    app_mock.theme_mgr.theme_changed.emit("dark")
    dark = tray.icon()
    assert not dark.isNull()
    assert dark.isMask() == is_macos
    assert dark.pixmap(24).toImage() != light.pixmap(24).toImage()
    assert status.icon().cacheKey() == dark.cacheKey()


def test_tray_toggles_desktop_lyrics(app_mock, lyric_window, monkeypatch):
    monkeypatch.setattr(tray_module, "IS_MACOS", False)
    app_mock.about_to_shutdown = Signal()
    tray = tray_module.Tray(app_mock, parent=lyric_window)
    action = next(
        action for action in tray.contextMenu().actions()
        if action.text() == t("tray-desktop-lyrics")
    )

    assert not action.isChecked()
    action.trigger()
    assert lyric_window.isVisible()
    assert action.isChecked()

    lyric_window.close()
    assert not action.isChecked()

    lyric_window.show()
    assert action.isChecked()
    action.trigger()
    assert lyric_window.isHidden()
    app_mock.hide.assert_not_called()
    app_mock.show.assert_not_called()

    app_mock.about_to_shutdown.emit(app_mock)
    app_mock.removeEventFilter.assert_called_once_with(tray)
    lyric_window.show()
    assert not action.isChecked()


def test_macos_tray_distinguishes_lyric_activation_from_dock_reopen(
    app_mock, lyric_window, monkeypatch
):
    monkeypatch.setattr(tray_module, "IS_MACOS", True)
    lyric_window.show()
    tray = tray_module.Tray(app_mock, parent=lyric_window)

    tray.on_app_state_changed(Qt.ApplicationState.ApplicationInactive)
    tray.on_app_state_changed(Qt.ApplicationState.ApplicationActive)
    app_mock.show.assert_not_called()
    app_mock.activateWindow.assert_not_called()

    tray.on_app_state_changed(Qt.ApplicationState.ApplicationActive)
    app_mock.show.assert_called_once()
    app_mock.activateWindow.assert_called_once()


def test_desktop_radio_is_available_only_during_a_program(
    qtbot, app_mock, lyric_window, song, song1
):
    app_mock.fm.curated_radio = None
    app_mock.player.state = State.playing
    app_mock.player.current_metadata = {}
    app_mock.playlist.current_song = song
    app_mock.fm.candidates.list_candidates.return_value = [song1]
    card = app_mock.ui.radio_card = DesktopRadioCard(app_mock)
    qtbot.addWidget(card)
    tray = tray_module.Tray(app_mock, parent=lyric_window)
    menu = tray.contextMenu()
    action = next(a for a in menu.actions() if a.text() == t("radio-card-title"))
    assert not action.isVisible()

    radio = CuratedRadio(app_mock.playlist, app_mock.player)
    app_mock.fm.curated_radio = radio
    radio.update([(song, "Piano intro")], title="Midnight")
    menu.aboutToShow.emit()
    assert action.isVisible()
    action.trigger()
    assert card.isVisible() and action.isChecked()
    card.close()
    assert not action.isChecked() and radio.active
    app_mock.fm.stop_curated.assert_not_called()

    radio.finish()
    menu.aboutToShow.emit()
    assert not action.isVisible()
