from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QMenu

from feeluown.utils.aio import run_afn
from feeluown.media import MediaType
from feeluown.i18n import t

if TYPE_CHECKING:
    from feeluown.app.gui_app import GuiApp


class SongSourceTag(QLabel):
    default_text = t("music-source")

    def __init__(self, app: "GuiApp", font_size=12, parent=None):
        super().__init__(text=SongSourceTag.default_text, parent=parent)
        self._app = app

        font = self.font()
        font.setPixelSize(font_size)
        self.setFont(font)

        self._source = self.default_text
        self._bitrate = 0
        self._compact = False
        self._width_limit = None

        self._app.player.metadata_changed.connect(
            self.on_metadata_changed, aioqueue=True
        )
        self._app.player.audio_bitrate_changed.connect(
            self.on_audio_bitrate_changed, aioqueue=True
        )

    def contextMenuEvent(self, e):
        # pylint: disable=unnecessary-direct-lambda-call
        # FIXME(wuliaotc): Disable the menu when switching provider
        song = self._app.playlist.current_song
        if song is None:
            return

        menu = QMenu()
        submenu = menu.addMenu(t("track-smart-standby"))
        for provider in self._app.library.list():
            pid = provider.identifier
            if pid == song.source:
                continue
            action = submenu.addAction(provider.name)
            action.triggered.connect(
                (lambda x: lambda: run_afn(self._switch_provider, x))(pid)
            )
        menu.exec(e.globalPos())

    def on_audio_bitrate_changed(self, bitrate):
        if bitrate is not None:
            old_bitrate = self._bitrate
            new_bitrate = bitrate // 1000
            # mpv's audio bitrate calculated on the packet level,
            # only update text when the bitrate changes a lot.
            self._bitrate = new_bitrate
            if new_bitrate - old_bitrate > 10:
                self.update_text()

    def on_metadata_changed(self, metadata):
        self._bitrate = 0
        if not metadata:
            self._source = ""
        else:
            self._source = t("track-unknown-source")
            # Fill source name.
            source = metadata.get("source", "")
            if source:
                source_name_map = {
                    p.identifier: p.name for p in self._app.library.list()
                }
                self._source = source_name_map.get(source, self._source)

            # Fill audio bitrate info if available.
            media = self._app.player.current_media
            if media is not None and media.type_ == MediaType.audio:
                props = media.props
                if props.bitrate:
                    self._bitrate = props.bitrate
        self.update_text()

    def set_compact(self, compact, *, width_limit=None):
        if self._compact != compact or self._width_limit != width_limit:
            self._compact = compact
            self._width_limit = width_limit
            self.update_text()

    def update_text(self):
        source = self._source or self.default_text
        text = source
        if self._source and self._bitrate:
            text += f"   {self._bitrate}kbps"
        visible = source if self._compact else text
        if self._width_limit is not None:
            metrics = self.fontMetrics()
            if metrics.horizontalAdvance(visible) > self._width_limit:
                visible = metrics.elidedText(
                    source, Qt.TextElideMode.ElideRight, self._width_limit
                )
        self.setText(visible)
        self.setToolTip(text if visible != text else "")

    async def _switch_provider(self, provider_id):
        song = self._app.playlist.current_song
        songs = await self._app.library.a_list_song_standby_v2(
            song, source_in=[provider_id]
        )
        if songs:
            standby, media = songs[0]
            assert standby != song
            self._app.show_msg(t("track-fallback-to-standby", standby=standby))
            self._app.playlist.set_current_song_with_media(standby, media)
            self._app.playlist.remove(song)
        else:
            self._app.show_msg(t("track-fallback-failed", providerName=provider_id))
