import asyncio
import logging
from html import escape

from PyQt6.QtCore import QEvent, Qt, QTimer
from PyQt6.QtGui import QGuiApplication, QPalette
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QScrollBar,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from requests.exceptions import RequestException

from feeluown.excs import ResourceNotFound
from feeluown.gui.components import SongMVTextButton
from feeluown.gui.helpers import ItemViewNoScrollMixin
from feeluown.gui.widgets.comment_list import CommentListModel, CommentListView
from feeluown.gui.widgets.cover_label import CoverLabelV2
from feeluown.gui.widgets.labels import ElidedLineLabel, PageTitle
from feeluown.gui.widgets.lyric import LyricView
from feeluown.gui.widgets.song_minicard_list import (
    SongMiniCardListDelegate,
    SongMiniCardListModel,
    SongMiniCardListView,
)
from feeluown.gui.widgets.tabbar import PageTabRow
from feeluown.gui.widgets.textbtn import TextButton
from feeluown.i18n import t
from feeluown.library import (
    AlbumModel,
    SongModel,
    SupportsSongComments,
    SupportsSongHotComments,
    SupportsSongLyric,
    SupportsSongSimilar,
    reverse,
)
from feeluown.player import Lyric
from feeluown.utils.aio import run_fn
from feeluown.utils.reader import create_reader

logger = logging.getLogger(__name__)


class SongCredits(QLabel):
    """Artist and album links in the current theme's text color."""

    def __init__(self, app):
        super().__init__()
        self._app = app
        self._models = []
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.setWordWrap(True)
        self.setMinimumWidth(1)
        self.linkActivated.connect(self._open_model)
        font = self.font()
        font.setPixelSize(16)
        font.setBold(True)
        self.setFont(font)

    def set_models(self, artists, album):
        self._models = [*artists, album] if album else artists
        self._refresh()

    def _open_model(self, index):
        self._app.browser.goto(model=self._models[int(index)])

    def _refresh(self):
        color = self.palette().windowText().color().name()
        self.setText(
            "&nbsp; / &nbsp;".join(
                f'<a href="{i}" style="color:{color};text-decoration:none">'
                f"{escape(model.name_display)}</a>"
                for i, model in enumerate(self._models)
            )
        )

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and self._models:
            self._refresh()


class _SongSections(QStackedWidget):
    """Only the active tab contributes to the height of the scrollable page."""

    def sizeHint(self):
        section = self.currentWidget()
        return section.sizeHint() if section else super().sizeHint()

    def minimumSizeHint(self):
        section = self.currentWidget()
        return section.minimumSizeHint() if section else super().minimumSizeHint()

    def hasHeightForWidth(self):
        return False


class _SongLyrics(ItemViewNoScrollMixin, LyricView):
    def sizeHint(self):
        size = super().sizeHint()
        # A hidden tab may already have scrolled to the current line.
        size.setHeight(size.height() + self.verticalOffset() + self.spacing())
        return size


