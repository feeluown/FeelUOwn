from typing import TYPE_CHECKING

from PyQt6.QtCore import (
    Qt,
    QModelIndex,
    QItemSelectionModel,
    QRectF,
    QSortFilterProxyModel,
)
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QMenu, QAbstractItemView, QStyle

from feeluown.utils.aio import run_fn, run_afn
from feeluown.library import (
    BriefSongModel,
    SupportsCurrentUserDislikeAddSong,
    SupportsCurrentUser,
)
from feeluown.player import PlaylistMode
from feeluown.gui.components import SongMenuInitializer
from feeluown.gui.helpers import fetch_cover_wrapper, painter_save, resize_font
from feeluown.gui.widgets.sidebar_icons import draw_collection_pixel_icon
from feeluown.gui.widgets.song_minicard_list import (
    SongMiniCardListView,
    SongMiniCardListModel,
    SongMiniCardListDelegate,
)
from feeluown.i18n import t
from feeluown.utils.reader import create_reader


if TYPE_CHECKING:
    from feeluown.app.gui_app import GuiApp


class PlayerPlaylistModel(SongMiniCardListModel):
    """
    this is a singleton class (ensured by PlayerPlaylistView)
    """

    def __init__(self, playlist, *args, **kwargs):
        reader = create_reader(playlist.list())
        super().__init__(reader, *args, **kwargs)

        self._playlist = playlist
        # PlayerPlaylistModel mirrors the live playback queue. It must not keep
        # a partially fetched _items list because playlist.songs_removed emits
        # ranges from the full queue; a shorter _items list would make Qt's
        # remove notification handlers index past the local cache.
        self._items = list(playlist.list())
        self._playlist.songs_added.connect(self.on_songs_added)
        self._playlist.songs_removed.connect(self.on_songs_removed)
        self._playlist.songs_reordered.connect(self.on_songs_reordered)

    # Disable ReaderFetchMoreMixin for the live playback queue. The model rows
    # are driven by playlist signals instead of reader pagination.
    def can_fetch_more(self, _=None):
        return False

    def canFetchMore(self, _):
        return False

    def fetchMore(self, _):
        return None

    def flags(self, index):
        flags = super().flags(index)
        data = index.data(Qt.ItemDataRole.UserRole)
        if data is not None:
            song = data[0]
            if self._playlist.is_bad(song):
                # Disable bad song.
                flags &= ~Qt.ItemFlag.ItemIsEnabled
        return flags

    def on_songs_added(self, index, count):
        if count <= 0:
            return
        if index < 0 or index > len(self._items):
            self._reset_from_playlist()
            return
        if index + count > len(self._playlist.list()):
            self._reset_from_playlist()
            return
        self.beginInsertRows(QModelIndex(), index, index + count - 1)
        # Insert from tail to front.
        while count > 0:
            self._items.insert(index, self._playlist[index + count - 1])
            count -= 1
        self.endInsertRows()

    def on_songs_removed(self, index, count):
        if count <= 0:
            return
        if index < 0 or index + count > len(self._items):
            self._reset_from_playlist()
            return
        self.beginRemoveRows(QModelIndex(), index, index + count - 1)
        while count > 0:
            self._items.pop(index + count - 1)
            count -= 1
        self.endRemoveRows()

    def on_songs_reordered(self, index, count):
        self._reset_from_playlist()

    def _reset_from_playlist(self):
        self.beginResetModel()
        self._items = list(self._playlist.list())
        self.image_cache.clear()
        self._image_colors.clear()
        self._image_fetching.clear()
        self.endResetModel()


class PlayerPlaylistFilterProxyModel(QSortFilterProxyModel):
    """Filter the live queue by title, artist or album text.

    One proxy is created per view, so filtering the playlist overlay does
    not affect other views sharing the singleton PlayerPlaylistModel.
    """

    def __init__(self, parent=None, text=""):
        super().__init__(parent)
        self._text = ""
        self.filter_by_text(text)

    @property
    def text(self):
        return self._text

    def filter_by_text(self, text):
        self._text = (text or "").strip().lower()
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row, source_parent):
        if not self._text:
            return True
        # PlayerPlaylistModel._items mirrors the queue rows 1:1 (see its
        # __init__), and reading it avoids the cover fetch data() triggers.
        # pylint: disable=protected-access
        song = self.sourceModel()._items[source_row]
        # pylint: enable=protected-access
        ctx = " ".join(
            filter(
                None,
                (
                    song.title_display,
                    song.artists_name_display,
                    song.album_name_display,
                ),
            )
        ).lower()
        return self._text in ctx


