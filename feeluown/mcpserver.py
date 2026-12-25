import asyncio
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import Field

try:
    # MCP Python SDK >= 2: FastMCP was renamed to MCPServer.
    from mcp.server.mcpserver import MCPServer

    MCP_V2 = True
except ImportError:
    # MCP Python SDK 1.x
    from mcp.server.fastmcp import FastMCP as MCPServer

    MCP_V2 = False

from feeluown.app import App, get_app
from feeluown.excs import ProviderIOError
from feeluown.library import (
    ModelType,
    reverse,
    SearchType,
    BriefAlbumModel,
    BriefArtistModel,
    BriefPlaylistModel,
    BriefSongModel,
    BriefVideoModel,
)
from feeluown.library.provider_protocol import (
    SupportsAlbumGet,
    SupportsAlbumSongsReader,
    SupportsArtistGet,
    SupportsArtistAlbumsReader,
    SupportsArtistContributedAlbumsReader,
    SupportsArtistSongsReader,
    SupportsCurrentUser,
    SupportsCurrentUserFavAlbumsReader,
    SupportsCurrentUserFavArtistsReader,
    SupportsCurrentUserFavPlaylistsReader,
    SupportsCurrentUserFavSongsReader,
    SupportsCurrentUserFavVideosReader,
    SupportsCurrentUserListPlaylists,
    SupportsCurrentUserListRadioSongs,
    SupportsPlaylistSongsReader,
    SupportsRecACollectionOfSongs,
    SupportsRecACollectionOfVideos,
    SupportsRecListCollections,
    SupportsRecListDailyAlbums,
    SupportsRecListDailyPlaylists,
    SupportsRecListDailySongs,
    SupportsPlaylistGet,
    SupportsSongSimilar,
    SupportsToplist,
    SupportsPlaylistCreateByName,
    SupportsPlaylistDelete,
    SupportsPlaylistAddSong,
    SupportsPlaylistRemoveSong,
    SupportsSongGet,
    SupportsSongHotComments,
    SupportsSongMV,
    SupportsSongLyric,
    SupportsSongWebUrl,
    SupportsVideoGet,
    SupportsVideoWebUrl,
)
from feeluown.player.curated_radio import song_key
from feeluown.serializers import DeserializerError, serialize, deserialize
from feeluown.server.mcp_activity import MCPActivityMiddleware


class _FeelUOwnMCPServer(MCPServer):
    def streamable_http_app(self, *args, **kwargs):
        # The SDK's lifespan covers a session in v1 but the entire server in v2.
        # Observe accepted HTTP responses in both versions, including discovery.
        app = super().streamable_http_app(*args, **kwargs)
        app.add_middleware(
            MCPActivityMiddleware, notify=_require_app().mcp_activity_changed.emit
        )
        return app


mcp = _FeelUOwnMCPServer("FeelUOwn")
_MAX_RADIO_SONGS = 10
_PROTOCOLS = (
    SupportsAlbumGet,
    SupportsAlbumSongsReader,
    SupportsArtistGet,
    SupportsArtistAlbumsReader,
    SupportsArtistContributedAlbumsReader,
    SupportsArtistSongsReader,
    SupportsCurrentUser,
    SupportsCurrentUserFavAlbumsReader,
    SupportsCurrentUserFavArtistsReader,
    SupportsCurrentUserFavPlaylistsReader,
    SupportsCurrentUserFavSongsReader,
    SupportsCurrentUserFavVideosReader,
    SupportsCurrentUserListPlaylists,
    SupportsCurrentUserListRadioSongs,
    SupportsPlaylistSongsReader,
    SupportsRecACollectionOfSongs,
    SupportsRecACollectionOfVideos,
    SupportsRecListCollections,
    SupportsRecListDailyAlbums,
    SupportsRecListDailyPlaylists,
    SupportsRecListDailySongs,
    SupportsPlaylistGet,
    SupportsSongSimilar,
    SupportsToplist,
    SupportsPlaylistCreateByName,
    SupportsPlaylistDelete,
    SupportsPlaylistAddSong,
    SupportsPlaylistRemoveSong,
    SupportsSongGet,
    SupportsSongHotComments,
    SupportsSongMV,
    SupportsSongLyric,
    SupportsSongWebUrl,
    SupportsVideoGet,
    SupportsVideoWebUrl,
)


