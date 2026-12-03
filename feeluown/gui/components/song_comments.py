import logging
import math
from datetime import datetime
from functools import partial

from PyQt6.QtCore import Qt, QRect, QRectF, QPoint, QSize
from PyQt6.QtGui import (
    QAbstractTextDocumentLayout, QBrush, QColor, QFont, QFontMetrics, QGradient,
    QLinearGradient, QPainter, QPainterPath, QPalette, QTextDocument, QTextOption,
)
from PyQt6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
    QPushButton, QSizeGrip,
    QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget,
)
from requests.exceptions import RequestException

from feeluown.excs import ResourceNotFound
from feeluown.gui.helpers import esc_hide_widget
from feeluown.gui.theme import DARK, MacOSDark
from feeluown.gui.widgets.comment_list import CommentListModel, CommentListView
from feeluown.gui.widgets.labels import ElidedLineLabel
from feeluown.i18n import human_readable_number, t
from feeluown.library import CommentSort, SupportsSongComments, SupportsSongHotComments
from feeluown.utils.aio import run_fn
from feeluown.utils.reader import create_reader


logger = logging.getLogger(__name__)


def _text_color(palette, alpha=255):
    color = palette.color(QPalette.ColorRole.Text)
    color.setAlpha(alpha)
    return color


class _CommentDelegate(QStyledItemDelegate):
    """Quiet metadata around readable comment text on a desktop card."""

    def _fonts(self, option):
        body = QFont(option.font)
        metadata = QFont(body)
        metadata.setPixelSize(12)
        return body, metadata

    def _content(self, comment):
        content = comment.content
        if comment.parent is not None:
            content += f"\n\n{comment.parent.user_name}：{comment.parent.content}"
        return content

    def _body_document(self, font, width, content):
        document = QTextDocument()
        document.setDocumentMargin(0)
        document.setDefaultFont(font)
        option = document.defaultTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        document.setDefaultTextOption(option)
        document.setPlainText(content)
        document.setTextWidth(width)
        return document

    def sizeHint(self, option, index):
        body, metadata = self._fonts(option)
        width = self.parent().viewport().width() - 12
        content = self._content(index.data(Qt.ItemDataRole.UserRole))
        height = math.ceil(self._body_document(body, width, content).size().height())
        return QSize(width, height + QFontMetrics(metadata).height() * 2 + 40)

    def paint(self, painter, option, index):
        comment = index.data(Qt.ItemDataRole.UserRole)
        body, metadata = self._fonts(option)
        fm = QFontMetrics(metadata)
        width = option.rect.width() - 12
        palette = self.parent().window().palette()
        painter.save()
        painter.translate(option.rect.topLeft() + QPoint(0, 12))
        painter.setFont(metadata)
        painter.setPen(_text_color(palette, 170))
        likes = (
            f"♥ {human_readable_number(comment.liked_count)}"
            if comment.liked_count != -1 else ""
        )
        name_width = width - fm.horizontalAdvance(likes) - 16
        painter.drawText(QRect(0, 0, name_width, fm.height()),
                         Qt.AlignmentFlag.AlignLeft,
                         fm.elidedText(comment.user.name, Qt.TextElideMode.ElideRight,
                                       name_width))
        painter.drawText(QRect(0, 0, width, fm.height()),
                         Qt.AlignmentFlag.AlignRight, likes)

        document = self._body_document(body, width, self._content(comment))
        painter.save()
        painter.translate(0, fm.height() + 8)
        context = QAbstractTextDocumentLayout.PaintContext()
        context.palette = palette
        document.documentLayout().draw(painter, context)
        painter.restore()
        if comment.time:
            painter.setFont(metadata)
            painter.setPen(_text_color(palette, 140))
            painter.drawText(
                QRect(0, fm.height() + math.ceil(document.size().height()) + 16,
                      width, fm.height()),
                Qt.AlignmentFlag.AlignLeft,
                datetime.fromtimestamp(comment.time).strftime("%Y-%m-%d %H:%M"),
            )
        if index.row() < index.model().rowCount() - 1:
            painter.setPen(_text_color(palette, 28))
            y = option.rect.height() - 13
            painter.drawLine(0, y, width, y)
        painter.restore()