class PlaylistDelegate(SongMiniCardListDelegate):
    """A single column of songs, shared by the queue and listening history."""

    def __init__(self, app: "GuiApp", view, *args, **kwargs):
        super().__init__(view, *args, **kwargs)
        self._app = app

    def item_sizehint(self):
        viewport = self.view.viewport()
        assert viewport is not None
        # Two rows fit above the controls even at the minimum window height.
        return viewport.width(), 47 if viewport.height() < 180 else 54

    def is_fm_candidate(self, index) -> bool:
        return False

    def paint(self, painter, option, index):
        data = index.data(Qt.ItemDataRole.UserRole)
        if data is None:
            return
        song, cover = data
        playing = song == self.view.playing_song
        ink = option.palette.text().color()
        secondary = QColor(ink)
        secondary.setAlphaF(0.60)
        with painter_save(painter):
            painter.translate(option.rect.topLeft())
            self._paint_background(painter, option, playing)
            left = self._paint_cover(painter, option, cover)
            with painter_save(painter):
                painter.setPen(secondary)
                right = self._paint_duration(painter, option, index, song.duration_ms)

            provider = self._app.library.get(song.source)
            source = provider.name if provider else song.source
            subtitle = " · ".join(filter(None, (song.artists_name_display, source)))
            painter.translate(left, (option.rect.height() - 38) // 2)
            self.paint_text(
                painter,
                option.state & QStyle.StateFlag.State_Enabled,
                song.title_display,
                subtitle,
                ink,
                secondary,
                max(0, right - left),
                38,
                playing,
            )

    def _paint_background(self, painter, option, playing):
        selected = option.state & QStyle.StateFlag.State_Selected
        hovered = option.state & QStyle.StateFlag.State_MouseOver
        if playing or selected or hovered:
            shade = self.view.playing_color if playing else option.palette.text().color()
            shade = QColor(shade)
            shade.setAlphaF(0.15 if selected else 0.09 if playing else 0.05)
            rect = option.rect
            with painter_save(painter):
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(shade)
                painter.drawRoundedRect(
                    QRectF(8, 1, rect.width() - 16, rect.height() - 2), 6, 6
                )

    def _paint_cover(self, painter, option, cover):
        side = min(38, option.rect.height() - 8)
        with painter_save(painter):
            painter.translate(16, (option.rect.height() - side) // 2)
            border = option.palette.text().color()
            border.setAlphaF(0.12)
            if isinstance(cover, QColor) or cover is None:
                self.paint_pixmap(painter, border, border, side, side, 4)
                draw_collection_pixel_icon(
                    painter, "vinyl", side / 2, side / 2,
                    palette=option.palette, festive=False,
                )
            else:
                self.paint_pixmap(painter, border, cover, side, side, 4)
        return 16 + side + 10

    def _paint_duration(self, painter, option, index, duration):
        font = painter.font()
        resize_font(font, -1)
        painter.setFont(font)
        candidate = t("fm-candidate-badge") if self.is_fm_candidate(index) else ""
        metrics = painter.fontMetrics()
        reserved = max(metrics.horizontalAdvance(s) for s in (duration, candidate))
        left = option.rect.width() - 18 - reserved
        box = QRectF(left, 0, reserved, option.rect.height())
        align = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        if candidate:
            box.setHeight(option.rect.height() / 2)
            painter.drawText(box, align, candidate)
            box.translate(0, box.height())
        painter.drawText(box, align, duration)
        return left - 12


class FMCandidatePlaylistDelegate(PlaylistDelegate):
    def is_fm_candidate(self, index) -> bool:
        if not index.isValid():
            return False
        playlist = self._app.playlist
        if playlist.mode is not PlaylistMode.fm:
            return False
        row = index.row()
        model = self.view.model()
        if isinstance(model, PlayerPlaylistFilterProxyModel):
            row = model.mapToSource(index).row()
        songs = playlist.list()
        if not 0 <= row < len(songs):
            return False
        current_row = playlist.current_song_index()
        return current_row is None or row > current_row


class PlayerPlaylistView(SongMiniCardListView):
    _model = None

    def __init__(self, app: "GuiApp", *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._app = app

        self.play_song_needed.connect(self._app.playlist.play_model)
        if PlayerPlaylistView._model is None:
            PlayerPlaylistView._model = PlayerPlaylistModel(
                self._app.playlist,
                fetch_cover_wrapper(self._app),
            )
        self._filter_model = PlayerPlaylistFilterProxyModel(self)
        self._filter_model.setSourceModel(PlayerPlaylistView._model)
        self.setModel(self._filter_model)

    @property
    def source_model(self):
        """The shared (unfiltered) PlayerPlaylistModel behind the proxy."""
        return self._filter_model.sourceModel()

    @property
    def filter_model(self):
        return self._filter_model

    @property
    def filter_text(self):
        return self._filter_model.text

    def set_filter_text(self, text):
        self._filter_model.filter_by_text(text)

    def _view_index_for_source_row(self, row):
        if row is None or not isinstance(row, int) or row < 0:
            return QModelIndex()
        source_model = self._filter_model.sourceModel()
        if source_model is None or row >= source_model.rowCount():
            return QModelIndex()
        return self._filter_model.mapFromSource(source_model.index(row, 0))

    def _view_index_for_song(self, song):
        if song is None:
            return QModelIndex()
        if song is self._app.playlist.current_song:
            row = self._app.playlist.current_song_index()
            if isinstance(row, int):
                return self._view_index_for_source_row(row)
        try:
            row = list(self._app.playlist.list()).index(song)
        except (TypeError, ValueError):
            return QModelIndex()
        return self._view_index_for_source_row(row)

    def _current_view_index(self):
        return self._view_index_for_song(self._app.playlist.current_song)

    def _playing_row_visible(self, height):
        index = self._view_index_for_song(self.playing_song)
        if not index.isValid():
            return False
        rect = self.visualRect(index)
        return 0 <= rect.center().y() < height

    def set_playing_song(self, song, color):
        follow = song != self.playing_song and self._playing_row_visible(self.height())
        super().set_playing_song(song, color)
        if follow:
            self.locate_current_song()

    def resizeEvent(self, event):
        # Recenter on resize only if the user hasn't scrolled away.
        previous = event.oldSize().height()
        follow = (
            previous > 0 and event.size().height() != previous
            and self._playing_row_visible(previous)
        )
        super().resizeEvent(event)
        if follow:
            self.locate_current_song()

    def locate_current_song(self):
        hint = (
            QAbstractItemView.ScrollHint.PositionAtTop
            if self.height() < 150
            else QAbstractItemView.ScrollHint.PositionAtCenter
        )
        self.scroll_to_current_song(hint, select=False)

    def contextMenuEvent(self, e):
        indexes = self.selectedIndexes()
        if not indexes:
            return

        songs = [index.data(Qt.ItemDataRole.UserRole)[0] for index in indexes]
        menu = QMenu()
        if self._app.playlist.mode is PlaylistMode.fm:
            btn_text = t("fm-radio-current-song-dislike")
        else:
            btn_text = t("track-playlist-remove")
        action = menu.addAction(btn_text)
        action.triggered.connect(lambda: self._remove_songs(songs))

        # Just hide the action instead of making it disabled when conditions are not met.
        # Because this function is not supported by most providers,
        # and (I think) most users do not use it frequently.
        if len(songs) == 1:
            song = songs[0]
            provider = self._app.library.get(song.source)
            if (
                isinstance(provider, SupportsCurrentUserDislikeAddSong)
                and isinstance(provider, SupportsCurrentUser)
                and provider.has_current_user()
            ):
                action_dislike = menu.addAction(t("track-provider-blacklist-add"))
                action_dislike.triggered.connect(
                    lambda: run_afn(self._dislike_and_remove_songs, songs)
                )

        if len(songs) == 1:
            menu.addSeparator()
            SongMenuInitializer(self._app, songs[0]).apply(menu)
        menu.exec(e.globalPos())

    def scroll_to_current_song(
        self,
        hint=QAbstractItemView.ScrollHint.PositionAtCenter,
        *,
        select=True,
    ):
        """Views with a playback indicator can leave the user selection intact."""
        index = self._current_view_index()
        if index.isValid():
            if select:
                self.selectionModel().select(
                    index, QItemSelectionModel.SelectionFlag.SelectCurrent
                )
            self.scrollTo(index, hint)
        return index

    async def _dislike_and_remove_songs(self, songs):
        song: BriefSongModel = songs[0]
        provider = self._app.library.get(song.source)
        assert isinstance(provider, SupportsCurrentUserDislikeAddSong)
        self._app.show_msg(t("track-provider-blacklist-adding"), timeout=3000)
        ok = await run_fn(provider.current_user_dislike_add_song, song)
        if ok:
            self._app.show_msg(t("track-provider-blacklist-add-succ"))
        else:
            self._app.show_msg(t("track-provider-blacklist-add-fail"), timeout=3000)
        self._remove_songs(songs)

    def _remove_songs(self, songs):
        for song in songs:
            playlist_songs = self._app.playlist.list()
            if (
                self._app.playlist.mode is PlaylistMode.fm
                # playlist_songs should not be empty, just for robustness
                and playlist_songs
                and song == self._app.playlist.current_song
                and playlist_songs[-1] == song
            ):
                self._app.show_msg(
                    t("track-radio-mode-remove-latest"),
                    timeout=3000,
                )
                self._app.playlist.next()
            else:
                self._app.playlist.remove(song, by_user=True)
