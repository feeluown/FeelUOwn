import asyncio

import pytest

from feeluown import mcpserver
from feeluown.excs import ProviderIOError
from feeluown.library import BriefSongModel, SimpleSearchResult
from feeluown.mcpserver import RadioSong, radio_apply, radio_get_state
from feeluown.player import FM, PlaybackMode, Playlist
from feeluown.serializers import serialize
from feeluown.utils.dispatch import Signal


@pytest.fixture
def app(app_mock, library, mocker, song):
    app_mock.library = library
    app_mock.ai = None
    app_mock.player.media_loaded = Signal()
    app_mock.player.media_loading_failed = Signal()
    app_mock.playlist = Playlist(app_mock, [song])
    app_mock.playlist._current_song = song
    app_mock.fm = FM(app_mock)
    mocker.patch.object(mcpserver, "get_app", return_value=app_mock)
    return app_mock


@pytest.mark.asyncio
async def test_mixed_program_without_internal_ai(app, song, song2, provider, mocker):
    match = BriefSongModel(
        source="fake", identifier="x", title="Night  Train", artists_name="MOON"
    )
    app.library.set_providers_standby(["fake"])
    preferred = mocker.patch.object(
        provider, "search", return_value=SimpleSearchResult(q="", songs=[match])
    )
    fallback = mocker.patch.object(app.library.get("ekaf"), "search", return_value=None)
    suggestion = RadioSong("night train", "Moon", reason="Gentle piano")
    exact = RadioSong(model=serialize("python", song2))
    idle = radio_get_state()
    assert idle["status"] == "idle"
    result = await radio_apply(
        "start", idle["state_version"],
        songs=[suggestion, RadioSong("Night Train (Live)", "Moon"), exact, exact],
        title="Midnight",
    )
    assert result["results"] == ["matched", "unmatched", "matched", "duplicate"]
    # Exact models skip search. Only the missing live version needs a fallback.
    assert preferred.call_count == 2
    fallback.assert_called_once()
    assert fallback.call_args.args[0] == "Night Train (Live) Moon"
    assert app.playlist.list() == [song, match, song2]
    state = radio_get_state()
    assert state["title"] == "Midnight"
    assert state["upcoming"][0]["reason"] == "Gentle piano"
    assert state["current_song"]["title"] == song.title
    assert state["state_version"] == result["state_version"]
    assert (await radio_apply("stop", state["state_version"]))["ok"]
    assert radio_get_state()["status"] == "ended"
    assert app.playlist.current_song is None
    assert app.playlist.list() == [song]


@pytest.mark.asyncio
async def test_invalid_and_missing_songs_do_not_replace_queue(app, song, mocker):
    search = mocker.patch.object(
        app.library, "a_match_song_by_metadata", side_effect=ProviderIOError()
    )
    version = radio_get_state()["state_version"]
    songs = [RadioSong("Missing", "Artist"), RadioSong(model={})]
    assert (await radio_apply("steer", version, songs))["code"] == "SESSION_INACTIVE"
    assert (await radio_apply("start", version, []))["code"] == "INVALID_SONGS"
    too_many = [RadioSong("Missing", "Artist")] * 11
    assert (await radio_apply("start", version, too_many))["code"] == "INVALID_SONGS"
    search.assert_not_called()
    result = await radio_apply("start", version, songs)
    assert result["code"] == "NO_MATCHES"
    assert result["results"] == ["unmatched", "unmatched"]
    assert radio_get_state()["state_version"] == version
    assert app.playlist.list() == [song]
    assert not app.fm.is_active


@pytest.mark.asyncio
async def test_concurrent_steer_checks_version_at_commit(
    app, song1, song2, song3, mocker
):
    entered, release = asyncio.Event(), asyncio.Event()

    async def slow(*_):
        entered.set()
        await release.wait()
        return song3

    mocker.patch.object(app.library, "a_match_song_by_metadata", slow)
    await radio_apply("start", radio_get_state()["state_version"],
                      [RadioSong(model=serialize("python", song1))])
    version = radio_get_state()["state_version"]
    delayed = asyncio.create_task(
        radio_apply("steer", version, [RadioSong("Slow", "Artist")])
    )
    await asyncio.wait_for(entered.wait(), 1)
    result = await radio_apply(
        "steer", version, [RadioSong(model=serialize("python", song2))]
    )
    assert result["ok"]
    release.set()
    assert (await delayed)["code"] == "CONFLICT"
    assert app.fm.candidates.list_candidates() == [song2]


@pytest.mark.asyncio
async def test_concurrent_programs_share_provider_search_limits(app, mocker):
    starts = []
    saturated, release = asyncio.Event(), asyncio.Event()
    app.library.set_providers_standby(["fake"])

    async def search(keyword, source_in):
        starts.append((asyncio.get_running_loop().time(), source_in))
        if len(starts) == 3:
            saturated.set()
        await release.wait()
        yield SimpleSearchResult(q=keyword)

    mocker.patch.object(app.library, "a_search", search)
    version = radio_get_state()["state_version"]
    songs = [RadioSong(f"Song {i}", "Artist") for i in range(4)]
    first = asyncio.create_task(radio_apply("start", version, songs[:1]))
    second = asyncio.create_task(radio_apply("start", version, songs[1:]))
    try:
        await asyncio.wait_for(saturated.wait(), timeout=2)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        # The cancelled caller's provider search is still running. The fourth
        # search must wait even after the next start interval has elapsed.
        await asyncio.sleep(0.1)
        assert len(starts) == 3
    finally:
        release.set()
        await second

    # Only the second request should fall back to the next provider.
    assert [sources for _, sources in starts] == [["fake"]] * 4 + [["ekaf"]] * 3
    times = [start for start, _ in starts]
    assert all(b - a >= 0.04 for a, b in zip(times, times[1:]))


