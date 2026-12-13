"""Tabela temática com seleção nativa e ordenação opcional."""

from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk
from typing import Callable

from golgibot.ui.componentes import attach_table_scrollbars, reveal_focused_widget
from golgibot.ui.tema import COLORS, SPACING


@dataclass(frozen=True)
class TableColumn:
    key: str
    title: str
    width: int = SPACING["xxl"] * 3
    anchor: str = "w"
    stretch: bool = True
    sortable: bool = False
    sort_key: Callable | None = None


class DataTable(tk.Frame):
    """Recebe linhas como um mapeamento de ID estável para valores em ordem de coluna."""

    def __init__(self, parent, columns, *, height=8, selectmode="browse", on_select=None,
                 on_activate=None, autohide_scrollbars=False):
        self._columns = tuple(columns)
        keys = tuple(column.key for column in self._columns)
        if not keys or len(set(keys)) != len(keys):
            raise ValueError("Informe ao menos uma coluna e use chaves distintas.")
        super().__init__(parent, bg=COLORS["background"])
        self._column_indexes = {key: index for index, key in enumerate(keys)}
        self._rows = {}
        self._sort = None

        self.tree = ttk.Treeview(self, columns=keys, show="headings", height=height, selectmode=selectmode)
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.vertical_scrollbar, self.horizontal_scrollbar = attach_table_scrollbars(
            self, self.tree, autohide=autohide_scrollbars)
        self.tree.tag_configure("even", background=COLORS["surface"])
        self.tree.tag_configure("odd", background=COLORS["background"])
        for column in self._columns:
            self.tree.column(column.key, width=column.width, anchor=column.anchor, stretch=column.stretch)
            self.tree.heading(column.key, text=column.title)
            if column.sortable:
                self.tree.heading(column.key, command=lambda key=column.key: self.sort_by(key))

        def focus_table(event):
            self._ensure_focused_row()
            reveal_focused_widget(event)

        def scroll_horizontally(direction):
            self.tree.xview_scroll(direction, "units")
            return "break"

        self.tree.bind("<FocusIn>", focus_table, add="+")
        self.tree.bind("<Shift-Left>", lambda _event: scroll_horizontally(-1))
        self.tree.bind("<Shift-Right>", lambda _event: scroll_horizontally(1))
        if on_select is not None:
            self.tree.bind("<<TreeviewSelect>>", lambda _event: on_select(self.tree.selection()), add="+")
        if on_activate is not None:
            def mouse_activate(event):
                if self.tree.identify_region(event.x, event.y) == "cell":
                    on_activate(self.tree.identify_row(event.y))

            def key_activate(_event):
                row = self.tree.focus()
                if row:
                    on_activate(row)
                return "break"

            self.tree.bind("<Double-Button-1>", mouse_activate, add="+")
            self.tree.bind("<Return>", key_activate, add="+")

    def set_rows(self, rows):
        """Substitui as linhas e mantém a ordenação e a seleção dos IDs existentes."""
        updated = {str(row_id): tuple(values) for row_id, values in rows.items()}
        if "" in updated or len(updated) != len(rows):
            raise ValueError("Use IDs de linha distintos e não vazios.")
        if any(len(values) != len(self._columns) for values in updated.values()):
            raise ValueError("Cada linha deve ter um valor por coluna.")
        ordered = self._ordered(updated, self._sort)
        current = self.tree.get_children()
        removed = [row_id for row_id in current if row_id not in updated]
        if removed:
            self.tree.delete(*removed)
        for row_id, values in updated.items():
            if row_id not in self._rows:
                self.tree.insert("", "end", iid=row_id, values=values)
            elif values != self._rows[row_id]:
                self.tree.item(row_id, values=values)
        self._rows = updated
        if tuple(ordered) != current:
            self.tree.set_children("", *ordered)
            self._stripe(ordered)
        if self.tree.focus_get() is self.tree:
            self._ensure_focused_row()

    def append_row(self, row_id, values):
        """Acrescenta uma linha sem reconstruir a tabela quando está sem ordenação."""
        row_id = str(row_id)
        values = tuple(values)
        if not row_id or row_id in self._rows:
            raise ValueError("Use IDs de linha distintos e não vazios.")
        if len(values) != len(self._columns):
            raise ValueError("Cada linha deve ter um valor por coluna.")
        if self._sort is not None:
            self.set_rows(self._rows | {row_id: values})
            return
        tag = "odd" if len(self._rows) % 2 else "even"
        self.tree.insert("", "end", iid=row_id, values=values, tags=(tag,))
        self._rows[row_id] = values

    def _ensure_focused_row(self):
        if self.tree.focus() or not (rows := self.tree.get_children()):
            return
        first = rows[0]
        self.tree.focus(first)
        if self.tree.cget("selectmode") != "none":
            self.tree.selection_set(first)

    def sort_by(self, key):
        """Ordena a coluna e inverte a direção em cliques sucessivos."""
        column = self._columns[self._column_indexes[key]]
        if not column.sortable:
            return
        descending = self._sort == (key, False)
        ordered = self._ordered(self._rows, (key, descending))
        if self._sort is not None:
            previous = self._columns[self._column_indexes[self._sort[0]]]
            self.tree.heading(previous.key, text=previous.title)
        self._sort = (key, descending)
        self.tree.set_children("", *ordered)
        self._stripe(ordered)
        indicator = "▼" if descending else "▲"
        self.tree.heading(key, text=f"{column.title} {indicator}")

    def _ordered(self, rows, sort):
        if sort is None:
            return list(rows)
        key, descending = sort
        index = self._column_indexes[key]
        transform = self._columns[index].sort_key or _text_key
        return sorted(rows, key=lambda row_id: transform(rows[row_id][index]), reverse=descending)

    def _stripe(self, rows):
        for index, row_id in enumerate(rows):
            self.tree.item(row_id, tags=("odd" if index % 2 else "even",))


def _text_key(value):
    return str(value).casefold()
