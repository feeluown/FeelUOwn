import asyncio

import pytest

from feeluown.player import FM, PlaybackMode, Playlist, PlaylistMode, CuratedRadio
from feeluown.task import TaskManager
from feeluown.utils.dispatch import Signal


@pytest.fixture
def app(app_mock, song, song1, song2):
    app_mock.player.media_loaded = Signal()
    app_mock.player.media_loading_failed = Signal()
    app_mock.player.media_finished = Signal()
    app_mock.playlist = Playlist(app_mock, [song, song1, song2])
    app_mock.playlist._current_song = song1
    app_mock.fm = FM(app_mock)
    return app_mock


def start(app, *songs):
    app.fm.start_curated(
        [(s, f"reason for {s.title}") for s in songs],
        title="Night train", intent="Piano",
    )
    return app.fm.curated_radio


def test_start_and_steer_preserve_current_song(app, song, song1, song2, song3):
    pl = app.playlist
    radio = start(app, song3)
    assert isinstance(radio, CuratedRadio)
    assert radio.active and app.fm.is_active
    assert pl.playback_mode is PlaybackMode.sequential
    assert pl.list() == [song, song1, song3]
    version = app.fm.state_version
    app.fm.steer_curated([(song2, "softer")])
    assert app.fm.state_version != version
    assert pl.current_song == song1
    assert pl.list() == [song, song1, song2]
    assert app.fm.curated_radio is radio
    assert not radio.events
    assert radio.title == "Night train"
    assert radio.reason_for(song2) == "softer"
    app.player.play.assert_not_called()
    app.player.stop.assert_not_called()
    app.player.resume.assert_not_called()


def test_new_program_replaces_the_radio(app, song2, song3):
    old = start(app, song3)
    app.playlist.set_current_song_with_media(song3, object())
    radio = start(app, song2)
    assert radio is not old
    assert not old.active and radio.active
    app.player.media_loaded.emit()
    assert not old.events and not radio.events
    app.playlist.set_current_song_with_media(song2, object())
    app.player.media_loaded.emit()
    assert not old.events and radio.events[0].number == 1


def test_ended_radio_stops_observing_playback(app, song2, song3):
    radio = start(app, song2, song3)
    app.playlist.set_current_song_with_media(song2, object())
    app.player.media_loaded.emit()
    app.playlist.set_current_song_with_media(song3, object())
    app.fm.stop_curated()
    app.player.media_loaded.emit()
    app.playlist.song_skipped.emit(song3)
    assert app.fm.curated_radio is radio
    assert [event.song for event in radio.events] == [song2]
    app.playlist.clear()
    assert app.fm.curated_radio is None


@pytest.mark.asyncio
async def test_previous_eof_cannot_end_replacement_radio(app, song2, song3):
    app.task_mgr.loop = asyncio.get_running_loop()
    old = start(app, song3)
    app.playlist.next()
    app.player.media_finished.emit()
    current = start(app, song2)
    await asyncio.sleep(0)
    assert not old.active and current.active
    assert app.fm.curated_radio is current
    assert app.fm.candidates.list_candidates() == [song2]


@pytest.mark.asyncio
async def test_program_ends_with_listening_history(app, song, song1, song3):
    app.task_mgr.loop = asyncio.get_running_loop()
    pl = app.playlist
    radio = start(app, song3)
    app.player.media_finished.emit()
    assert pl.current_song == song3
    pl.set_current_song_with_media(song3, object())
    app.player.media_loaded.emit()
    app.player.media_finished.emit()
    await asyncio.sleep(0)
    assert not app.fm.is_active
    assert app.fm.curated_radio is radio and not radio.active
    assert radio.events[0].song == song3
    app.player.stop.assert_called_once()
    app.show_msg.assert_not_called()
    assert pl.list() == [song, song1, song3]
    assert pl.current_song is None