def _require_app() -> App:
    app = get_app()
    if app is None:
        raise RuntimeError("app is not initialized")
    return app


def _player_nowplaying_metadata() -> dict[str, Any] | None:
    app = _require_app()
    return serialize("python", app.player.current_metadata)


def _playlist_list() -> list[dict[str, Any]]:
    app = _require_app()
    return serialize("python", app.playlist.list())


def _model_from_json_payload(model_payload: dict[str, Any]):
    model = deserialize("python", model_payload)
    model_type = ModelType(model.meta.model_type)
    if model_type not in {ModelType.song, ModelType.video}:
        raise TypeError(f"unsupported model type: {model_type}")
    return model


def _current_song_uri() -> str | None:
    app = _require_app()
    song = app.playlist.current_song
    if song is None:
        return None
    return reverse(song)


def _provider_protocols(provider) -> list[str]:
    return [proto.__name__ for proto in _PROTOCOLS if isinstance(provider, proto)]


def _provider_from_id(provider_id: str):
    app = _require_app()
    return app.library.get(provider_id)


def _limit_search_payload(payload: dict[str, Any], limit: int | None) -> dict[str, Any]:
    if limit is None:
        return payload
    limited: dict[str, Any] = {}
    for key, value in payload.items():
        if isinstance(value, list):
            limited[key] = value[: max(limit, 0)]
        else:
            limited[key] = value
    return limited


def _limit_models(models: list[Any], limit: int | None) -> list[Any]:
    if limit is None:
        return list(models)
    return list(models)[: max(limit, 0)]


def _serialize_collection(collection) -> dict[str, Any]:
    return {
        "name": collection.name,
        "type": collection.type_.name,
        "description": collection.description,
        "models": serialize("python", collection.models),
    }


def _provider_model_get(
    provider_id: str, identifier: str, protocol, getter_name: str
) -> dict[str, Any] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, protocol):
        return None
    try:
        model = getattr(provider, getter_name)(identifier)
    except Exception:
        return None
    if model is None:
        return None
    return serialize("python", model)


def _provider_model_list(
    provider_id: str,
    identifier: str,
    protocol,
    list_method_name: str,
    model_builder,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, protocol):
        return None
    try:
        model = model_builder(provider_id, identifier)
        reader = getattr(provider, list_method_name)(model)
        models = reader.readall() if hasattr(reader, "readall") else list(reader)
    except Exception:
        return None
    return serialize("python", _limit_models(models, limit))


def _provider_noarg_list(
    provider_id: str,
    protocol,
    list_method_name: str,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, protocol):
        return None
    try:
        reader = getattr(provider, list_method_name)()
        models = reader.readall() if hasattr(reader, "readall") else list(reader)
    except Exception:
        return None
    return serialize("python", _limit_models(models, limit))


def _build_brief_playlist(provider_id: str, playlist_id: str) -> BriefPlaylistModel:
    return BriefPlaylistModel(identifier=playlist_id, source=provider_id)


def _build_brief_album(provider_id: str, album_id: str) -> BriefAlbumModel:
    return BriefAlbumModel(identifier=album_id, source=provider_id)


def _build_brief_artist(provider_id: str, artist_id: str) -> BriefArtistModel:
    return BriefArtistModel(identifier=artist_id, source=provider_id)


def _build_brief_song(provider_id: str, song_id: str) -> BriefSongModel:
    return BriefSongModel(identifier=song_id, source=provider_id)


def _build_brief_video(provider_id: str, video_id: str) -> BriefVideoModel:
    return BriefVideoModel(identifier=video_id, source=provider_id)


@mcp.tool()
def player_nowplaying_metadata() -> dict[str, Any] | None:
    """
    Get the metadata of the current song.
    """
    return _player_nowplaying_metadata()


# Expose both lists to clients that only support tools, keeping the resource URIs.
@mcp.tool(name="playlist_list_songs")
@mcp.resource("fuo://player/playlist")
def playlist_list() -> list[dict[str, Any]]:
    """List the full playback queue in order, including each song's URI and model."""
    return _playlist_list()


@mcp.resource("fuo://player/nowplaying")
def nowplaying() -> dict[str, Any] | None:
    """
    Get the URI and metadata of the current song.
    """
    metadata = _player_nowplaying_metadata()
    if metadata is None:
        return None
    return {
        "uri": _current_song_uri(),
        "metadata": metadata,
    }


