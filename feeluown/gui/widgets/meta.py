"""
all metadata related widgets, for example: cover, and so on.
"""

from datetime import date, datetime
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QVBoxLayout,
    QFrame,
    QSizePolicy,
)

from feeluown.gui.widgets.labels import ElidedLineLabel, PageTitle
from feeluown.gui.components import FavButton
from feeluown.i18n import t
from .cover_label import CoverLabelV2

if TYPE_CHECKING:
    from feeluown.gui.app import GuiApp  # type: ignore


class getset_property:
    def __init__(self, name):
        self.name = name
        self.name_real = "_" + name

    def __get__(self, instance, owner):
        if hasattr(instance, self.name_real):
            return getattr(instance, self.name_real)
        return None

    def __set__(self, instance, value):
        setattr(instance, self.name_real, value)
        instance.on_property_updated(self.name)


class MetaWidget(QFrame):
    def clear(self):
        self.title = None
        self.subtitle = None
        self.source = None
        self.cover = None
        self.created_at = None
        self.updated_at = None
        self.creator = None
        self.songs_count = None
        self.released_at = None
        self.model = None

    def on_property_updated(self, name):
        pass

    # TODO: use metaclass
    title = getset_property("title")
    subtitle = getset_property("subtitle")
    source = getset_property("source")
    cover = getset_property("cover")
    created_at: datetime = getset_property("created_at")
    updated_at: datetime = getset_property("updated_at")
    songs_count = getset_property("songs_count")
    creator = getset_property("creator")
    # YYYY-mm-dd
    released_at: str = getset_property("released_at")
    model = getset_property("model")


class TableMetaWidget(MetaWidget):
    def __init__(self, app: "GuiApp", parent=None):
        super().__init__(parent=parent)

        self.cover_label = CoverLabelV2(app, self, radius=6)
        self.title_label = PageTitle(self)
        self.fav_button = FavButton(app=app, size=(13, 13), parent=self)
        self.meta_label = ElidedLineLabel(parent=self)
        self.meta_label.setObjectName("detail_meta")
        self.meta_label.setTextFormat(Qt.TextFormat.PlainText)
        self.meta_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
        )

        self._setup_ui()
        self._refresh()

    def _setup_ui(self):
        self.cover_label.setFixedSize(144, 144)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 18, 0, 0)
        layout.setSpacing(22)
        layout.addWidget(self.cover_label)

        self._right_layout = QVBoxLayout()
        self._right_layout.setSpacing(5)
        self._right_layout.addStretch()
        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        title_row.addWidget(self.title_label)
        title_row.addWidget(self.fav_button)
        title_row.addStretch()
        self._right_layout.addLayout(title_row)
        self._right_layout.addWidget(self.meta_label)
        self._right_layout.addStretch()
        layout.addLayout(self._right_layout, 1)

    def add_tabbar(self, tabbar):
        self._right_layout.insertWidget(3, tabbar)
        self._right_layout.setAlignment(tabbar, Qt.AlignmentFlag.AlignLeft)

    def set_cover_image(self, image):
        self.cover = image

    def on_property_updated(self, name):
        if name in (
            "created_at",
            "updated_at",
            "songs_count",
            "creator",
            "source",
            "released_at",
        ):
            self._refresh_meta_label()
        elif name in ("title", "subtitle"):
            self._refresh_title()
        elif name == "cover":
            self._refresh_cover()
        elif name == "model":
            self._refresh_fav_button()

    def _refresh_meta_label(self):
        parts = [self.creator]
        if self.created_at:
            parts.append(t("meta-created-at", dateTime=self.created_at))
        if self.updated_at:
            parts.append(t("meta-updated-at", dateTime=self.updated_at))
        if self.songs_count is not None and self.songs_count >= 0:
            parts.append(t("meta-amount-songs", songsCount=self.songs_count))
        if self.released_at:
            try:
                released = date.fromisoformat(self.released_at)
            except ValueError:
                parts.append(self.released_at)
            else:
                parts.append(t("meta-released-at", dateTime=released))
        parts.append(self.source)
        content = "  ·  ".join(part for part in parts if part)
        self.meta_label.set_src_text(content)
        self.meta_label.setToolTip(content)
        self.meta_label.setVisible(bool(content))

    def _refresh_cover(self):
        self.cover_label.show_img(self.cover)
        self.cover_label.setVisible(self.cover is not None)
        # Center text next to a cover, bottom-align it on a full-width portrait.
        self._right_layout.setStretch(
            self._right_layout.count() - 1, 1 if self.cover is not None else 0
        )
        self._right_layout.setStretch(0, 1)

    def _refresh_title(self):
        self.title_label.setVisible(bool(self.title))
        self.title_label.set_src_text(self.title or "")

    def _refresh_fav_button(self):
        self.fav_button.set_model(self.model)
        if self.model:
            self.fav_button.show()
        else:
            self.fav_button.hide()

    def _refresh(self):
        self._refresh_title()
        self._refresh_meta_label()
        self._refresh_cover()
        self._refresh_fav_button()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        size = min(144, max(96, self.width() // 5))
        self.cover_label.setFixedSize(size, size)
