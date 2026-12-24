import asyncio

import pytest

from feeluown.excs import ProviderIOError
from feeluown.player import Playlist, PlaylistMode, FM, MetadataAssembler
from feeluown.task import TaskManager


def test_fm_activate_and_deactivate(app_mock, song, mocker):
    mock_fetch = mocker.MagicMock(return_value=[song])
    app_mock.playlist = Playlist(app_mock)
    fm = FM(app_mock)
    fm.activate(mock_fetch)
    assert app_mock.playlist.mode is PlaylistMode.fm
    assert app_mock.task_mgr.get_or_create.called

    fm.deactivate()
    assert app_mock.playlist.mode is PlaylistMode.normal


def test_stop_curated_leaves_continuous_radio_running(app_mock, mocker):
    app_mock.playlist = Playlist(app_mock)
    fm = FM(app_mock)
    fm.activate(mocker.Mock(), reset=False)
    assert fm.is_active
    assert fm.curated_radio is None
    fm.stop_curated()
    assert fm.is_active
    fm.deactivate()
    assert not fm.is_active


@pytest.mark.asyncio
async def test_replace_cancels_fetch_and_keeps_source(app_mock, song, song1):
    app_mock.playlist = pl = Playlist(app_mock, [song])
    app_mock.task_mgr = TaskManager(app_mock)
    pl._current_song = song
    fm = FM(app_mock)
    started = asyncio.Event()

    async def fetch(_):
        started.set()
        await asyncio.Future()

    fm.activate(fetch, reset=False)
    pl.next()
    await asyncio.wait_for(started.wait(), 1)
    pending = fm._fetch_task
    assert fm.candidates.replace([song1])
    with pytest.raises(asyncio.CancelledError):
        await pending
    assert fm.is_active and pl.current_song is song
    assert fm.candidates.list_candidates() == [song1]

    # The next EOF should ask the same station for another batch.
    started.clear()
    pl._current_song = song1
    pl.next()
    await asyncio.wait_for(started.wait(), 1)
    fm.deactivate()


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [2, 3])
async def test_late_fetch_cannot_undo_replace(app_mock, song, song1, song2, count):
    app_mock.playlist = pl = Playlist(app_mock, [song])
    pl._current_song = song
    fm = FM(app_mock)
    future = asyncio.get_running_loop().create_future()
    app_mock.task_mgr.get_or_create.return_value.bind_blocking_io.return_value = future
    fm.activate(lambda n: [], reset=False)
    pl.next()
    # The fetch has finished but its done callback is still queued.
    future.set_result([song2] * count)
    version = fm.state_version
    assert fm.candidates.replace([song1])
    assert fm.state_version != version
    await asyncio.sleep(0)

    assert fm.is_active and pl.current_song is song
    assert fm.candidates.list_candidates() == [song1]
    app_mock.show_msg.assert_not_called()


def test_when_playlist_fm_mode_exited(app_mock, song, mocker):
    mock_fetch = mocker.MagicMock()
    app_mock.playlist = Playlist(app_mock)
    fm = FM(app_mock)
    fm.activate(mock_fetch)
    app_mock.playlist.mode = PlaylistMode.normal
    assert not fm.is_active


@pytest.mark.asyncio
async def test_fetch_song_cancelled(app_mock, song, mocker):
    mock_fetch = mocker.MagicMock()
    app_mock.playlist = Playlist(app_mock)
    app_mock.task_mgr = TaskManager(app_mock)
    fm = FM(app_mock)
    fm.activate(mock_fetch)
    task_spec = app_mock.task_mgr.get_or_create(fm._fetch_songs_task_name)
    task_spec._task.cancel()
    await asyncio.sleep(0.1)  # schedule cancel callback
    assert fm._fetch_task is None


@pytest.mark.asyncio
async def test_fetch_song_failed(app_mock, song, mocker):
    mock_fetch = mocker.MagicMock(side_effect=ProviderIOError)
    mock_fm_add = mocker.patch.object(Playlist, 'fm_add')
    app_mock.playlist = Playlist(app_mock)
    app_mock.task_mgr = TaskManager(app_mock)
    fm = FM(app_mock)
    fm.activate(mock_fetch)
    assert fm._fetch_task is not None
    await asyncio.sleep(0.1)  # schedule mock_fetch callback
    assert fm._fetch_task is None
    assert not mock_fm_add.called


@pytest.mark.asyncio
async def test_multiple_eof_reached_signal(app_mock, song, mocker):
    mock_fetch = mocker.MagicMock(return_value=[song] * 3)
    mock_fm_add = mocker.patch.object(Playlist, 'fm_add')
    app_mock.playlist = Playlist(app_mock)
    app_mock.task_mgr = TaskManager(app_mock)
    fm = FM(app_mock)
    fm.activate(mock_fetch)
    app_mock.playlist.next()
    app_mock.playlist.next()
    task_spec = app_mock.task_mgr.get_or_create(fm._fetch_songs_task_name)
    await task_spec._task  # this is a little bit tricky
    # On Python 3.14, done-callback execution can lag behind the awaited
    # executor future, so poll briefly for side effects from _on_songs_fetched.
    for _ in range(20):
        if mock_fm_add.called:
            break
        await asyncio.sleep(0.01)
    # called exactly once
    mock_fetch.assert_called_once_with(3)
    assert mock_fm_add.called


@pytest.mark.asyncio
async def test_fm_mode_accepts_async_fetch(app_mock, song, mocker):
    async def fetch(number):
        assert number == 3
        return [song] * 3

    mock_fm_add = mocker.patch.object(Playlist, 'fm_add')
    app_mock.playlist = Playlist(app_mock)
    app_mock.task_mgr = TaskManager(app_mock)
    fm = FM(app_mock)
    fm.activate(fetch)
    task_spec = app_mock.task_mgr.get_or_create(fm._fetch_songs_task_name)
    await task_spec._task
    for _ in range(20):
        if mock_fm_add.called:
            break
        await asyncio.sleep(0.01)
    assert mock_fm_add.called


@pytest.mark.asyncio
async def test_reactivate_fm_mode_after_playing_other_songs(
        app_mock, song, song1, mocker):

    mocker.patch.object(MetadataAssembler, 'prepare_for_song')

    def f(*args, **kwargs): return [song1]

    def is_active(fm): return fm.is_active

    app_mock.task_mgr = TaskManager(app_mock)
    playlist = Playlist(app_mock)
    app_mock.playlist = playlist
    fm = FM(app_mock)
    fm.activate(f)
    assert playlist.mode is PlaylistMode.fm
    await asyncio.sleep(0.1)  # wait for fm-fetch-song task finished

    # user trigger play next
    await app_mock.playlist.a_set_current_song(song)
    assert playlist.mode is PlaylistMode.normal
    assert is_active(fm) is False

    await asyncio.sleep(0.1)  # wait for validate-song task finished
    assert playlist.list() == [song]

    fm.activate(f)
    assert is_active(fm) is True
    assert playlist.mode is PlaylistMode.fm
