from enum import Enum

from PyQt6.QtCore import pyqtSignal, QSize, Qt, QSignalBlocker
from PyQt6.QtWidgets import (
    QApplication,
    QTabBar,
    QWidget,
    QRadioButton,
    QHBoxLayout,
    QSizePolicy,
)
from PyQt6.QtGui import QFont, QFontMetrics, QPainter, QPalette

from feeluown.i18n import t


def mode(func):
    def wrapper(this):
        this.songs_btn.hide()
        this.albums_btn.hide()
        this.artists_btn.hide()
        this.playlists_btn.hide()
        this.desc_btn.hide()
        this.contributed_btn.hide()
        this.videos_btn.hide()
        func(this)

    return wrapper


class Tab(Enum):
    songs = 1
    albums = 2
    artists = 3
    playlists = 4
    videos = 5

    desc = 8

    contributed = 16


class TabBar(QTabBar):
    """Text tabs with stable label widths and Qt's native overflow controls."""

    HEIGHT = 44
    GAP = 26

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(self.HEIGHT)
        self.setExpanding(False)
        self.setDrawBase(False)
        self.setElideMode(Qt.TextElideMode.ElideNone)
        self.setUsesScrollButtons(True)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        self._hovered = -1

    def set_tabs(self, labels, current=0):
        with QSignalBlocker(self):
            while self.count():
                self.removeTab(self.count() - 1)
            for label in labels:
                self.addTab(label)
            self.setCurrentIndex(current)
        self._hovered = -1

    def _font(self, selected):
        font = self.font()
        font.setPixelSize(15)
        font.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Normal)
        return font

    def tabSizeHint(self, index):
        width = max(
            QFontMetrics(self._font(selected)).horizontalAdvance(self.tabText(index))
            for selected in (False, True)
        )
        return QSize(width + self.GAP, self.HEIGHT)

    def mouseMoveEvent(self, event):
        self._hovered = self.tabAt(event.pos())
        self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hovered = -1
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        color = self.palette().color(QPalette.ColorRole.WindowText)
        for index in range(self.count()):
            rect = self.tabRect(index).adjusted(0, 0, -self.GAP, 0)
            selected = index == self.currentIndex()
            painter.setFont(self._font(selected))
            painter.setPen(color)
            painter.setOpacity(
                1 if selected else 0.82 if index == self._hovered else 0.65
            )
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.tabText(index))
            if selected:
                painter.fillRect(rect.left(), self.height() - 2, rect.width(), 2, color)


class PageTabRow(QWidget):
    """Page navigation with an optional group of actions at the trailing edge."""

    def __init__(self, actions=None, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self._pinned = False
        self.tabs = TabBar(self)
        self.tabs.hide()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.tabs, 1, Qt.AlignmentFlag.AlignLeft)
        if actions is not None:
            layout.addWidget(actions)

    def set_tabs(self, labels, current=0):
        self.tabs.set_tabs(labels, current)
        self.tabs.setVisible(len(labels) > 1)
        self.update()

    def set_pinned(self, pinned):
        if self._pinned != pinned:
            self._pinned = pinned
            self.update()

    def paintEvent(self, event):
        if not self.tabs.isHidden():
            painter = QPainter(self)
            if self._pinned:
                # The scroll area may set an explicitly transparent Base on Linux.
                painter.fillRect(self.rect(), QApplication.palette().base())
            painter.setOpacity(0.11)
            painter.fillRect(
                0,
                self.contentsRect().bottom(),
                self.width(),
                1,
                self.palette().windowText(),
            )


