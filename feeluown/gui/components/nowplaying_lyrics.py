from typing import TYPE_CHECKING

from feeluown.gui.widgets.synced_lyric import SyncedLyricView
from feeluown.player import Lyric, State

if TYPE_CHECKING:
    from feeluown.app.gui_app import GuiApp


class NowplayingLyricView(SyncedLyricView):
    """Connect the lyric reader to the current song and transport."""

    def __init__(self, app: "GuiApp", parent=None):
        super().__init__(parent)
        self._app = app
        self._lyric: Lyric | None = None
        app.live_lyric.lyrics_changed.connect(self._sync_lyric, aioqueue=True)
        app.live_lyric.line_changed.connect(self._sync_lyric, aioqueue=True)
        app.ui.player_bar.accent_changed.connect(self._update_accent)
        self._update_accent()
        self.seek_requested.connect(self._seek)

    def _update_accent(self):
        self.set_accent(self._app.ui.player_bar.accent)

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_lyric(animated=False)

    def _sync_lyric(self, *_, animated=True):
        # Avoid measuring a whole song while the reader is hidden. Reopening
        # the same song keeps the user's reading position and selection.
        if not self.isVisible():
            return
        lyric = self._app.live_lyric.current_lyrics[0]
        if lyric is not self._lyric:
            self._lyric = lyric
            self.set_lyric(lyric)
        elif lyric is not None:
            self.set_current_index(lyric.current_index, animated=animated)

    def _seek(self, seconds):
        player = self._app.player
        player.position = seconds
        if player.state is State.paused and player.current_media:
            player.resume()


if __name__ == "__main__":
    from feeluown.gui.debug import simple_layout

    with simple_layout() as layout:
        reader = SyncedLyricView()
        preview = Lyric.from_content(
            "\n".join(
                f"[00:{i:02d}.00]Line {i + 1} · 双击跳播，滚动浏览歌词"
                for i in range(36)
            )
        )
        preview.update_position(16)
        reader.set_lyric(preview)
        reader.seek_requested.connect(
            lambda seconds: reader.set_current_index(int(seconds))
        )
        layout.addWidget(reader)