@mcp.tool(name="library_list_providers")
@mcp.resource("fuo://library/providers")
def library_providers() -> list[dict[str, Any]]:
    """List available music sources. Use the returned id as provider_id in searches."""
    app = _require_app()
    providers = []
    for provider in app.library.list():
        providers.append(
            {
                "id": provider.identifier,
                "name": provider.name,
            }
        )
    return providers


@mcp.tool()
def player_toggle() -> None:
    """Toggle play/pause. Use player_pause or player_play for an explicit request."""
    _require_app().player.toggle()


@mcp.tool()
def player_play() -> None:
    """Resume a paused song. To start a specific song, use playlist_play_model_json."""
    _require_app().player.resume()


@mcp.tool()
def player_pause() -> None:
    """Pause playback, keeping the current position, queue and any active radio."""
    _require_app().player.pause()


@mcp.tool()
def player_seek(position: float) -> None:
    """Seek to an absolute time in seconds. Wait for the song to load first."""
    _require_app().player.position = position


@mcp.tool()
def player_status() -> dict[str, Any]:
    """Read playback state, current song, position and duration (seconds).

    fm_active covers all radio stations. Use radio_get_state for curated programs.
    """
    app = _require_app()
    player = app.player
    playlist = app.playlist
    return {
        "state": player.state.name,
        "position": player.position,
        "duration": player.duration,
        "volume": player.volume,
        "playback_mode": playlist.playback_mode.name,
        "fm_active": app.fm.is_active,
        "nowplaying": nowplaying(),
    }


@mcp.tool()
def playlist_next() -> None:
    """Skip to the next song in the playback queue."""
    _require_app().playlist.next()


@mcp.tool()
def playlist_previous() -> None:
    """Go to the previous song in the playback queue."""
    _require_app().playlist.previous()


@dataclass
class RadioSong:
    """A song requested through radio_apply, identified by metadata or a model."""

    title: str = ""
    artists_name: str = ""
    reason: str = ""
    model: dict[str, Any] | None = None


def _radio_song(song, reason):
    return {
        "title": song.title,
        "artists_name": song.artists_name,
        "duration": song.duration_ms,
        "source": song.source,
        "identifier": song.identifier,
        "reason": reason,
    }


def _radio_event(event):
    item = {"type": event.kind, "song": _radio_song(event.song, event.reason)}
    if event.number is not None:
        item["number"] = event.number
    return item


@mcp.tool()
def radio_get_state() -> dict[str, Any]:
    """Read the current program, upcoming songs and recent listening events.

    Status describes the curated program. A provider's own radio can still
    be playing when status is idle. Only an active program accepts steer or stop.
    Events include explicit liked, disliked and more_like_this feedback for
    this program. A skip or playback failure alone does not imply dislike.
    Read before writing. Only played events count toward listening order.
    """
    app = _require_app()
    fm, pl = app.fm, app.playlist
    with pl.queue_transaction():
        radio = fm.curated_radio
        current = pl.current_song
        index = pl.current_song_index()
        remaining = len(pl) - (0 if index is None else index + 1)
        status = "idle"
        upcoming = []
        events = []
        if radio is not None:
            status = "active" if radio.active else "ended"
            upcoming = [
                _radio_song(song, radio.reason_for(song))
                for song in fm.candidates.list_candidates()
            ]
            remaining = len(upcoming)
            events = [_radio_event(event) for event in radio.events]
        reason = radio.reason_for(current) if radio and current else ""
        return {
            "state_version": fm.state_version,
            "status": status,
            "current_song": _radio_song(current, reason) if current else None,
            "queue_remaining": remaining,
            "title": radio.title if radio else "",
            "intent": radio.intent if radio else "",
            "upcoming": upcoming,
            "events": events,
        }


def _check_radio_request(fm, action, expected_version):
    # Queue replacement is available to all stations. MCP controls curated ones only.
    radio = fm.curated_radio
    if action != "start" and (radio is None or not radio.active):
        return "SESSION_INACTIVE"
    if expected_version != fm.state_version:
        return "CONFLICT"
    return None


def _radio_matches(playlist, requested_songs, resolved_songs):
    seen = {song_key(song) for song in playlist.list_fm_prefix()}
    accepted, results = [], []
    for requested, song in zip(requested_songs, resolved_songs):
        if song is None:
            results.append("unmatched")
        elif song_key(song) in seen:
            results.append("duplicate")
        else:
            seen.add(song_key(song))
            accepted.append((song, requested.reason))
            results.append("matched")
    return accepted, results


