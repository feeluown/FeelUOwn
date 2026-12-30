import asyncio
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QEvent, QPointF
from PyQt6.QtGui import QEnterEvent
from PyQt6.QtWidgets import QApplication, QPushButton, QWidget
from requests.exceptions import ReadTimeout

from feeluown.gui.components.btns import LikeButton
from feeluown.gui.widgets.song_favorites import SongFavoritesPopup
from feeluown.library import BriefSongModel, SupportsCurrentUserSongFavorites


def enter(widget):
    QApplication.sendEvent(widget, QEnterEvent(QPointF(), QPointF(), QPointF()))


def leave(widget):
    QApplication.sendEvent(widget, QEvent(QEvent.Type.Leave))


def test_hover_and_move_between_heart_and_popup(qtbot):
    window = QWidget()
    qtbot.addWidget(window)
    window.resize(320, 220)
    anchor = QPushButton(window)
    anchor.setGeometry(290, 10, 22, 22)
    popup = SongFavoritesPopup(anchor, 'QQ Music')
    window.show()
    enter(anchor)
    assert not popup.isVisible()
    leave(anchor)
    assert not popup._open_timer.isActive()
    with qtbot.waitSignal(popup.opened, timeout=1000):
        enter(anchor)
    assert popup.isVisible()
    assert window.rect().contains(popup.geometry())
    assert popup.y() > anchor.geometry().bottom()

    leave(anchor)
    enter(popup)
    assert not popup._close_timer.isActive()
    leave(popup)
    qtbot.waitUntil(popup.isHidden)
    anchor.move(10, 180)
    popup._open()
    assert popup.geometry().bottom() < anchor.y()
    assert window.rect().contains(popup.geometry())
    anchor.hide()
    assert popup.isHidden()


@pytest.fixture
def favorites(qtbot, app_mock):
    window = QWidget()
    qtbot.addWidget(window)
    button = LikeButton(app_mock, parent=window)
    button.move(100, 160)
    window.show()
    library = app_mock.coll_mgr.get_coll_library.return_value
    library.models = []
    library.add.side_effect = library.models.append
    library.remove.side_effect = library.models.remove
    provider = Mock(spec=SupportsCurrentUserSongFavorites)
    provider.name = 'QQ Music'
    provider.get_current_user_or_none.return_value.identifier = 'listener'
    provider.current_user_fav_has_song.return_value = False
    app_mock.library.get.return_value = provider
    song = BriefSongModel(source='qqmusic', identifier='1')
    button.on_song_changed(song, None)
    yield button, provider, song, library.models


@pytest.mark.asyncio
async def test_local_and_provider_favorites_are_independent(favorites):
    button, provider, song, local = favorites
    button.click()
    assert local == [song]
    provider.current_user_fav_has_song.assert_not_called()
    provider.current_user_fav_add_song.assert_not_called()

    popup = button._popup
    popup._open()
    assert not popup.remote.isEnabled()
    await button._request
    provider.current_user_fav_has_song.assert_called_once_with(song)
    assert popup.local.isChecked() and not popup.remote.isChecked()

    popup.remote.click()
    popup.remote.click()
    await button._request
    provider.current_user_fav_add_song.assert_called_once_with(song)
    assert popup.remote.isChecked()
    assert button.isChecked() and local == [song]
    popup.local.click()
    assert not button.isChecked() and not local
    provider.current_user_fav_remove_song.assert_not_called()
    assert popup.remote.isChecked()
    popup.remote.click()
    await button._request
    provider.current_user_fav_remove_song.assert_called_once_with(song)
    assert not popup.remote.isChecked() and not local


@pytest.mark.asyncio
async def test_failed_lookup_and_write_never_imply_unliked(favorites, caplog):
    button, provider, song, local = favorites
    provider.current_user_fav_has_song.side_effect = [
        ReadTimeout("https://example.invalid/?token=private-value"), True,
    ]
    popup = button._popup
    popup._open()
    await button._request
    assert popup.remote.isHidden() and popup.retry.isVisible()
    assert "Could not load song favorite on qqmusic (ReadTimeout)" in caplog.text
    assert "private-value" not in caplog.text
    popup.retry.click()
    await button._request
    assert popup.remote.isChecked()
    provider.current_user_fav_remove_song.return_value = False
    popup.remote.click()
    await button._request
    assert popup.remote.isHidden() and popup.retry.isVisible()
    assert "Could not remove song favorite on qqmusic (ProviderIOError)" in caplog.text
    popup.local.click()
    assert local == [song]


@pytest.mark.asyncio
async def test_favorites_are_bound_to_the_current_account(favorites):
    button, provider, _, _ = favorites
    popup = button._popup
    popup._open()
    await button._request
    popup.remote.click()
    provider.get_current_user_or_none.return_value.identifier = 'another'
    await button._request
    provider.current_user_fav_add_song.assert_not_called()
    assert provider.current_user_fav_has_song.call_count == 2
    provider.get_current_user_or_none.return_value = None
    popup.remote.click()
    await button._request
    assert popup.remote.isHidden() and popup.login_hint.isVisible()
    provider.current_user_fav_add_song.assert_not_called()


@pytest.mark.asyncio
async def test_song_change_cancels_lookup_and_old_plugins_keep_local_heart(
    favorites, app_mock, monkeypatch
):
    button, _, _, local = favorites
    lookup = asyncio.get_running_loop().create_future()
    monkeypatch.setattr('feeluown.gui.components.btns.run_fn', lambda *_: lookup)
    popup = button._popup
    popup._open()
    pending = button._request
    await asyncio.sleep(0)
    app_mock.library.get.return_value = object()
    next_song = BriefSongModel(source='other', identifier='2')
    button.on_song_changed(next_song, None)
    with pytest.raises(asyncio.CancelledError):
        await pending
    assert popup.isHidden() and button._popup is None
    assert button.toolTip()
    button.click()
    assert local == [next_song]
