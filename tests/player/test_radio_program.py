import asyncio

import pytest

from feeluown.player import FM, PlaybackMode, Playlist, PlaylistMode, RadioProgram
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
    app_mock.radio_program = RadioProgram(app_mock)
    return app_mock


def start(app, *songs):
    program = app.radio_program
    result = program.apply(
        "start", program.state_version,
        [(s, f"reason for {s.title}") for s in songs],
        title="Night train", intent="Piano",
    )
    assert result["ok"]
    return program


def test_start_and_steer_preserve_current_song(app, song, song1, song2, song3):
    pl = app.playlist
    program = start(app, song3)
    assert pl.playback_mode is PlaybackMode.sequential
    assert pl.list() == [song, song1, song3]
    version = program.state_version
    result = program.apply("steer", version, [(song2, "softer")])
    assert result["ok"] and result["state_version"] != version
    assert pl.current_song == song1
    assert pl.list() == [song, song1, song2]
    state = program.get_state()
    assert state["events"] == []
    assert state["title"] == "Night train"
    assert state["upcoming"][0]["reason"] == "softer"
    app.player.play.assert_not_called()
    app.player.stop.assert_not_called()
    app.player.resume.assert_not_called()


@pytest.mark.asyncio
async def test_program_ends_with_listening_history(app, song, song1, song3):
    app.task_mgr.loop = asyncio.get_running_loop()
    pl = app.playlist
    program = start(app, song3)
    app.player.media_finished.emit()
    assert pl.current_song == song3
    pl.set_current_song_with_media(song3, object())
    app.player.media_loaded.emit()
    app.player.media_finished.emit()
    await asyncio.sleep(0)
    assert not app.fm.is_active
    state = program.get_state()
    assert state["status"] == "ended"
    assert state["upcoming"] == []
    assert state["events"][0]["song"]["identifier"] == song3.identifier
    app.player.stop.assert_called_once()
    app.show_msg.assert_not_called()
    assert pl.list() == [song, song1, song3]
    assert pl.current_song is None


def test_user_feedback_and_actual_listening_order(app, song2, song3, ekaf_song0):
    pl = app.playlist
    program = start(app, song3, song2, ekaf_song0)
    pl.remove(song2, by_user=True)
    pl.set_current_song_with_media(song3, object())
    assert [x["type"] for x in program.get_state()["events"]] == ["removed"]
    app.player.media_loaded.emit()
    pl.next()
    pl.set_current_song_with_media(ekaf_song0, object())
    app.player.media_loading_failed.emit()
    program.apply("steer", program.state_version, [(song2, "quiet")])
    pl.set_current_song_with_media(song2, object())
    app.player.media_loaded.emit()
    events = program.get_state()["events"]
    assert [e["type"] for e in events] == [
        "removed", "played", "skipped", "play_failed", "played"
    ]
    assert [e["number"] for e in events if e["type"] == "played"] == [1, 2]
    assert events[-1]["song"]["reason"] == "quiet"


def test_new_queue_revokes_program(app, song, song3):
    program = start(app, song3)
    version = program.state_version
    app.playlist.set_models([song])
    assert program.get_state()["status"] == "idle"
    assert program.apply("steer", version, [(song3, "")])["code"] == "SESSION_INACTIVE"
    assert app.playlist.list() == [song]
    assert app.playlist.mode is PlaylistMode.normal


def test_stop_discards_upcoming_songs_even_from_shuffle(app, song, song1, song3, mocker):
    pl = app.playlist
    mocker.patch("feeluown.player.playlist.random.shuffle", lambda seq: seq.reverse())
    pl.playback_mode = PlaybackMode.random
    pl._current_song = song1
    program = start(app, song3)
    assert pl.list() == [song, song1, song3]
    program.stop()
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
    mocker.patch.object(pl, "_prepare_media", return_value=object())
    mocker.patch.object(pl._metadata_mgr, "prepare_for_song")
    app.library.song_upgrade.side_effect = [ekaf_song0, song2]
    program = start(app, ekaf_brief_song0, song3)
    await pl.a_play_model(ekaf_brief_song0)
    app.player.media_loaded.emit()
    state = program.get_state()
    assert state["status"] == "active"
    assert [event["type"] for event in state["events"]] == ["played"]
    assert state["events"][0]["song"]["reason"] == f"reason for {ekaf_brief_song0.title}"
    assert pl.list_fm_candidates() == [song3]
    await pl.a_play_model(song2)
    state = program.get_state()
    assert state["status"] == "idle"
    assert pl.list() == [song, song1, ekaf_song0, song2]


@pytest.mark.asyncio
async def test_failed_track_cannot_restart_stopped_program(app, song2, song3):
    pl = app.playlist
    program = start(app, song3, song2)
    pl.set_current_song_with_media(song3, None)
    program.stop()
    await asyncio.sleep(0)
    state = program.get_state()
    assert state["status"] == "ended"
    assert state["events"][0]["type"] == "play_failed"
    assert state["queue_remaining"] == 0
    assert pl.current_song is None


def test_switch_to_continuous_fm_drops_only_unplayed_tracks(
    app, song, song1, song3, mocker
):
    program = start(app, song3)
    fetch = mocker.Mock()
    app.fm.activate(fetch, reset=False)
    assert app.fm.is_active
    assert program.get_state()["status"] == "idle"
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
    program = start(app, song3)
    app.playlist.next()
    app.player.media_finished.emit()
    app.fm.activate(lambda n: [], reset=False)
    await asyncio.sleep(0)
    assert program.get_state()["status"] == "idle"
    assert app.fm.is_active
    app.player.stop.assert_not_called()


def test_stale_writes_and_empty_results_leave_queue_alone(app, song1, song3):
    program = start(app, song3)
    version = program.state_version
    before = list(app.playlist.list())
    result = program.apply("steer", version, [(None, ""), (song1, "")])
    assert result["code"] == "NO_MATCHES"
    assert program.state_version == version
    assert app.playlist.list() == before
    app.playlist.next()
    result = program.apply("steer", version, [(song1, "")])
    assert result["code"] == "CONFLICT"
    assert app.playlist.current_song == song3
    assert app.playlist.list() == before


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [2, 3])
async def test_late_fetch_cannot_take_over_another_program(app, song, song3, count):
    # Complete the future, but switch before asyncio delivers its done callback.
    future = asyncio.get_running_loop().create_future()
    app.task_mgr.get_or_create.return_value.bind_blocking_io.return_value = future
    app.fm.activate(lambda n: [], reset=False)
    app.playlist.eof_reached.emit()
    future.set_result([song] * count)
    program = start(app, song3)
    before = list(app.playlist.list())
    await asyncio.sleep(0)
    assert program.is_active and app.fm.is_active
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
    program = start(app, song3)
    await asyncio.wait_for(preparing.wait(), 1)
    program.stop()
    release.set()
    await asyncio.sleep(0.01)
    app.player.play.assert_not_called()
    assert app.playlist.current_song is None
    assert program.get_state()["status"] == "ended"