@mcp.tool()
async def radio_apply(
    action: Literal["start", "steer", "stop"],
    expected_version: str,
    songs: Annotated[list[RadioSong], Field(max_length=_MAX_RADIO_SONGS)] | None = None,
    title: str | None = None,
    intent: str | None = None,
) -> dict[str, Any]:
    """Apply a finite program using the state_version from radio_get_state.

    start switches to radio, keeping the current song and replacing the upcoming
    queue. steer revises an active program. For either, supply 1-10 ordered
    songs with title and artists_name or a song model from provider_search,
    plus optional reason. Results are in input order. Matching does not check
    media availability. stop ends playback and discards the remaining songs.
    On CONFLICT read the state again before deciding what to do.
    """
    app = _require_app()
    fm = app.fm
    with app.playlist.queue_transaction():
        error = _check_radio_request(fm, action, expected_version)
        if error:
            return {"ok": False, "code": error}
        if songs and len(songs) > _MAX_RADIO_SONGS:
            return {"ok": False, "code": "INVALID_SONGS"}
        if action == "stop":
            fm.stop_curated()
            return {"ok": True, "state_version": fm.state_version}
    if not songs:
        return {"ok": False, "code": "INVALID_SONGS"}

    # Limit songs per program. Each song can search all its sources in parallel.
    song_slots = asyncio.Semaphore(3)
    start_lock = asyncio.Lock()

    async def resolve_song(requested: RadioSong):
        if requested.model is not None:
            try:
                song = _model_from_json_payload(requested.model.copy())
            except (DeserializerError, KeyError, TypeError, ValueError):
                return None
            if isinstance(song, BriefSongModel) and app.library.get(song.source):
                return song
            return None
        if not requested.title.strip() or not requested.artists_name.strip():
            return None
        async with song_slots:
            # Stagger starts without holding the lock during the search.
            async with start_lock:
                await asyncio.sleep(0.05)
            try:
                return await app.library.a_match_song_by_metadata(
                    requested.title.strip(), requested.artists_name.strip()
                )
            except (ProviderIOError, asyncio.TimeoutError):
                return None

    resolved_songs = await asyncio.gather(*(resolve_song(song) for song in songs))
    # Matching can outlive a song or a station. Recheck and commit together.
    with app.playlist.queue_transaction():
        error = _check_radio_request(fm, action, expected_version)
        if error:
            return {"ok": False, "code": error}
        accepted, results = _radio_matches(app.playlist, songs, resolved_songs)
        if not accepted:
            return {"ok": False, "code": "NO_MATCHES", "results": results}
        apply = fm.start_curated if action == "start" else fm.steer_curated
        apply(accepted, title=title, intent=intent)
        return {"ok": True, "results": results, "state_version": fm.state_version}


@mcp.tool()
def playlist_clear() -> None:
    """Stop playback and clear the entire queue and any curated program history."""
    _require_app().playlist.clear()


@mcp.tool()
def playlist_add_model_json(model: dict[str, Any]) -> bool:
    """Append a song or video to the end of the queue without starting playback.

    Pass the complete model from provider_search. Appending exits radio mode.
    To revise an active curated program, use radio_apply with steer.
    """
    app = _require_app()
    try:
        parsed_model = _model_from_json_payload(model)
    except (DeserializerError, KeyError, TypeError, ValueError):
        return False
    app.playlist.add(parsed_model)
    return True


@mcp.tool()
def playlist_play_model_json(model: dict[str, Any]) -> bool:
    """Request immediate playback of a song or video.

    Pass the complete model from provider_search or playlist_list_songs.
    Playing a song outside the queue exits radio mode. True means the request
    was accepted. Loading is asynchronous, so check player_status for progress.
    """
    app = _require_app()
    try:
        parsed_model = _model_from_json_payload(model)
    except (DeserializerError, KeyError, TypeError, ValueError):
        return False
    app.playlist.play_model(parsed_model)
    return True


@mcp.tool()
def provider_capabilities(provider_id: str) -> dict[str, Any] | None:
    """List the operations supported by a music source from library_list_providers."""
    app = _require_app()
    provider = app.library.get(provider_id)
    if provider is None:
        return None
    return {
        "id": provider.identifier,
        "name": provider.name,
        "protocols": _provider_protocols(provider),
    }


