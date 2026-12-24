import logging

from PyQt6.QtCore import (
    QAbstractListModel,
    Qt,
    QModelIndex,
    QPoint,
    QRectF,
    QSize,
    QTimer,
    QVariant,
)
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QListView, QStyle, QStyledItemDelegate

from feeluown.gui.widgets.sidebar_icons import (
    COLLECTION_ICON_PIXELS,
    SIDEBAR_ICON_CENTER_X,
    SIDEBAR_ROW_HEIGHT,
    draw_collection_pixel_icon,
    draw_sidebar_icon,
    draw_sidebar_text,
    is_dark_palette,
    paint_sidebar_item_bg,
    sidebar_text_color,
)


logger = logging.getLogger(__name__)


class TextlistModel(QAbstractListModel):
    """

    Public methods:

    - add: add item to list
    - remove: remove item from list
    - clear: clear list
    - __len__: for truth judgement
    """

    IconRole = Qt.ItemDataRole.UserRole + 1

    def __init__(self, parent):
        super().__init__(parent)
        self._items = []

    @property
    def items(self):
        return self._items

    def add(self, item):
        start = len(self._items)
        self.beginInsertRows(QModelIndex(), start, start)
        self._items.append(item)
        self.endInsertRows()

    def remove(self, item):
        row = self._items.index(item)
        self.beginRemoveRows(QModelIndex(), row, row)
        self._items.remove(item)
        self.endRemoveRows()

    def clear(self):
        total_length = len(self.items)
        if total_length == 0:
            return
        self.beginRemoveRows(QModelIndex(), 0, total_length - 1)
        self._items = []
        self.endRemoveRows()

    def __len__(self):
        return len(self._items)

    def rowCount(self, _=QModelIndex()):
        return len(self.items)

    def flags(self, index):  # pylint: disable=no-self-use
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        flags = Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
        return flags

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return QVariant()
        row = index.row()
        item = self.items[row]
        if role == Qt.ItemDataRole.UserRole:
            return item
        return QVariant()


class TextlistDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        active = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        rect = QRectF(option.rect)
        palette = option.palette
        paint_sidebar_item_bg(painter, rect, palette, active=active, hovered=hovered)

        icon = index.data(TextlistModel.IconRole)
        if icon:
            cx, cy = rect.left() + SIDEBAR_ICON_CENTER_X, rect.center().y()
            if icon in COLLECTION_ICON_PIXELS:
                draw_collection_pixel_icon(
                    painter, icon, cx, cy, dark=is_dark_palette(palette)
                )
            else:
                color = sidebar_text_color(palette, active)
                if not active:
                    color.setAlpha(155)
                draw_sidebar_icon(painter, icon, cx, cy, 16, color)
        draw_sidebar_text(
            painter, rect, index.data(), palette, active=active, has_icon=bool(icon)
        )

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        if index.isValid():
            return QSize(size.width(), SIDEBAR_ROW_HEIGHT)
        return size


class TextlistView(QListView):
    """
    .. versiondeprecated:: 3.9
        A TextlistView should have scrollbar by default.
    """

    def __init__(self, parent=None, **kwargs):
        super().__init__(parent)

        self.delegate = TextlistDelegate(self)
        self.setItemDelegate(self.delegate)

        self._result_timer = QTimer(self)
        self._result_timer.timeout.connect(self.__on_timeout)
        self._results = {}  # {row: [index, True]}

        self.setMouseTracking(True)
        viewport = self.viewport()
        if viewport is not None:
            viewport.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def __on_timeout(self):
        self._result_timer.stop()
        self._results.clear()
        self.viewport().update()

    def _update_height(self, *_args):
        self.setFixedHeight(self.sizeHint().height())

    def setModel(self, model):
        old_model = self.model()
        if old_model is not None:
            old_model.rowsRemoved.disconnect(self._update_height)
            old_model.modelReset.disconnect(self._update_height)
        super().setModel(model)
        if model is not None:
            model.rowsRemoved.connect(self._update_height)
            model.modelReset.connect(self._update_height)
        self._update_height()

    def wheelEvent(self, e):  # pylint: disable=no-self-use
        e.ignore()

    def sizeHint(self):
        model = self.model()
        rows = model.rowCount() if model is not None else 0
        return QSize(self.width(), rows * SIDEBAR_ROW_HEIGHT)

    def rowsInserted(self, parent, start, end):
        super().rowsInserted(parent, start, end)
        self._update_height()

    def paintEvent(self, e):
        super().paintEvent(e)
        if not self._results:
            return
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = painter.pen()
        pen.setWidthF(1.6)
        painter.setPen(pen)
        for index, state in self._results.values():
            rect = self.rectForIndex(index)
            painter.save()
            painter.translate(rect.right() - 12, rect.center().y())
            if state is None:
                painter.drawPoints(QPoint(-4, 0), QPoint(0, 0), QPoint(4, 0))
            elif state:
                painter.drawPolyline(QPoint(-5, 0), QPoint(-2, 3), QPoint(5, -4))
            else:
                painter.drawLine(-3, -3, 3, 3)
                painter.drawLine(-3, 3, 3, -3)
            painter.restore()