@pytest.mark.asyncio
async def test_radio_apply_advertises_song_limit():
    tool = next(t for t in await mcpserver.mcp.list_tools() if t.name == "radio_apply")
    schema = tool.model_dump(by_alias=True)["inputSchema"]["properties"]["songs"]
    assert any(item.get("maxItems") == 10 for item in schema["anyOf"])


@pytest.mark.asyncio
async def test_search_concurrency_and_order(app, song1, mocker):
    running = peak = 0

    async def search(title, artists_name):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0)
        running -= 1
        return BriefSongModel(source="fake", identifier=title, title=title)

    search_mock = mocker.patch.object(
        app.library, "a_match_song_by_metadata", side_effect=search
    )
    songs = [RadioSong(f"Song {i}", "Artist") for i in range(10)]
    result = await radio_apply("start", radio_get_state()["state_version"], songs)
    assert result["ok"]
    assert 1 < peak <= 3
    assert [s.title for s in app.fm.candidates.list_candidates()] == [
        song.title for song in songs
    ]
    state = radio_get_state()
    too_many = songs + [RadioSong(model=serialize("python", song1))]
    result = await radio_apply("steer", state["state_version"], too_many)
    assert result["code"] == "INVALID_SONGS"
    assert search_mock.await_count == 10
    assert radio_get_state() == state


def test_pause_and_resume_preserve_curated_program(app, song1, mocker):
    mocker.patch.object(mcpserver, "nowplaying", return_value=None)
    app.fm.start_curated([(song1, "intro")])
    program = radio_get_state()
    assert mcpserver.player_status()["fm_active"] is True

    mcpserver.player_pause()
    app.player.pause.assert_called_once_with()
    assert radio_get_state() == program
    mcpserver.player_play()
    app.player.resume.assert_called_once_with()
    assert radio_get_state() == program


def test_ordinary_queue_append_leaves_radio(app, song1, song2):
    app.fm.start_curated([(song1, "intro")])
    assert mcpserver.playlist_add_model_json(serialize("python", song2))
    assert not app.fm.is_active
    assert radio_get_state()["status"] == "idle"
    assert app.playlist.list()[-1] == song2


@pytest.mark.asyncio
async def test_program_commands_cannot_steer_or_stop_provider_radio(app, song1, mocker):
    mocker.patch.object(mcpserver, "nowplaying", return_value=None)
    app.fm.activate(mocker.Mock(), reset=False)
    assert app.fm.candidates.replace([song1])
    assert mcpserver.player_status()["fm_active"] is True
    state = radio_get_state()
    assert state["status"] == "idle"
    assert app.fm.is_active and app.fm.curated_radio is None
    for action in ("steer", "stop"):
        result = await radio_apply(action, state["state_version"])
        assert result["code"] == "SESSION_INACTIVE"
    assert app.fm.is_active
    assert app.fm.candidates.list_candidates() == [song1]


def test_radio_state_keeps_play_numbers_and_reasons_after_stop(app, song1, song2):
    app.fm.start_curated([(song1, "intro"), (song2, "outro")])
    app.playlist.remove(song2, by_user=True)
    app.playlist.set_current_song_with_media(song1, object())
    app.player.media_loaded.emit()
    app.fm.stop_curated()

    state = radio_get_state()
    assert state["status"] == "ended" and state["upcoming"] == []
    removed, played = state["events"]
    assert removed["type"] == "removed" and "number" not in removed
    assert removed["song"]["reason"] == "outro"
    assert played["type"] == "played" and played["number"] == 1
    assert played["song"]["reason"] == "intro"


@pytest.mark.asyncio
async def test_duplicate_check_uses_the_queue_order_after_leaving_shuffle(
    app, song, song1, song2, mocker
):
    pl = app.playlist
    pl.batch_add([song1, song2])
    mocker.patch("feeluown.player.playlist.random.shuffle", lambda seq: seq.reverse())
    pl.playback_mode = PlaybackMode.random
    pl._current_song = song1
    assert pl.list() == [song2, song1, song]

    songs = [RadioSong(model=serialize("python", s)) for s in (song, song1, song2)]
    result = await radio_apply("start", radio_get_state()["state_version"], songs)
    assert result["results"] == ["duplicate", "duplicate", "matched"]
    assert pl.list() == [song, song1, song2]


@pytest.mark.asyncio
async def test_stale_version_and_no_matches_preserve_program(app, song, song1):
    version = radio_get_state()["state_version"]
    result = await radio_apply(
        "start", version, [RadioSong(model=serialize("python", song1))]
    )
    assert result["ok"]
    state = radio_get_state()
    assert state["state_version"] != version
    for action in ("steer", "stop"):
        assert (await radio_apply(action, version))["code"] == "CONFLICT"
    result = await radio_apply(
        "steer", state["state_version"],
        [RadioSong(model={}), RadioSong(model=serialize("python", song))],
    )
    assert result == {
        "ok": False, "code": "NO_MATCHES", "results": ["unmatched", "duplicate"]
    }
    assert radio_get_state() == state