class _ResizeGrip(QSizeGrip):
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(_text_color(self.window().palette(), 140))
        for offset in (4, 8, 12):
            painter.drawLine(self.width() - offset, self.height() - 2,
                             self.width() - 2, self.height() - offset)


class SongCommentsWindow(QWidget):
    """A separate, scrollable window for the current song's top ten comments."""

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self._app = app
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(t("lyric-comments"))
        self.setMinimumSize(360, 240)
        self.resize(500, 360)
        self._setup_ui()
        # Wait until Qt finishes repolishing widgets for the system theme change.
        app.theme_mgr.theme_changed.connect(
            self._setup_style, Qt.ConnectionType.QueuedConnection,
        )
        app.playlist.song_changed.connect(self._request_refresh, aioqueue=True)
        esc_hide_widget(self)

    def _setup_ui(self):
        self._setup_style(self._app.theme_mgr.theme)
        self._header = QWidget(self)
        self._header.setCursor(Qt.CursorShape.SizeAllCursor)
        self._song_label = ElidedLineLabel(parent=self._header)
        self._song_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        font = self._song_label.font()
        font.setPixelSize(14)
        font.setWeight(QFont.Weight.DemiBold)
        self._song_label.setFont(font)
        close_button = self._create_button("×", t("comments-close"), self.hide)
        header = QHBoxLayout(self._header)
        header.setContentsMargins(0, 0, 0, 0)
        header.addWidget(self._song_label, 1)
        header.addWidget(close_button)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(4)
        self._sort_group = QButtonGroup(self)
        for sort in (CommentSort.hot, CommentSort.recommended, CommentSort.latest):
            button = self._create_sort_button(sort)
            self._sort_group.addButton(button)
            button.setChecked(sort == CommentSort.hot)
            toolbar.addWidget(button)
        self._sort_group.buttonToggled.connect(self._on_sort_changed)
        self._refresh_button = self._create_button(
            "↻", t("comments-refresh"), self._request_refresh,
        )

        self._message = QLabel(self)
        self._message.setWordWrap(True)
        self._message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._message.setObjectName("commentMessage")
        self.comments_view = CommentListView(parent=self, no_scroll_v=False)
        self._setup_comments_view()

        toolbar.addStretch(1)
        toolbar.addWidget(self._refresh_button)
        grip = _ResizeGrip(self)
        grip.setFixedSize(14, 14)
        grip.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 12, 16, 10)
        layout.setSpacing(8)
        layout.addWidget(self._header)
        layout.addLayout(toolbar)
        layout.addWidget(self._message, 1)
        layout.addWidget(self.comments_view, 1)
        layout.addWidget(grip, 0, Qt.AlignmentFlag.AlignRight)

    def _setup_comments_view(self):
        font = self.comments_view.font()
        font.setPixelSize(15)
        self.comments_view.setFont(font)
        self.comments_view.setItemDelegate(_CommentDelegate(self.comments_view))
        self.comments_view.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.comments_view.setVerticalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel,
        )
        self.comments_view.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
        )
        self.comments_view.setWordWrap(True)
        self.comments_view.setAutoFillBackground(False)
        self.comments_view.viewport().setAutoFillBackground(False)
        fade = QLinearGradient(0, 0, 0, 1)
        fade.setCoordinateMode(QGradient.CoordinateMode.ObjectBoundingMode)
        fade.setColorAt(0, Qt.GlobalColor.black)
        fade.setColorAt(0.88, Qt.GlobalColor.black)
        fade.setColorAt(1, Qt.GlobalColor.transparent)
        effect = QGraphicsOpacityEffect(self.comments_view)
        effect.setOpacity(1)
        effect.setOpacityMask(QBrush(fade))
        effect.setEnabled(False)
        self.comments_view.setGraphicsEffect(effect)
        scrollbar = self.comments_view.verticalScrollBar()
        scrollbar.valueChanged.connect(
            lambda value: effect.setEnabled(value < scrollbar.maximum()),
        )
        scrollbar.rangeChanged.connect(
            lambda _minimum, maximum: effect.setEnabled(scrollbar.value() < maximum),
        )
        self._set_comments([])

    def _setup_style(self, theme):
        palette = self.palette()
        if theme in (DARK, MacOSDark):
            background, foreground = QColor("#171921"), QColor("#ebeff5")
        else:
            background, foreground = QColor("#f8f9fb"), QColor("#20232b")
        for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText,
                     QPalette.ColorRole.ButtonText):
            palette.setColor(role, foreground)
        for role in (QPalette.ColorRole.Window, QPalette.ColorRole.Base):
            palette.setColor(role, background)
        rgb = f"{foreground.red()}, {foreground.green()}, {foreground.blue()}"
        self.setStyleSheet(f"""
            QLabel {{ color: {foreground.name()}; background: transparent; }}
            QLabel#commentMessage {{ color: rgba({rgb}, 170); padding: 20px; }}
            QPushButton#commentSort {{
                color: rgba({rgb}, 170); background: transparent;
                border: 1px solid transparent; border-radius: 8px;
                padding: 5px 12px; min-height: 18px; font-size: 12px;
            }}
            QPushButton#commentSort:hover {{ background: rgba({rgb}, 16); }}
            QPushButton#commentSort:checked {{
                color: {foreground.name()}; background: rgba({rgb}, 22);
                border-color: rgba({rgb}, 45); font-weight: 600;
            }}
            QPushButton#commentSort:focus {{ border-color: rgba({rgb}, 100); }}
            QToolButton {{
                color: {foreground.name()}; background: transparent; border: none;
                border-radius: 8px; font-size: 20px;
            }}
            QToolButton:hover {{ background: rgba({rgb}, 28); }}
            QToolButton:pressed {{ background: rgba({rgb}, 45); }}
            QListView {{ background: transparent; border: none; outline: none; }}
            QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px 0; }}
            QScrollBar::handle:vertical {{
                background: rgba({rgb}, 70); border-radius: 3px;
                min-height: 28px;
            }}
            QScrollBar::handle:vertical:hover {{ background: rgba({rgb}, 110); }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                background: transparent;
            }}
        """)
        # Repolishing the stylesheet can restore the previous palette.
        self.setPalette(palette)
        self.update()

    def _create_sort_button(self, sort):
        button = QPushButton(t(f"comments-sort-{sort.value}"), self)
        button.setObjectName("commentSort")
        button.setProperty("sort", sort.value)
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.ensurePolished()
        font = QFont(button.font())
        font.setWeight(QFont.Weight.DemiBold)
        # Checked-state QSS changes the paint font without updating sizeHint.
        button.setMinimumWidth(
            button.sizeHint().width()
            + QFontMetrics(font).horizontalAdvance(button.text())
            - button.fontMetrics().horizontalAdvance(button.text())
        )
        return button

    def _create_button(self, text, label, callback):
        button = QToolButton(self)
        button.setText(text)
        button.setToolTip(label)
        button.setAccessibleName(label)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFixedSize(30, 30)
        button.clicked.connect(callback)
        return button

    @property
    def comment_sort(self):
        return CommentSort(self._sort_group.checkedButton().property("sort"))

    def set_comment_sort(self, sort):
        sort = CommentSort(sort)
        button = next(
            button for button in self._sort_group.buttons()
            if button.property("sort") == sort.value
        )
        button.setChecked(True)

    def _on_sort_changed(self, _button, checked):
        if checked:
            self._request_refresh()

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

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 18, 18)
        painter.fillPath(path, self.palette().color(QPalette.ColorRole.Window))
        painter.setPen(_text_color(self.palette(), 28))
        painter.drawPath(path)

    def mousePressEvent(self, event):
        if (event.button() == Qt.MouseButton.LeftButton
                and self._header.geometry().contains(event.position().toPoint())):
            if not self.windowHandle().startSystemMove():
                logger.error("The window system does not support moving song comments")
            event.accept()
            return
        super().mousePressEvent(event)