@mcp.tool()
def provider_search(
    provider_id: str,
    keyword: str,
    type_in: str | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    """Search one music source without changing playback.

    Get provider_id from library_list_providers. type_in accepts song (default),
    album, artist, playlist or video, including comma-separated combinations.
    limit caps results per type. Each item has type, source and result fields.
    Pass one complete object from result.songs or result.videos, including
    __type__, as model to playlist_play_model_json or playlist_add_model_json.
    """
    provider = _provider_from_id(provider_id)
    if provider is None:
        return None
    try:
        types = (
            [SearchType.parse(part.strip()) for part in type_in.split(",")]
            if type_in else [SearchType.so]
        )
    except ValueError:
        return None
    results = []
    for type_ in types:
        try:
            result = provider.search(keyword=keyword, type_=type_)
        except Exception:
            continue
        if result is None:
            continue
        payload = serialize("python", result)
        payload = _limit_search_payload(payload, limit)
        results.append(
            {
                "type": type_.value,
                "source": provider.identifier,
                "result": payload,
            }
        )
    return results


@mcp.tool()
def provider_rec_list_daily_songs(
    provider_id: str, limit: int | None = None
) -> list[dict[str, Any]] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsRecListDailySongs):
        return None
    try:
        songs = provider.rec_list_daily_songs()
    except Exception:
        return None
    if songs is None:
        return None
    return serialize("python", _limit_models(songs, limit))


@mcp.tool()
def provider_rec_list_daily_playlists(
    provider_id: str, limit: int | None = None
) -> list[dict[str, Any]] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsRecListDailyPlaylists):
        return None
    try:
        playlists = provider.rec_list_daily_playlists()
    except Exception:
        return None
    if playlists is None:
        return None
    return serialize("python", _limit_models(playlists, limit))


@mcp.tool()
def provider_rec_list_daily_albums(
    provider_id: str, limit: int | None = None
) -> list[dict[str, Any]] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsRecListDailyAlbums):
        return None
    try:
        albums = provider.rec_list_daily_albums()
    except Exception:
        return None
    if albums is None:
        return None
    return serialize("python", _limit_models(albums, limit))


@mcp.tool()
def provider_rec_list_collections(
    provider_id: str, limit: int | None = None
) -> list[dict[str, Any]] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsRecListCollections):
        return None
    try:
        collections = provider.rec_list_collections(limit=limit)
    except Exception:
        return None
    if collections is None:
        return None
    return [_serialize_collection(collection) for collection in collections]


@mcp.tool()
def provider_rec_a_collection_of_songs(provider_id: str) -> dict[str, Any] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsRecACollectionOfSongs):
        return None
    try:
        collection = provider.rec_a_collection_of_songs()
    except Exception:
        return None
    return _serialize_collection(collection)


@mcp.tool()
def provider_rec_a_collection_of_videos(provider_id: str) -> dict[str, Any] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsRecACollectionOfVideos):
        return None
    try:
        collection = provider.rec_a_collection_of_videos()
    except Exception:
        return None
    return _serialize_collection(collection)


@mcp.tool()
def provider_toplist_list(
    provider_id: str, limit: int | None = None
) -> list[dict[str, Any]] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsToplist):
        return None
    try:
        toplists = provider.toplist_list()
    except Exception:
        return None
    if toplists is None:
        return None
    return serialize("python", _limit_models(toplists, limit))


@mcp.tool()
def provider_toplist_get(provider_id: str, toplist_id: str) -> dict[str, Any] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsToplist):
        return None
    try:
        playlist = provider.toplist_get(toplist_id)
    except Exception:
        return None
    if playlist is None:
        return None
    return serialize("python", playlist)


@mcp.tool()
def provider_song_get_lyric(provider_id: str, song_id: str) -> dict[str, Any] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsSongLyric):
        return None
    try:
        lyric = provider.song_get_lyric(_build_brief_song(provider_id, song_id))
    except Exception:
        return None
    if lyric is None:
        return None
    return serialize("python", lyric)


@mcp.tool()
def provider_song_get_web_url(provider_id: str, song_id: str) -> str | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsSongWebUrl):
        return None
    try:
        return provider.song_get_web_url(_build_brief_song(provider_id, song_id))
    except Exception:
        return None