def test_user_feedback_and_actual_listening_order(app, song2, song3, ekaf_song0):
    pl = app.playlist
    radio = start(app, song3, song2, ekaf_song0)
    pl.remove(song2, by_user=True)
    pl.set_current_song_with_media(song3, object())
    assert [event.kind for event in radio.events] == ["removed"]
    app.player.media_loaded.emit()
    pl.next()
    pl.set_current_song_with_media(ekaf_song0, object())
    app.player.media_loading_failed.emit()
    app.fm.steer_curated([(song2, "quiet")])
    pl.set_current_song_with_media(song2, object())
    app.player.media_loaded.emit()
    events = radio.events
    assert [e.kind for e in events] == [
        "removed", "played", "skipped", "play_failed", "played"
    ]
    assert [e.number for e in events if e.kind == "played"] == [1, 2]
    assert events[-1].reason == "quiet"


def test_feedback_is_bound_to_the_displayed_song_and_program(app, song1, song2):
    old = start(app, song2)
    radio = start(app, song2)
    app.fm.give_curated_feedback(old, song1, "disliked")
    assert app.playlist.current_song == song1
    app.playlist.set_current_song_with_media(song2, object())
    app.fm.give_curated_feedback(radio, song1, "disliked")
    assert app.playlist.current_song == song2
    app.fm.stop_curated()
    app.fm.give_curated_feedback(radio, song2, "liked")
    assert not old.events and not radio.events


@pytest.mark.asyncio
async def test_feedback_at_eof_does_not_keep_the_program_running(app, song2):
    app.task_mgr.loop = asyncio.get_running_loop()
    radio = start(app, song2)
    app.playlist.set_current_song_with_media(song2, object())
    app.player.media_finished.emit()
    app.fm.give_curated_feedback(radio, song2, "liked")
    await asyncio.sleep(0)
    assert not radio.active
    assert radio.events[-1].kind == "liked"


@pytest.mark.asyncio
async def test_dislike_advances_once_and_ends_at_last_song(app, song2, song3):
    app.task_mgr.loop = asyncio.get_running_loop()
    radio = start(app, song2, song3)
    for song in (song2, song3):
        app.playlist.set_current_song_with_media(song, object())
        app.player.media_loaded.emit()
        app.fm.give_curated_feedback(radio, song, "disliked")
        await asyncio.sleep(0)
        if song == song2:
            assert radio.active and app.playlist.current_song == song3
    assert not radio.active and app.playlist.current_song is None
    assert [(event.kind, event.number) for event in radio.events] == [
        ("played", 1), ("disliked", None), ("played", 2), ("disliked", None)
    ]


def test_new_queue_revokes_program(app, song, song3):
    radio = start(app, song3)
    app.playlist.set_models([song])
    assert app.fm.curated_radio is None and not radio.active
    with pytest.raises(RuntimeError, match="No active curated radio"):
        app.fm.steer_curated([(song3, "")])
    assert app.playlist.list() == [song]
    assert app.playlist.mode is PlaylistMode.normal


def test_stop_discards_upcoming_songs_even_from_shuffle(app, song, song1, song3, mocker):
    pl = app.playlist
    mocker.patch("feeluown.player.playlist.random.shuffle", lambda seq: seq.reverse())
    pl.playback_mode = PlaybackMode.random
    pl._current_song = song1
    start(app, song3)
    assert pl.list() == [song, song1, song3]
    app.fm.stop_curated()
    assert pl.current_song is None
    assert pl.playback_mode is PlaybackMode.random
    assert pl.list_unshuffled() == [song, song1]
    assert pl.list() == [song1, song]


@pytest.mark.asyncio
async def test_play_candidate_then_external_song(
    app, song, song1, song2, song3, ekaf_brief_song0, ekaf_song0, mocker
):
    app.task_mgr = TaskManager(app)
    pl = app.playlist
    requests = []
    pl.play_model_handling.connect(requests.append, weak=False)
    mocker.patch.object(pl, "_prepare_media", return_value=object())
    mocker.patch.object(pl._metadata_mgr, "prepare_for_song")
    app.library.song_upgrade.side_effect = [ekaf_song0, song2]
    radio = start(app, ekaf_brief_song0, song3)
    await pl.a_play_model(ekaf_brief_song0)
    assert len(requests) == 1 and requests[0] is ekaf_brief_song0
    app.player.media_loaded.emit()
    assert radio.active
    assert [event.kind for event in radio.events] == ["played"]
    assert radio.events[0].reason == f"reason for {ekaf_brief_song0.title}"
    assert pl.list_fm_candidates() == [song3]
    await pl.a_play_model(song2)
    assert requests == [ekaf_brief_song0, song2]
    assert app.fm.curated_radio is None and not radio.active
    assert pl.list() == [song, song1, ekaf_song0, song2]