class TableTabBarV2(QWidget):
    """
    We tried to use QTabBar as the base class, we found that QTabBar's UI
    is hard to customize.
    """

    show_songs_needed = pyqtSignal()
    show_artists_needed = pyqtSignal()
    show_albums_needed = pyqtSignal()
    show_playlists_needed = pyqtSignal()
    show_videos_needed = pyqtSignal()
    show_desc_needed = pyqtSignal()
    show_contributed_albums_needed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent=parent)

        self.songs_btn = QRadioButton(t("track"), self)
        self.albums_btn = QRadioButton(t("album"), self)
        self.artists_btn = QRadioButton(t("musician"), self)
        self.playlists_btn = QRadioButton(t("track-list"), self)
        self.videos_btn = QRadioButton(t("video"), self)
        self.desc_btn = QRadioButton(t("description"), self)
        self.contributed_btn = QRadioButton(t("track-contributed-albums"), self)
        self._layout = QHBoxLayout(self)

        self.songs_btn.clicked.connect(self.show_songs_needed.emit)
        self.albums_btn.clicked.connect(self.show_albums_needed.emit)
        self.artists_btn.clicked.connect(self.show_artists_needed.emit)
        self.desc_btn.clicked.connect(self.show_desc_needed.emit)
        self.contributed_btn.clicked.connect(self.show_contributed_albums_needed.emit)
        self.playlists_btn.clicked.connect(self.show_playlists_needed.emit)
        self.videos_btn.clicked.connect(self.show_videos_needed.emit)

        self._tab_btn_mapping = {
            Tab.songs: self.songs_btn,
            Tab.albums: self.albums_btn,
            Tab.artists: self.artists_btn,
            Tab.playlists: self.playlists_btn,
            Tab.videos: self.videos_btn,
            Tab.desc: self.desc_btn,
            Tab.contributed: self.contributed_btn,
        }

        self.check_default()
        self._setup_ui()

    def check_default(self):
        self.songs_btn.setChecked(True)

    def restore_default(self):
        self.songs_btn.setText(t("track"))
        self.albums_btn.setText(t("album"))
        self.artists_btn.setText(t("musician"))
        self.playlists_btn.setText(t("track-list"))
        self.videos_btn.setText(t("video"))
        self.check_default()

    def check(self, tab):
        self._tab_btn_mapping[tab].setChecked(True)

    @mode
    def artist_mode(self):
        self.songs_btn.show()
        self.albums_btn.show()
        self.desc_btn.show()
        self.contributed_btn.show()

    @mode
    def album_mode(self):
        self.songs_btn.show()
        self.desc_btn.show()

    @mode
    def library_mode(self):
        self.songs_btn.show()
        self.albums_btn.show()
        self.artists_btn.show()
        self.playlists_btn.show()
        self.videos_btn.show()

    def _setup_ui(self):
        self._layout.setSpacing(0)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.addWidget(self.desc_btn)
        self._layout.addWidget(self.songs_btn)
        self._layout.addWidget(self.artists_btn)
        self._layout.addWidget(self.albums_btn)
        self._layout.addWidget(self.playlists_btn)
        self._layout.addWidget(self.videos_btn)
        self._layout.addWidget(self.contributed_btn)


class TableTabBar(QTabBar):
    song = t("track")
    artist = t("musician")
    album = t("album")
    contributed_albums = t("track-contributed-albums")

    show_songs_needed = pyqtSignal()
    show_artists_needed = pyqtSignal()
    show_albums_needed = pyqtSignal()
    show_contributed_albums_needed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent=parent)

        self.tabBarClicked.connect(self.on_index_changed)
        self.setExpanding(False)
        # self.setDrawBase(False)
        self.setShape(QTabBar.Shape.TriangularNorth)

    def use(self, *tabs):
        i = self.count() - 1
        while i >= 0:
            self.removeTab(i)
            i = i - 1
        for tab in tabs:
            self.addTab(tab)

    def artist_mode(self):
        self.use(TableTabBar.song, TableTabBar.album, TableTabBar.contributed_albums)

    def library_mode(self):
        self.use(
            TableTabBar.song,
            TableTabBar.artist,
            TableTabBar.album,
            TableTabBar.contributed_albums,
        )

    def on_index_changed(self, index):
        text = self.tabText(index)
        if text == self.song:
            self.show_songs_needed.emit()
        elif text == self.artist:
            self.show_artists_needed.emit()
        elif text == self.album:
            self.show_albums_needed.emit()
        else:
            self.show_contributed_albums_needed.emit()