@mcp.tool()
def provider_song_get_mv(provider_id: str, song_id: str) -> dict[str, Any] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsSongMV):
        return None
    try:
        video = provider.song_get_mv(_build_brief_song(provider_id, song_id))
    except Exception:
        return None
    if video is None:
        return None
    return serialize("python", video)


@mcp.tool()
def provider_song_list_similar(
    provider_id: str, song_id: str, limit: int | None = None
) -> list[dict[str, Any]] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsSongSimilar):
        return None
    try:
        songs = provider.song_list_similar(_build_brief_song(provider_id, song_id))
    except Exception:
        return None
    if songs is None:
        return None
    return serialize("python", _limit_models(songs, limit))


@mcp.tool()
def provider_song_list_hot_comments(
    provider_id: str,
    song_id: str,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsSongHotComments):
        return None
    try:
        comments = provider.song_list_hot_comments(
            _build_brief_song(provider_id, song_id)
        )
    except Exception:
        return None
    if comments is None:
        return None
    return serialize("python", _limit_models(comments, limit))


@mcp.tool()
def provider_video_get_web_url(provider_id: str, video_id: str) -> str | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsVideoWebUrl):
        return None
    try:
        return provider.video_get_web_url(_build_brief_video(provider_id, video_id))
    except Exception:
        return None


@mcp.tool()
def provider_playlist_create_by_name(
    provider_id: str,
    name: str,
) -> dict[str, Any] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsPlaylistCreateByName):
        return None
    try:
        playlist = provider.playlist_create_by_name(name)
    except Exception:
        return None
    if playlist is None:
        return None
    return serialize("python", playlist)


@mcp.tool()
def provider_playlist_delete(provider_id: str, playlist_id: str) -> bool | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsPlaylistDelete):
        return None
    try:
        return bool(provider.playlist_delete(playlist_id))
    except Exception:
        return None


@mcp.tool()
def provider_playlist_add_song(
    provider_id: str,
    playlist_id: str,
    song_id: str,
) -> bool | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsPlaylistAddSong):
        return None
    try:
        return bool(
            provider.playlist_add_song(
                _build_brief_playlist(provider_id, playlist_id),
                _build_brief_song(provider_id, song_id),
            )
        )
    except Exception:
        return None


@mcp.tool()
def provider_playlist_remove_song(
    provider_id: str,
    playlist_id: str,
    song_id: str,
) -> bool | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsPlaylistRemoveSong):
        return None
    try:
        return bool(
            provider.playlist_remove_song(
                _build_brief_playlist(provider_id, playlist_id),
                _build_brief_song(provider_id, song_id),
            )
        )
    except Exception:
        return None


@mcp.tool()
def provider_current_user_get(provider_id: str) -> dict[str, Any] | None:
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsCurrentUser):
        return None
    try:
        if hasattr(provider, "get_current_user_or_none"):
            user = provider.get_current_user_or_none()
        else:
            user = provider.get_current_user()
    except Exception:
        return None
    if user is None:
        return None
    return serialize("python", user)


