from typing import TYPE_CHECKING

from PyQt6.QtCore import QRect, QRectF
from PyQt6.QtWidgets import QMenu
from PyQt6.QtGui import QAction, QContextMenuEvent, QIcon, QPainter

from feeluown.library import (
    UserModel,
    SupportsCurrentUser,
    Provider,
    SupportsCurrentUserChanged,
)
from feeluown.library import reverse
from feeluown.utils.aio import run_afn, run_fn
from feeluown.gui.provider_ui import (
    UISupportsLoginOrGoHome,
    ProviderUiItem,
    UISupportsLoginEvent,
    UISupportsContextMenuAddItems,
)
from feeluown.gui.widgets.sidebar_icons import (
    SidebarNavButton,
    SIDEBAR_ICON_CENTER_X,
    draw_sidebar_text,
)
from feeluown.gui.drawers import SizedPixmapDrawer
from feeluown.i18n import t

if TYPE_CHECKING:
    from feeluown.app.gui_app import GuiApp


class Avatar(SidebarNavButton):
    """
    When no provider is selected, click this button will popup a menu,
    and let user select a provider. When a provider is selected, click this
    button will trigger `UISupportsLoginOrGoHome`. If the provider has
    a current user, this tries to show the user avatar.
    """

    def __init__(self, app: "GuiApp", *args, **kwargs):
        super().__init__("user", t("add-profile"), *args, **kwargs)

        self._app = app
        self._logging_state = {}
        self._avatar_drawer = None
        self._provider_icon = QIcon()
        self._icon_rect = QRect(
            int(SIDEBAR_ICON_CENTER_X) - 10, self.height() // 2 - 10, 20, 20
        )
        self.clicked.connect(self.on_clicked)
        self.setToolTip(t("switch-profile"))

        self._app.library.provider_added.connect(self.on_provider_added)
        self._app.current_pvd_ui_mgr.changed.connect(self._on_current_pvd_ui_changed)

    def on_clicked(self):
        pvd_ui = self._app.current_pvd_ui_mgr.get()
        if pvd_ui is not None:
            if isinstance(pvd_ui, UISupportsLoginOrGoHome):
                pvd_ui.login_or_go_home()
            return

        item = self._app.current_pvd_ui_mgr.get_item()
        if item is not None:
            item.clicked.emit()
        else:
            pos = self.cursor().pos()
            e = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, pos, pos)
            self.contextMenuEvent(e)

    def on_provider_added(self, provider: Provider):
        if isinstance(provider, SupportsCurrentUserChanged):
            provider.current_user_changed.connect(
                self.create_provider_current_user_changed_cb(provider),
                weak=False,
                aioqueue=True,
            )

    def create_provider_current_user_changed_cb(self, provider: Provider):

        def cb(user: UserModel):
            if user is not None:
                self._logging_state[provider.identifier] = user.name
            else:
                self._logging_state.pop(provider.identifier, None)

            current_pvd_ui = self._app.current_pvd_ui_mgr.get()
            if user is not None and current_pvd_ui is not None:
                if current_pvd_ui.provider is provider:
                    run_afn(self.show_pvd_ui_current_user)
                    run_afn(
                        self._app.ui.sidebar.show_provider_current_user_playlists,
                        provider,
                    )

            if not self._app.current_pvd_ui_mgr.get():
                if self._logging_state:
                    self._text = t("select-profile")
                else:
                    self._text = t("add-profile")
                self.setAccessibleName(self._text)
                self.setToolTip(self._text)  # refresh tooltip
                self.update()

        return cb

    def _on_current_pvd_ui_changed(self, pvd_ui, _):
        self._avatar_drawer = None
        if pvd_ui is not None:
            self._text = pvd_ui.provider.name
            self._provider_icon = QIcon(pvd_ui.get_colorful_svg())
        else:
            self._text = t("select-profile") if self._logging_state else t("add-profile")
            self._provider_icon = QIcon()
        self.setAccessibleName(self._text)
        self.update()

    def contextMenuEvent(self, e) -> None:
        # pylint: disable=unnecessary-direct-lambda-call
        menu = QMenu()

        # Let provider UI add custom actions if supported
        current_pvd_ui = self._app.current_pvd_ui_mgr.get()
        if current_pvd_ui is not None and isinstance(
            current_pvd_ui, UISupportsContextMenuAddItems
        ):
            menu.addSection(current_pvd_ui.provider.name)
            current_pvd_ui.context_menu_add_items(menu)

        # Create a submenu for "切换账号"
        menu.addSection(t("switch-profile"))
        switch_account_menu = menu

        for item in self._app.pvd_uimgr.list_items():
            action = QAction(
                QIcon(item.colorful_svg or "icons:feeluown.png"),
                item.text,
                parent=switch_account_menu,
            )
            action.setToolTip(item.desc)
            action.triggered.connect(
                (lambda item: lambda _: self.on_provider_selected(item))(item)
            )
            switch_account_menu.addAction(action)

        for pvd_ui in self._app.pvd_ui_mgr.list_all():
            action = QAction(
                QIcon(pvd_ui.get_colorful_svg() or "icons:feeluown.png"),
                pvd_ui.provider.meta.name,
                parent=switch_account_menu,
            )
            action.triggered.connect(
                (lambda pvd_ui: lambda _: self.on_pvd_ui_selected(pvd_ui))(pvd_ui)
            )
            switch_account_menu.addAction(action)

        # Show menu
        menu.exec(e.globalPos())

    def on_provider_ui_login_event(self, provider_ui, event):
        current_pvd_ui = self._app.current_pvd_ui_mgr.get()
        if current_pvd_ui == provider_ui and event == 2:
            return
        if event in (1, 2):
            run_afn(self.show_pvd_ui_current_user)
            run_afn(
                self._app.ui.sidebar.show_provider_current_user_playlists,
                provider_ui.provider,
            )

    def on_pvd_ui_selected(self, pvd_ui):
        if isinstance(pvd_ui, UISupportsLoginEvent):
            pvd_ui.login_event.connect(self.on_provider_ui_login_event)
        if isinstance(pvd_ui, UISupportsLoginOrGoHome):
            pvd_ui.login_or_go_home()
        # Set current provider ui at the very last.
        # Must not set it before handling login event.
        self._app.current_pvd_ui_mgr.set(pvd_ui)

    def on_provider_selected(self, provider: ProviderUiItem):
        self._app.current_pvd_ui_mgr.set_item(provider)
        self._avatar_drawer = None
        self._text = provider.text
        self.setAccessibleName(provider.text)
        self._provider_icon = QIcon(provider.colorful_svg or "")
        self.setToolTip(provider.text + "\n\n" + provider.desc)
        self.update()
        provider.clicked.emit()
        run_afn(self.show_provider_current_user)

    async def show_pvd_ui_current_user(self):
        pvd_ui = self._app.current_pvd_ui_mgr.get()
        name = pvd_ui.provider.meta.identifier
        user = await self._show_provider_current_user(name)
        if user is not None:
            self.setToolTip(f"{user.name} ({pvd_ui.provider.meta.name})")

    async def show_provider_current_user(self):
        item = self._app.current_pvd_ui_mgr.get_item()
        user = await self._show_provider_current_user(item.name)
        if user is not None:
            self.setToolTip(f"{user.name} ({item.text})")

    async def _show_provider_current_user(self, source):
        self.setToolTip("")
        self._avatar_drawer = None
        provider = self._app.library.get(source)
        assert provider is not None
        user = None
        if isinstance(provider, SupportsCurrentUser):
            user = await run_fn(provider.get_current_user_or_none)

        if isinstance(user, UserModel):
            self._text = user.name or provider.name
            if user.avatar_url:
                img_data = await run_afn(
                    self._app.img_mgr.get, user.avatar_url, reverse(user)
                )
                if img_data:
                    self._avatar_drawer = SizedPixmapDrawer.from_img_data(
                        img_data, self._icon_rect, radius=0.5
                    )
        else:
            self._text = provider.name
        self.setAccessibleName(self._text)
        self.update()
        return user

    def setToolTip(self, text):
        providers_lst = list(self._logging_state.keys())
        providers_count = len(providers_lst)
        providers = ','.join(providers_lst)

        notes = t(
            "profiles-tooltip",
            profiles=providers,
            profileCount=providers_count,
        )
        super().setToolTip(text + "\n\n" + notes)

    def draw_text(self, painter):
        draw_sidebar_text(
            painter, QRectF(self.rect()), self._text, self.palette(),
            active=self._app.current_pvd_ui_mgr.get_either() is not None,
        )

    def draw_icon(self, painter: QPainter):
        if self._avatar_drawer:
            self._avatar_drawer.draw(painter)
        elif not self._provider_icon.isNull():
            self._provider_icon.paint(painter, self._icon_rect)
        else:
            super().draw_icon(painter)


if __name__ == "__main__":
    from unittest.mock import MagicMock
    from feeluown.gui.debug import simple_layout, mock_app

    length = 36

    with simple_layout() as layout, mock_app() as mockapp:
        mockapp.pvd_uimgr.list_items = MagicMock(
            return_value=[
                ProviderUiItem(
                    "",
                    "Hello World",
                    "",
                    "Hello World",
                ),
                ProviderUiItem(
                    "",
                    "Hello PyQt6",
                    "",
                    "Hello PyQt6",
                ),
            ]
        )
        layout.addWidget(Avatar(mockapp, height=length))