class SongExploreView(QWidget):
    def __init__(self, app, song, provider):
        super().__init__()
        self.setBackgroundRole(QPalette.ColorRole.Base)
        self._app = app
        self._song = song
        self._provider = provider
        self._scrollbar: QScrollBar
        self.title_label = PageTitle(size=27)
        self.credits = SongCredits(app)
        self.meta_label = ElidedLineLabel()
        self.meta_label.setObjectName("detail_meta")
        self.meta_label.setTextFormat(Qt.TextFormat.PlainText)
        self.meta_label.setMinimumWidth(1)
        self.cover_label = CoverLabelV2(app=app, radius=6)
        self.play_btn = TextButton("▶︎  " + t("track-start-play"))
        self.play_mv_btn = SongMVTextButton(app)
        self.copy_web_url_btn = TextButton(t("track-webpage-url-copy"))
        self.page_tabs = PageTabRow()
        self.body = _SongSections()
        self.comments_view = CommentListView(delegate_options={"vertical_margin": 17})
        self.comments_view.initialize()
        self.lyric_view = _SongLyrics(parent=self)
        self.similar_songs_view = SongMiniCardListView(fixed_row_count=-1)
        self._setup_ui()
        self.play_btn.clicked.connect(lambda: app.playlist.play_model(self._song))
        self.similar_songs_view.play_song_needed.connect(app.playlist.play_model)
        self.page_tabs.tabs.currentChanged.connect(self._switch_section)

    def _setup_ui(self):
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(20, 20, 20, 0)
        self._layout.setSpacing(14)
        header = QHBoxLayout()
        header.setSpacing(22)
        self._layout.addLayout(header)
        self.cover_label.setFixedSize(156, 156)
        header.addWidget(self.cover_label, alignment=Qt.AlignmentFlag.AlignTop)

        self._info = QVBoxLayout()
        self._info.setSpacing(10)
        self._info.setContentsMargins(0, 4, 0, 2)
        header.addLayout(self._info, 1)
        self._info.addWidget(self.title_label)
        self._info.addWidget(self.credits)
        self._info.addWidget(self.meta_label)
        self._info.addStretch()
        self._actions = QWidget()
        actions = QHBoxLayout(self._actions)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(9)
        for button in (self.play_btn, self.play_mv_btn, self.copy_web_url_btn):
            button.setFixedHeight(32)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setProperty(
                "pageAction", "primary" if button is self.play_btn else "secondary"
            )
            actions.addWidget(button)
        actions.addStretch()
        self._info.addWidget(self._actions)
        self.play_mv_btn.hide()
        self.copy_web_url_btn.hide()

        sections = QVBoxLayout()
        sections.setSpacing(0)
        sections.addWidget(self.page_tabs)
        sections.addWidget(self.body, 1)
        self._layout.addLayout(sections, 1)
        self.page_tabs.raise_()
        font = self.font()
        font.setPixelSize(14)
        self.comments_view.setFont(font)
        font.setPixelSize(15)
        self.lyric_view.setFont(font)
        self.lyric_view.setSpacing(6)
        self.lyric_view.setContentsMargins(0, 12, 0, 0)
        self.similar_songs_view.setItemDelegate(
            SongMiniCardListDelegate(
                self.similar_songs_view,
                card_min_width=225,
                card_height=44,
                card_padding=(2, 10, 0, 6),
            )
        )

    @property
    def _tabs_top(self):
        return self.body.y() - self.page_tabs.height()

    def _switch_section(self, index):
        # Start the next section at its first row without revealing a hidden cover.
        if self._scrollbar.value() > self._tabs_top:
            self._scrollbar.setValue(self._tabs_top)
        self.body.setCurrentIndex(index)
        self.body.updateGeometry()
        if self.lyric_view.isVisible():
            # Wait for the page to adopt the new section's scroll range.
            QTimer.singleShot(0, self._follow_lyric)

    def event(self, event):
        result = super().event(event)
        if event.type() in (
            QEvent.Type.Move,
            QEvent.Type.Resize,
            QEvent.Type.LayoutRequest,
        ):
            row = self.page_tabs
            if not row.tabs.isHidden():
                top = self._tabs_top
                row.set_pinned(-self.y() > top)
                row.move(row.x(), max(top, -self.y()))
        return result

    def eventFilter(self, view, event):
        # Wrapped comments and the card grid change height with the page width.
        if event.type() == QEvent.Type.Show or (
            event.type() == QEvent.Type.Resize
            and event.size().width() != event.oldSize().width()
        ):
            view.doItemsLayout()
            view.adjust_height()
        return False

    def _on_line_changed(self, line):
        self.lyric_view.on_line_changed(line)
        if self.lyric_view.isVisible():
            self.lyric_view.adjust_height()
            self._follow_lyric(from_playback=True)

    def _follow_lyric(self, *, from_playback=False):
        view = self.lyric_view
        if not view.isVisible() or view.currentItem() is None:
            return
        center = view.visualItemRect(view.currentItem()).center()
        y = view.mapTo(self, center).y()
        height = self._scrollbar.pageStep()
        # Don't jump past the header when opening a song midway through playback.
        if from_playback and self._scrollbar.value() == 0 and y > height:
            return
        self._scrollbar.setValue(y - (height + self.page_tabs.height()) // 2)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = self.contentsRect().width()
        size = min(156, max(92, width // 4))
        self.cover_label.setFixedSize(size, size)
        # On narrow windows give the controls the full width below the cover.
        if width < 440 and self._info.indexOf(self._actions) >= 0:
            self._layout.insertWidget(1, self._actions)
        elif width >= 440 and self._layout.indexOf(self._actions) >= 0:
            self._info.addWidget(self._actions)

    async def render(self, scrollbar: QScrollBar):  # type: ignore[override]
        self._scrollbar = scrollbar
        self.title_label.set_src_text(self._song.title_display)
        try:
            self._song = await run_fn(self._app.library.song_upgrade, self._song)
        except (ResourceNotFound, RequestException):
            # The brief model still provides playback, title and artist names.
            logger.info("Could not upgrade %s", self._song, exc_info=True)
        song = self._song
        self.title_label.set_src_text(song.title)
        self.play_mv_btn.bind_song(song)
        self._show_info(song.album if isinstance(song, SongModel) else None)

        sections = list(self._sections())
        self.page_tabs.set_tabs([t(section[0]) for section in sections])
        loads = []
        for _, view, load, empty in sections:
            section = QStackedWidget()
            self.body.addWidget(section)
            message = QLabel(t("radio-card-loading"))
            message.setTextFormat(Qt.TextFormat.PlainText)
            message.setWordWrap(True)
            message.setAlignment(Qt.AlignmentFlag.AlignCenter)
            section.addWidget(message)
            section.addWidget(view)
            view.installEventFilter(self)
            loads.append(self._load_section(section, message, load, t(empty)))

        await asyncio.gather(
            self._load_cover(), self._load_mv(), self._load_url(), *loads
        )

    def _sections(self):
        comments = isinstance(
            self._provider, (SupportsSongComments, SupportsSongHotComments)
        )
        similar = isinstance(self._provider, SupportsSongSimilar)
        lyrics = isinstance(self._provider, SupportsSongLyric) or (
            self._app.playlist.current_song == self._song
        )
        if comments:
            yield (
                "track-hot-comments",
                self.comments_view,
                self._load_comments,
                "comments-empty",
            )
        if lyrics or not (comments or similar):
            yield (
                "track-lyrics",
                self.lyric_view,
                self._load_lyrics,
                "lyric-not-available",
            )
        if similar:
            yield (
                "similar-tracks",
                self.similar_songs_view,
                self._load_similar,
                "similar-tracks-empty",
            )

    def _show_info(self, album):
        song = self._song
        parts = [self._provider.name]
        if isinstance(song, SongModel):
            self.credits.set_models(song.artists, album)
            date = song.date or (
                album.released if isinstance(album, AlbumModel) else ""
            )
            parts.extend([date[:10], song.genre])
        else:
            self.credits.setText(
                escape(
                    "  /  ".join(
                        part for part in (song.artists_name, song.album_name) if part
                    )
                )
            )
        self.credits.setVisible(bool(self.credits.text()))
        parts.append(song.duration_ms)
        text = "   ·   ".join(part for part in parts if part)
        self.meta_label.set_src_text(text)
        self.meta_label.setToolTip(text)

    async def _load_cover(self):
        song = self._song
        album = song.album if isinstance(song, SongModel) else None
        try:
            if album is not None:
                album = await run_fn(self._app.library.album_upgrade, album)
                self._show_info(album)
        except (ResourceNotFound, RequestException):
            album = None
        model: AlbumModel | SongModel
        if isinstance(album, AlbumModel) and album.cover:
            model, suffix = album, "/cover"
        elif isinstance(song, SongModel) and song.pic_url:
            model, suffix = song, "/pic_url"
        else:
            self.cover_label.hide()
            return
        try:
            media = await run_fn(self._app.library.model_get_cover_media, model)
            await self.cover_label.show_cover_media(media, reverse(model) + suffix)
        except (ResourceNotFound, RequestException):
            self.cover_label.hide()
        else:
            self.cover_label.setVisible(self.cover_label.drawer.get_img() is not None)

    async def _load_url(self):
        try:
            url = await run_fn(self._app.library.song_get_web_url, self._song)
        except (ResourceNotFound, RequestException):
            return

        if not url:
            return

        def copy_link():
            clipboard = QGuiApplication.clipboard()
            assert clipboard is not None
            clipboard.setText(url)
            self._app.show_msg(t("track-webpage-url-copied", url=url))

        self.copy_web_url_btn.clicked.connect(copy_link)
        self.copy_web_url_btn.show()

    async def _load_mv(self):
        try:
            mv = await self.play_mv_btn.get_mv()
        except (ResourceNotFound, RequestException):
            return
        self.play_mv_btn.setVisible(mv is not None)

    async def _load_section(self, section, message, load, empty):
        try:
            available = await load()
        except ResourceNotFound:
            available = False
        except RequestException as exc:
            message.setText(t("provider-network-error", errorMessage=str(exc)))
            return
        if available:
            section.setCurrentIndex(1)
        else:
            message.setText(empty)

    async def _load_comments(self):
        if isinstance(self._provider, SupportsSongComments):
            comments = await run_fn(self._provider.song_list_comments, self._song)
        else:
            comments = await run_fn(self._provider.song_list_hot_comments, self._song)
        if comments:
            self.comments_view.setModel(CommentListModel(create_reader(comments)))
        return bool(comments)

    async def _load_similar(self):
        songs = await run_fn(self._provider.song_list_similar, self._song)
        if songs:
            self.similar_songs_view.setModel(
                SongMiniCardListModel.create(songs, self._app)
            )
        return bool(songs)

    async def _load_lyrics(self):
        if self._app.playlist.current_song == self._song:
            lyric = self._app.live_lyric.current_lyrics[0]
            self._app.live_lyric.line_changed.connect(
                self._on_line_changed, weak=True
            )
        else:
            model = await run_fn(self._app.library.song_get_lyric, self._song)
            lyric = (
                Lyric.from_content(model.content) if model and model.content else None
            )
        self.lyric_view.set_lyric(lyric)
        self.lyric_view.adjust_height()
        return self.lyric_view.count() > 0