@mcp.tool()
def provider_current_user_list_playlists(
    provider_id: str,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    return _provider_noarg_list(
        provider_id,
        SupportsCurrentUserListPlaylists,
        "current_user_list_playlists",
        limit,
    )


@mcp.tool()
def provider_current_user_list_radio_songs(
    provider_id: str,
    count: int = 20,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    """Read a provider's personal radio recommendations without starting playback."""
    provider = _provider_from_id(provider_id)
    if provider is None or not isinstance(provider, SupportsCurrentUserListRadioSongs):
        return None
    try:
        songs = provider.current_user_list_radio_songs(count)
    except Exception:
        return None
    if songs is None:
        return None
    return serialize("python", _limit_models(songs, limit))


@mcp.tool()
def provider_current_user_fav_list_songs(
    provider_id: str,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    return _provider_noarg_list(
        provider_id,
        SupportsCurrentUserFavSongsReader,
        "current_user_fav_create_songs_rd",
        limit,
    )


@mcp.tool()
def provider_current_user_fav_list_albums(
    provider_id: str,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    return _provider_noarg_list(
        provider_id,
        SupportsCurrentUserFavAlbumsReader,
        "current_user_fav_create_albums_rd",
        limit,
    )


@mcp.tool()
def provider_current_user_fav_list_artists(
    provider_id: str,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    return _provider_noarg_list(
        provider_id,
        SupportsCurrentUserFavArtistsReader,
        "current_user_fav_create_artists_rd",
        limit,
    )


@mcp.tool()
def provider_current_user_fav_list_playlists(
    provider_id: str,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    return _provider_noarg_list(
        provider_id,
        SupportsCurrentUserFavPlaylistsReader,
        "current_user_fav_create_playlists_rd",
        limit,
    )


@mcp.tool()
def provider_current_user_fav_list_videos(
    provider_id: str,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    return _provider_noarg_list(
        provider_id,
        SupportsCurrentUserFavVideosReader,
        "current_user_fav_create_videos_rd",
        limit,
    )


@mcp.tool()
def provider_playlist_list_songs(
    provider_id: str,
    playlist_id: str,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    """
    List songs in a provider playlist.
    """
    return _provider_model_list(
        provider_id,
        playlist_id,
        SupportsPlaylistSongsReader,
        "playlist_create_songs_rd",
        _build_brief_playlist,
        limit,
    )


@mcp.tool()
def provider_album_list_songs(
    provider_id: str,
    album_id: str,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    """
    List songs in a provider album.
    """
    return _provider_model_list(
        provider_id,
        album_id,
        SupportsAlbumSongsReader,
        "album_create_songs_rd",
        _build_brief_album,
        limit,
    )


@mcp.tool()
def provider_artist_list_songs(
    provider_id: str,
    artist_id: str,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    """
    List songs for a provider artist.
    """
    return _provider_model_list(
        provider_id,
        artist_id,
        SupportsArtistSongsReader,
        "artist_create_songs_rd",
        _build_brief_artist,
        limit,
    )


@mcp.tool()
def provider_artist_list_albums(
    provider_id: str,
    artist_id: str,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    """
    List albums for a provider artist.
    """
    return _provider_model_list(
        provider_id,
        artist_id,
        SupportsArtistAlbumsReader,
        "artist_create_albums_rd",
        _build_brief_artist,
        limit,
    )


@mcp.tool()
def provider_artist_list_contributed_albums(
    provider_id: str,
    artist_id: str,
    limit: int | None = None,
) -> list[dict[str, Any]] | None:
    """
    List contributed albums for a provider artist.
    """
    return _provider_model_list(
        provider_id,
        artist_id,
        SupportsArtistContributedAlbumsReader,
        "artist_create_contributed_albums_rd",
        _build_brief_artist,
        limit,
    )


@mcp.tool()
def provider_song_get(provider_id: str, song_id: str) -> dict[str, Any] | None:
    """
    Get a song model by provider and identifier.
    """
    return _provider_model_get(provider_id, song_id, SupportsSongGet, "song_get")


@mcp.tool()
def provider_album_get(provider_id: str, album_id: str) -> dict[str, Any] | None:
    """
    Get an album model by provider and identifier.
    """
    return _provider_model_get(provider_id, album_id, SupportsAlbumGet, "album_get")


@mcp.tool()
def provider_artist_get(provider_id: str, artist_id: str) -> dict[str, Any] | None:
    """
    Get an artist model by provider and identifier.
    """
    return _provider_model_get(provider_id, artist_id, SupportsArtistGet, "artist_get")


@mcp.tool()
def provider_playlist_get(provider_id: str, playlist_id: str) -> dict[str, Any] | None:
    """
    Get a playlist model by provider and identifier.
    """
    return _provider_model_get(
        provider_id, playlist_id, SupportsPlaylistGet, "playlist_get"
    )


@mcp.tool()
def provider_video_get(provider_id: str, video_id: str) -> dict[str, Any] | None:
    """
    Get a video model by provider and identifier.
    """
    return _provider_model_get(provider_id, video_id, SupportsVideoGet, "video_get")


def run_mcp_server(host: str = "127.0.0.1", port: int = 23335, debug: bool = False):
    """
    Run the MCP server in Streamable HTTP mode.
    """
    mcp.settings.debug = debug
    mcp.settings.log_level = "DEBUG" if debug else "WARNING"
    if MCP_V2:
        # MCP SDK >= 2 takes transport options in the run method, not settings.
        return mcp.run_streamable_http_async(host=host, port=port)
    mcp.settings.host = host
    mcp.settings.port = port
    return mcp.run_streamable_http_async()