@pytest.mark.asyncio
async def test_song_changes_without_play_request(app, song2, song3, ekaf_song0, mocker):
    app.task_mgr = TaskManager(app)
    pl = app.playlist
    handling = mocker.Mock()
    pl.play_model_handling.connect(handling)
    mocker.patch.object(pl, "_prepare_media", return_value=object())
    mocker.patch.object(pl._metadata_mgr, "prepare_for_song")
    radio = start(app, song2, song3)

    changed = asyncio.Event()
    pl.song_changed.connect(lambda _: changed.set(), weak=False)
    app.player.media_finished.emit()
    await asyncio.wait_for(changed.wait(), timeout=1)
    assert pl.current_song == song2 and radio.active
    await pl.set_current_song(ekaf_song0)
    assert pl.mode is PlaylistMode.normal
    assert pl.current_song == ekaf_song0 and song3 in pl.list()
    handling.assert_not_called()


@pytest.mark.asyncio
async def test_failed_song_cannot_restart_stopped_program(app, song2, song3):
    pl = app.playlist
    radio = start(app, song3, song2)
    pl.set_current_song_with_media(song3, None)
    app.fm.stop_curated()
    await asyncio.sleep(0)
    assert not radio.active
    assert radio.events[0].kind == "play_failed"
    assert pl.list_fm_candidates() == []
    assert pl.current_song is None


def test_switch_to_continuous_fm_drops_only_unplayed_songs(
    app, song, song1, song3, mocker
):
    radio = start(app, song3)
    fetch = mocker.Mock()
    app.fm.activate(fetch, reset=False)
    assert app.fm.is_active
    assert app.fm.curated_radio is None and not radio.active
    assert app.playlist.current_song == song1
    assert app.playlist.list() == [song, song1]
    app.playlist.next()
    app.task_mgr.get_or_create.return_value.bind_blocking_io.assert_called_once_with(
        fetch, 3
    )
    app.task_mgr.loop.call_soon_threadsafe.assert_not_called()


@pytest.mark.asyncio
async def test_pending_program_end_cannot_stop_new_fm(app, song3):
    app.task_mgr.loop = asyncio.get_running_loop()
    radio = start(app, song3)
    app.playlist.next()
    app.player.media_finished.emit()
    app.fm.activate(lambda n: [], reset=False)
    await asyncio.sleep(0)
    assert app.fm.curated_radio is None and not radio.active
    assert app.fm.is_active
    app.player.stop.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [2, 3])
async def test_late_fetch_cannot_take_over_another_program(app, song, song3, count):
    # Complete the future, but switch before asyncio delivers its done callback.
    future = asyncio.get_running_loop().create_future()
    app.task_mgr.get_or_create.return_value.bind_blocking_io.return_value = future
    app.fm.activate(lambda n: [], reset=False)
    app.playlist.eof_reached.emit()
    future.set_result([song] * count)
    radio = start(app, song3)
    before = list(app.playlist.list())
    await asyncio.sleep(0)
    assert radio.active and app.fm.is_active
    assert app.playlist.list() == before
    assert app.playlist.current_song == before[-2]
    app.show_msg.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["media", "metadata"])
async def test_stop_while_preparing_cannot_restart_program(app, song3, mocker, stage):
    app.task_mgr = TaskManager(app)
    app.playlist.clear()
    preparing = asyncio.Event()
    release = asyncio.Event()

    async def prepare(*_):
        preparing.set()
        await release.wait()
        return object()

    if stage == "media":
        mocker.patch.object(app.playlist, "_prepare_media", prepare)
    else:
        mocker.patch.object(app.playlist, "_prepare_media", return_value=object())
        mocker.patch("feeluown.player.metadata_assembler.aio.run_fn", prepare)
    radio = start(app, song3)
    await asyncio.wait_for(preparing.wait(), 1)
    app.fm.stop_curated()
    release.set()
    await asyncio.sleep(0.01)
    app.player.play.assert_not_called()
    assert app.playlist.current_song is None
    assert not radio.active
