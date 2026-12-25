from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QLabel, QVBoxLayout, QScrollArea

from feeluown.library import SearchType
from feeluown.utils.aio import run_afn
from feeluown.gui.components.overlay import AppOverlayContainer, AppOverlayOptions
from feeluown.gui.page_containers.table import TableContainer, Renderer
from feeluown.gui.widgets.img_card_list import ImgCardListDelegate, ImgCardListView
from feeluown.gui.widgets.songs import SongsTableView, ColumnsMode
from feeluown.gui.widgets.tabbar import PageTabRow
from feeluown.gui.helpers import (
    BgTransparentMixin,
    unify_scroll_area_style,
    set_widget_bg_transparent,
)
from feeluown.gui.widgets.magicbox import KeySourceIn, KeyType
from feeluown.gui.widgets.header import MidHeader
from feeluown.gui.widgets.accordion import Accordion
from feeluown.gui.widgets.labels import PageTitle
from feeluown.utils.reader import create_reader
from feeluown.i18n import t


Tabs = [
    (t("track"), SearchType.so, "songs"),
    (t("album"), SearchType.al, "albums"),
    (t("musician"), SearchType.ar, "artists"),
    (t("playlist"), SearchType.pl, "playlists"),
    (t("video"), SearchType.vi, "videos"),
]


def get_tab_idx(search_type):
    for i, tab in enumerate(Tabs):
        if tab[1] == search_type:
            return i
    raise ValueError("unknown search type")


def create_search_result_view(app, song):
    q = f"{song.title} {song.artists_name}"
    body = SearchResultView(app, transparent_bg=False, show_tabs=False)
    view = AppOverlayContainer(
        app,
        body,
        parent=app,
        options=AppOverlayOptions(adhoc=True),
    )

    source_in = app.browser.local_storage.get(KeySourceIn, None)
    run_afn(body.search_and_render, q, SearchType.so, source_in)
    return view


class SearchResultView(QScrollArea):
    """
    Usage:
        view = SearchResultView(app)
        await view.search_and_render(q, search_type, source_in)
    """

    def __init__(self, app, transparent_bg=True, parent=None, *, show_tabs=True):
        super().__init__(parent=parent)

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        unify_scroll_area_style(self)
        if transparent_bg:
            set_widget_bg_transparent(self)

        self.body = Body(app)
        self.body.page_tabs.setVisible(show_tabs)
        self.setWidget(self.body)

    def fillable_bg_height(self):
        """Implement VFillableBg protocol"""
        return self.body.height() - self.body.accordion.height()

    async def search_and_render(self, q, search_type, source_in):
        await self.body.search_and_render(q, search_type, source_in)


class Body(QFrame, BgTransparentMixin):
    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)

        self._app = app

        self.q = ""
        self.title = PageTitle()
        self.hint = QLabel()
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        self.hint.setWordWrap(True)
        self.hint.setObjectName("detail_meta")
        self.accordion = Accordion()
        self.page_tabs = PageTabRow()
        self.page_tabs.tabs.currentChanged.connect(self.render_by_tab_index)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(20, 0, 20, 0)
        self._layout.setSpacing(0)
        self._layout.addSpacing(18)
        self._layout.addWidget(self.title)
        self._layout.addSpacing(10)
        self._layout.addWidget(self.hint)
        self._layout.addSpacing(7)
        self._layout.addWidget(self.page_tabs)
        self._layout.addSpacing(16)
        self._layout.addWidget(self.accordion)
        self._layout.addStretch(0)

    async def search_and_render(self, q, search_type, source_in):
        # pylint: disable=too-many-locals,too-many-statements
        view = self
        app = self._app

        self.q = q
        self.title.set_src_text(t("track-search", keyword=q))

        tab_index = get_tab_idx(search_type)
        self.page_tabs.set_tabs([tab[0] for tab in Tabs], tab_index)
        succeed = 0
        start = datetime.now()
        is_first = True  # Is first search result.
        if source_in is not None:
            source_count = len(source_in)
        else:
            source_count = len(app.library.list())
        hint_msgs = [t("track-searching", providerCount=source_count)]
        view.hint.setText("\n".join(hint_msgs))
        async for result in app.library.a_search(
            q, type_in=search_type, source_in=source_in, return_err=True
        ):
            if result.err_msg:
                hint_msgs.append(
                    t(
                        "track-search-error",
                        providerName=result.source,
                        errorMessage=result.err_msg,
                    )
                )
                view.hint.setText("\n".join(hint_msgs))
                continue

            attrname = Tabs[tab_index][2]
            objects = getattr(result, attrname)
            if not objects:
                hint_msgs.append(
                    t("track-search-result-empty", providerName=result.source)
                )
                view.hint.setText("\n".join(hint_msgs))
                continue

            table_container = TableContainer(app, view.accordion)
            layout = table_container.layout()
            assert layout is not None
            layout.setContentsMargins(0, 0, 0, 0)

            # HACK: set fixed row for tables.
            # pylint: disable=protected-access
            for table in table_container._tables:
                if isinstance(table, ImgCardListView):
                    delegate = table.itemDelegate()
                    assert isinstance(delegate, ImgCardListDelegate)
                    table.set_fixed_row_count(2)
                    delegate.update_settings("card_min_width", 140)
                elif isinstance(table, SongsTableView):
                    table.set_fixed_row_count(8)
                    header = table.verticalHeader()
                    assert header is not None
                    table.set_row_height(header.defaultSectionSize())

            renderer = Renderer()
            await table_container.set_renderer(renderer)
            succeed += 1
            reader = create_reader(objects)
            if search_type is SearchType.so:
                renderer.show_songs(reader, columns_mode=ColumnsMode.playlist)
            else:
                getattr(renderer, f"show_{attrname}")(reader)
            source = objects[0].source
            provider = app.library.get(source)
            provider_name = provider.name
            if is_first is False:
                table_container.hide()
            view.accordion.add_section(MidHeader(provider_name), table_container, 6, 12)
            renderer.meta_widget.hide()
            renderer.toolbar.hide()
            is_first = False
        time_cost = (datetime.now() - start).total_seconds()
        hint_msgs.pop(0)
        hint_msgs.insert(
            0,
            t("track-search-done", resultCount=succeed, timeCost=time_cost),
        )
        view.hint.setText("\n".join(hint_msgs))

    def render_by_tab_index(self, tab_index):
        search_type = Tabs[tab_index][1]
        self._app.browser.local_storage[KeyType] = search_type.value
        query = {"q": self.q, "type": search_type.value}
        source_in = self._app.browser.local_storage.get(KeySourceIn, None)
        if source_in is not None:
            query["source_in"] = source_in
        self._app.browser.goto(page="/search", query=query)
