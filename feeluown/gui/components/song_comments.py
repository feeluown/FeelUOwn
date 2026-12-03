import logging
from functools import partial

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)
from requests.exceptions import RequestException

from feeluown.excs import ResourceNotFound
from feeluown.gui.helpers import esc_hide_widget
from feeluown.gui.widgets.comment_list import CommentListModel, CommentListView
from feeluown.gui.widgets.labels import ElidedLineLabel
from feeluown.i18n import t
from feeluown.library import CommentSort, SupportsSongComments, SupportsSongHotComments
from feeluown.utils.aio import run_fn
from feeluown.utils.reader import create_reader


logger = logging.getLogger(__name__)


class SongCommentsWindow(QWidget):
    """A separate, scrollable window for the current song's top ten comments."""

    def __init__(self, app, parent=None):
        flags = Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint
        super().__init__(parent, flags)
        self._app = app
        self.setWindowTitle(t("lyric-comments"))
        self.setMinimumSize(360, 200)
        self.resize(500, 320)
        self._setup_ui()
        app.playlist.song_changed.connect(self._request_refresh, aioqueue=True)
        esc_hide_widget(self)

    def _setup_ui(self):
        self._song_label = ElidedLineLabel(parent=self)
        font = self._song_label.font()
        font.setBold(True)
        self._song_label.setFont(font)
        self._sort_selector = QComboBox(self)
        for sort in CommentSort:
            self._sort_selector.addItem(t(f"comments-sort-{sort.value}"), sort.value)
        self._sort_selector.currentIndexChanged.connect(self._request_refresh)
        refresh_button = QPushButton(t("comments-refresh"), self)
        refresh_button.clicked.connect(self._request_refresh)

        self._message = QLabel(self)
        self._message.setWordWrap(True)
        self.comments_view = CommentListView(parent=self, no_scroll_v=False)
        self._set_comments([])

        toolbar = QHBoxLayout()
        toolbar.addWidget(self._sort_selector)
        toolbar.addStretch(1)
        toolbar.addWidget(refresh_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.addWidget(self._song_label)
        layout.addLayout(toolbar)
        layout.addWidget(self._message)
        layout.addWidget(self.comments_view, 1)

    @property
    def comment_sort(self):
        return CommentSort(self._sort_selector.currentData())

    def set_comment_sort(self, sort):
        self._sort_selector.setCurrentIndex(
            self._sort_selector.findData(CommentSort(sort).value)
        )

    async def refresh(self):
        song = self._app.playlist.current_song
        self._set_comments([])
        if song is None:
            self._song_label.set_src_text("")
            self._song_label.setToolTip("")
            self._show_message(t("comments-no-song"))
            return
        title = song.title or song.identifier
        if song.artists_name:
            title = f"{title} · {song.artists_name}"
        self._song_label.set_src_text(title)
        self._song_label.setToolTip(title)
        provider = self._app.library.get(song.source)
        if isinstance(provider, SupportsSongComments):
            fetch = partial(
                provider.song_list_comments, song, sort=self.comment_sort, limit=10,
            )
        elif isinstance(provider, SupportsSongHotComments):
            if self.comment_sort != CommentSort.hot:
                self._show_message(t("comments-sort-unavailable"))
                return
            fetch = partial(provider.song_list_hot_comments, song)
        else:
            self._show_message(t("comments-unavailable"))
            return

        self._show_message(t("comments-loading"))
        try:
            comments = await run_fn(fetch)
        except (RequestException, ResourceNotFound):
            logger.exception("Could not load song comments")
            self._show_message(t("comments-load-failed"))
            return
        self._set_comments(comments[:10])
        if comments:
            self._message.hide()
            self.comments_view.show()
        else:
            self._show_message(t("comments-empty"))

    def _set_comments(self, comments):
        self.comments_view.setModel(CommentListModel(create_reader(comments)))

    def _show_message(self, text):
        self._message.setText(text)
        self._message.show()
        self.comments_view.hide()

    def _request_refresh(self, *_):
        if self.isVisible():
            self._app.task_mgr.run_afn_preemptive(self.refresh)

    def showEvent(self, event):
        super().showEvent(event)
        self._request_refresh()
