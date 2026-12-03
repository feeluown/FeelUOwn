import asyncio
import argparse
from contextlib import contextmanager
import os
from types import SimpleNamespace

from PyQt6.QtCore import QDir, QTimer
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QWidget

from feeluown.debug import *  # noqa
from feeluown.gui.theme import ThemeManager
from feeluown.library import BriefSongModel, BriefUserModel, CommentModel, CommentSort
from feeluown.player import State
from feeluown.player.lyric import Line, Lyric
from feeluown.utils.compat import DefaultQEventLoopPolicy, PatchedQEventLoop
from feeluown.utils.dispatch import Signal


_MINI_PLAYER_DEBUG_LYRICS = [
    "Drag this mini player around",
    "Right-click to switch lyric styles",
    "Hover to show controls",
    "Use arrow keys after focusing it",
]


@contextmanager
def simple_qapp():
    qapp = QApplication([])
    yield qapp
    qapp.exec()


@contextmanager
def async_simple_qapp():
    app_close_event = asyncio.Event()
    qapp = QApplication([])
    qapp.aboutToQuit.connect(app_close_event.set)
    yield qapp
    asyncio.set_event_loop_policy(DefaultQEventLoopPolicy())
    asyncio.run(app_close_event.wait())


def read_dark_theme_qss():
    from feeluown.gui.theme import read_resource

    pkg_root_dir = os.path.join(os.path.dirname(__file__), "..")
    icons_dir = os.path.join(pkg_root_dir, "gui/assets/icons")
    QDir.addSearchPath("icons", icons_dir)

    qss = read_resource("common.qss")
    dark = read_resource("dark.qss")
    return qss + "\n" + dark


@contextmanager
def simple_layout(cls=QHBoxLayout, theme="", aio=False):
    func = async_simple_qapp if aio is True else simple_qapp
    with func():
        main = QWidget()
        if theme == "dark":
            main.setStyleSheet(read_dark_theme_qss())
        layout = cls(main)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        yield layout
        main.show()


class _MiniPlayerDebugPlayer:
    def __init__(self):
        self.metadata_changed = Signal()
        self.state_changed = Signal()
        self.volume_changed = Signal()
        self.position_changed = Signal()
        self.duration_changed = Signal()
        self.current_metadata = {
            "title": "Debug Song",
            "artists": ["FeelUOwn"],
            "artwork": "",
            "source": "",
        }
        self.state = State.playing
        self.position = 12
        self.duration = 180
        self.volume = 50

    def toggle(self):
        if self.state == State.playing:
            self.state = State.paused
        else:
            self.state = State.playing
        self.state_changed.emit(self.state)

    def resume(self):
        self.state = State.playing
        self.state_changed.emit(self.state)


class _MiniPlayerDebugPlaylist:
    def __init__(self):
        self.current_song = BriefSongModel(
            identifier="debug-song", source="debug", title="Debug Song",
            artists_name="FeelUOwn",
        )
        self.song_changed = Signal()
        self.play_model_stage_changed = Signal()

    def previous(self):
        print("previous")

    def next(self):
        print("next")


class _MiniPlayerDebugLiveLyric:
    def __init__(self):
        self.line_changed = Signal()
        self.lyrics_changed = Signal()
        lyric = Lyric.from_content("\n".join(
            f"[00:{index * 5 + 1:02d}]{line}"
            for index, line in enumerate(_MINI_PLAYER_DEBUG_LYRICS)
        ))
        lyric.update_position(12)
        self.current_lyrics = (lyric, None)
        self.current_line = Line(lyric.current_s, "", False)


