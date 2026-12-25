"""NEW on a setting: where a note's button (news.py) points in the settings, tagged so it is
found at a glance. Any setting a tab names (its news_targets) can be pointed at; the tag
goes where it reads best for the layout the setting sits in. A label (a group's title, say)
is tagged in its own text: point at one to mark a whole group of controls."""

from __future__ import annotations

import html

from aqt.qt import QBoxLayout, QCheckBox, QEvent, QFormLayout, QHBoxLayout, QLabel, QLayout, QObject, QSizePolicy, Qt, QWidget

from ..i18n import t
from .widgets import app_rtl, bidi, unmarked

NEW_STYLE = "color: white; background: #2f8f52; border-radius: 4px; padding: 1px 5px; font-size: 10px; font-weight: bold;"
# on a form's label, where a stylesheet can't reach: the same colours as rich text
NEW_HTML = ' <span style="background-color: #2f8f52; color: white; font-size: 10px; font-weight: bold;">&nbsp;{new}&nbsp;</span>'


def pill() -> QLabel:
    label = QLabel(t("settings.picker.new"))
    label.setStyleSheet(NEW_STYLE)
    label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    return label


# on a tab, the pill laid over room made after its name: macOS's tabs leave no room for a widget
# put on a tab (setTabButton) and cut the name short ("He... NEW"), on either side or as an icon
TAB_ROOM = "\u2002"  # (en spaces after the name, as wide as the pill)
TAB_GAP = 6  # px between the name and the pill
PILL_GAP = 8  # points between a control and the pill after it, in a row made for the pill


# embedded (right to left, or in a right-to-left Anki), no-break spaces: the bidi rules move spaces at a
# line's end to the paragraph's end, which is Anki's way, and the name ended up on the wrong side of the room
TAB_ROOM_RTL = "\u00a0"


def tab_text(name: str, pill_width: int, space_width: int, room: str = TAB_ROOM) -> str:
    """The tab's name with room after it for a pill `pill_width` wide."""
    return name + room * -(-(pill_width + TAB_GAP) // max(1, space_width))


class _KeepPlaced(QObject):
    """Puts the pill back after the name whenever the tab bar is laid out again."""

    def __init__(self, bar, place):
        super().__init__(bar)
        self.place = place

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.LayoutRequest, QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.place()
        return False


def tag_tab(tabs, index: int) -> None:
    """NEW on a tab's name, the same pill as everywhere else, for a tab that is new as a whole (once)."""
    bar = tabs.tabBar()
    if index < 0 or bar.property("af_new_tab"):
        return
    bar.setProperty("af_new_tab", True)
    name, badge = unmarked(tabs.tabText(index)), pill()
    badge.setParent(bar)
    badge.adjustSize()
    fm = bar.fontMetrics()
    room = TAB_ROOM_RTL if bar.isRightToLeft() or app_rtl() else TAB_ROOM  # (embedded: widgets.bidi)
    text = tab_text(name, badge.width(), fm.horizontalAdvance(room), room)
    tabs.setTabText(index, bidi(text, bar.isRightToLeft()))  # (right to left, embedded so: widgets.bidi)

    def place() -> None:
        # (the style centres the text, the room after the name included)
        # (right to left, the name on the right of the room, the pill on its left)
        r = bar.tabRect(index)
        half, room = fm.horizontalAdvance(text) // 2, fm.horizontalAdvance(name) + TAB_GAP
        x = r.center().x() + half - room - badge.width() if bar.isRightToLeft() else r.center().x() - half + room
        badge.move(x, r.center().y() - badge.height() // 2 + 1)
    bar.installEventFilter(_KeepPlaced(bar, place))
    badge.show()
    place()


def _holds(item, widget: QWidget) -> bool:
    """Whether a layout item is the widget, or a layout with it somewhere inside."""
    if item is None:
        return False
    if item.widget() is widget:
        return True
    inner = item.layout()
    return inner is not None and any(_holds(inner.itemAt(i), widget) for i in range(inner.count()))


def _form_label(root: QWidget, widget: QWidget) -> QLabel | None:
    """The label of the form row the widget is in (its field, or part of it), if it is in one -
    unless it is a check box, with words of its own, that shares the field with another control
    (the planting message beside Animate the forest): that row's label names the other one."""
    own_words = isinstance(widget, QCheckBox)
    for form in root.findChildren(QFormLayout):
        for row in range(form.rowCount()):
            field = form.itemAt(row, QFormLayout.ItemRole.FieldRole)
            if _holds(field, widget):
                if own_words and field.widget() is not widget:
                    return None
                label = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
                if label is not None and isinstance(label.widget(), QLabel):
                    return label.widget()
    return None


def _box(root: QWidget, widget: QWidget) -> QBoxLayout | None:
    """The row or column the widget sits in directly."""
    layouts = ([root.layout()] if root.layout() else []) + root.findChildren(QLayout)
    return next((lay for lay in layouts if isinstance(lay, QBoxLayout) and lay.indexOf(widget) >= 0), None)


def _tag_label(root: QWidget, label: QLabel) -> None:
    fixed = label.minimumWidth() if label.minimumWidth() == label.maximumWidth() else 0
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setText(label.text() + NEW_HTML.format(new=html.escape(t("settings.picker.new"))))
    # labels made one width (as Fine-tuning's are) all grow to keep the tag, and in line
    if fixed and label.sizeHint().width() > fixed:
        wider = label.sizeHint().width()
        for other in root.findChildren(QLabel):
            if other.minimumWidth() == fixed == other.maximumWidth():
                other.setFixedWidth(wider)


def tag(root: QWidget, widget: QWidget) -> bool:
    """Tag the widget NEW (once): a label in its own text, a form row's field on its label,
    or anything else beside it - after it in a row, or in a row of its own made around it in
    a column. False if it can't be placed."""
    if widget.property("af_new"):
        return True
    label = widget if isinstance(widget, QLabel) else _form_label(root, widget)
    if isinstance(label, QLabel) and (label is widget or label.text()):  # (a row without a label: beside the field)
        _tag_label(root, label)
    else:
        box = _box(root, widget)
        if box is None:
            return False
        i = box.indexOf(widget)
        if box.direction() in (QBoxLayout.Direction.LeftToRight, QBoxLayout.Direction.RightToLeft):
            box.insertWidget(i + 1, pill(), 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            stretch = box.stretch(i)
            box.removeWidget(widget)
            row = QHBoxLayout()
            row.setSpacing(PILL_GAP)  # (its own: a column's, a field and its hint's 4, put it against the text)
            # a group of controls (it has a layout) or a widget that asks for room keeps the column's width
            wide = widget.layout() is not None or widget.sizePolicy().horizontalPolicy() in (
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding)
            row.addWidget(widget, 1 if wide else 0)
            row.addWidget(pill(), 0, Qt.AlignmentFlag.AlignTop if widget.sizeHint().height() > 40 else Qt.AlignmentFlag.AlignVCenter)
            if not wide:
                row.addStretch(1)
            box.insertLayout(i, row, stretch)
    widget.setProperty("af_new", True)
    return True
