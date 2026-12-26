from feeluown.gui.widgets.songs import Column, ColumnsConfig


def test_duration_column_stays_readable_on_narrow_pages():
    columns = ColumnsConfig.default()
    assert columns.get_width(Column.duration, 370) == 56
    assert columns.get_width(Column.duration, 706) == 67