class _DebugCommentsProvider:
    identifier = "debug"
    name = "Debug"

    def song_list_comments(self, song, *, sort=CommentSort.hot, limit=10):
        contents = [
            "这首歌总能让我想起回家的路，听到前奏就觉得安心。",
            "A quiet song for the end of a long day.",
            "耳机里是熟悉的旋律，窗外的城市慢慢亮起了灯。",
            "The small details in the arrangement get better with every listen.",
            "第一次听还是学生，现在再听，又有了不一样的感受。",
            "循环播放了一整晚，最喜欢中间那段轻轻的和声。",
            "Some songs stay with you long after the last note.",
            "希望每个认真听歌的人，今天都有一个好心情。",
            "这一句歌词刚好说出了我一直没有说出口的话。",
            "Glad I found this song today. Added it to my evening playlist.",
        ]
        likes = [19, 102, 7, 36, 248, 64, 12, 89, 305, 55]
        comments = [
            CommentModel(
                identifier=f"{song.identifier}-{index}", source="debug",
                user=BriefUserModel(
                    identifier=str(index), source="debug", name=f"Listener {index + 1}",
                ),
                content=content, liked_count=likes[index],
                time=1764547200 + index * 3600,
            )
            for index, content in enumerate(contents)
        ]
        ranked = {
            CommentSort.hot: sorted(comments, key=lambda item: item.liked_count,
                                    reverse=True),
            CommentSort.recommended: comments,
            CommentSort.latest: list(reversed(comments)),
        }
        return ranked[sort][:limit]


def create_mini_player_debug_app(theme="auto"):
    provider = _DebugCommentsProvider()
    qapp = QApplication.instance()
    app = SimpleNamespace(
        config=SimpleNamespace(THEME=theme),
        started=Signal(),
        palette=qapp.palette,
        setPalette=qapp.setPalette,
        player=_MiniPlayerDebugPlayer(),
        playlist=_MiniPlayerDebugPlaylist(),
        live_lyric=_MiniPlayerDebugLiveLyric(),
        library=SimpleNamespace(
            get=lambda source: provider if source == provider.identifier else None,
        ),
    )
    app.theme_mgr = ThemeManager(app)
    app.theme_mgr.initialize()
    return app


def start_mini_player_debug_updates(app, parent):
    def update_line():
        player = app.player
        player.position = (player.position + 5) % player.duration
        player.position_changed.emit(player.position)
        lyric = app.live_lyric.current_lyrics[0]
        lyric.update_position(player.position % (len(_MINI_PLAYER_DEBUG_LYRICS) * 5))
        app.live_lyric.current_line = Line(lyric.current_s, "", False)
        app.live_lyric.line_changed.emit(app.live_lyric.current_line)

    timer = QTimer(parent)
    timer.timeout.connect(update_line)
    timer.start(1200)
    return timer


def run_lyric_debug(argv=None):
    """Run desktop lyrics and optional sample comments without network access."""
    from PyQt6.QtGui import QKeySequence, QShortcut

    from feeluown.gui.uimain.lyric import LyricWindow
    from feeluown.task import TaskManager

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comments", action="store_true",
                        help="show multiline lyrics and sample song comments")
    parser.add_argument("--theme", choices=("auto", "light", "dark"), default="auto",
                        help="choose the preview's application theme")
    args = parser.parse_args(argv)
    qapp = QApplication([])
    qapp.setQuitOnLastWindowClosed(False)

    async def main():
        finished = asyncio.Event()
        qapp.lastWindowClosed.connect(finished.set)
        Signal.setup_aio_support()
        app = create_mini_player_debug_app(theme=args.theme)
        app.task_mgr = TaskManager()
        window = LyricWindow(app)
        QShortcut(QKeySequence.StandardKey.Quit, window).activated.connect(finished.set)
        if args.comments:
            window.set_display_mode("multiline")
        window.move(320, 120)
        window.show()
        timer = start_mini_player_debug_updates(app, window)
        if args.comments:
            window.show_comments()
        try:
            await finished.wait()
        finally:
            timer.stop()
            window.close()
            Signal.teardown_aio_support()
            pending = asyncio.all_tasks() - {asyncio.current_task()}
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)

    with PatchedQEventLoop(qapp) as loop:
        asyncio.set_event_loop(loop)
        loop.run_until_complete(main())
    asyncio.set_event_loop(None)
