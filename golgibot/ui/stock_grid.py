"""Grade física em Canvas, com o mesmo rótulo de posição usado na calibração."""

import tkinter as tk
from bisect import bisect_left
from dataclasses import dataclass
from tkinter.font import Font

from golgibot.dados.estoque import make_position_label
from golgibot.ui.componentes import HorizontalScrollCanvas, _scroll_by_wheel, attach_table_scrollbars, reveal_widget
from golgibot.ui.tema import COLORS, SPACING, feedback_colors, tk_font
from golgibot.ui.widgets import CardGrid, StatusLabel

# Símbolo, legenda e cor semântica. O contorno de seleção preserva o símbolo da célula.
STATES = {
    "unregistered": ("—", "Sem cadastro", "neutral"),
    "available": ("+", "Disponível", "success"),
    "occupied": ("×", "Ocupada", "neutral"),
    "adequate": ("✓", "Estoque adequado", "success"),
    "low": ("↓", "Abaixo do mínimo", "warning"),
    "empty": ("0", "Sem estoque", "danger"),
    "selected": ("▣", "Selecionada", "info"),
}


@dataclass(frozen=True)
class StockCell:
    state: str
    quantity: int | None = None

    @property
    def text(self):
        symbol = STATES[self.state][0]
        if self.quantity is None or self.state == "empty":
            return symbol
        return f"{symbol} {self.quantity}"


def stock_legend(parent, states):
    legend = CardGrid(parent, min_width=SPACING["xxl"] * 3, max_columns=4)
    for key in states:
        symbol, label, kind = STATES[key]
        legend.add(StatusLabel(legend, f"{symbol}  {label}", kind=kind))
    return legend


class StockGrid(HorizontalScrollCanvas):
    """Desenha e atualiza as posições sem recriar o Canvas ou seus itens existentes."""

    def __init__(self, parent, on_activate, *, on_inspect=None):
        holder = tk.Frame(parent, bg=COLORS["surface"], width=1)
        holder.pack(fill="x")
        super().__init__(holder, bg=COLORS["surface"], highlightthickness=0, takefocus=True, width=1)
        self.grid(row=0, column=0, sticky="nsew")
        attach_table_scrollbars(holder, self, autohide=True)
        self._font = Font(root=self, font=tk_font(self, "small"))
        self._activate = on_activate
        self._inspect = on_inspect
        self._cells = {}
        self._items = {}
        self._headers = {}
        self._rows = ()
        self._columns = ()
        self._positions_in_order = ()
        self._row_index = {}
        self._col_index = {}
        self.cell_width = SPACING["xxl"]
        self.cell_height = SPACING["xl"]
        self._minimum_width = self.cell_width
        self._position = None
        self.selected = None
        self._pressed = None
        self._selection_ring = self.create_rectangle(0, 0, 0, 0, outline=COLORS["primary"], width=2, state="hidden")
        self._focus_ring = self.create_rectangle(0, 0, 0, 0, outline=COLORS["text"], dash=(3, 2), state="hidden")
        self.bind("<Configure>", lambda _event: self._layout())
        self.bind("<ButtonPress-1>", lambda event: setattr(self, "_pressed", self._hit(event)))
        self.bind("<ButtonRelease-1>", self._click)
        self.bind("<FocusIn>", lambda _event: self._show_cursor())
        self.bind("<FocusOut>", lambda _event: self.itemconfigure(self._focus_ring, state="hidden"))
        for key, delta in {"Up": (-1, 0), "Down": (1, 0), "Left": (0, -1), "Right": (0, 1)}.items():
            self.bind(f"<{key}>", lambda _event, delta=delta: self._move(*delta))
        self.bind("<Control-Left>", lambda _event: self._move_sequential(-1))
        self.bind("<Control-Right>", lambda _event: self._move_sequential(1))
        for key in ("<Return>", "<space>"):
            self.bind(key, self._invoke)
        aqua = self.tk.call("tk", "windowingsystem") == "aqua"
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(event, lambda e: _scroll_by_wheel(e, self.yview, aqua) if self.yview() != (0., 1.) else None)

    def set_cells(self, cells):
        previous = self._cells
        if cells == previous:
            return
        self._cells = dict(cells)
        if previous.keys() != self._cells.keys():
            self._positions_in_order = tuple(sorted(cells))
        for position in previous.keys() - self._cells.keys():
            self.delete(*self._items.pop(position))
        for position, cell in self._cells.items():
            if position not in self._items:
                self._items[position] = (self.create_rectangle(0, 0, 0, 0, width=0),
                                         self.create_text(0, 0, font=self._font))
            if cell != previous.get(position):
                rectangle, caption = self._items[position]
                bg, fg = feedback_colors(STATES[cell.state][2])
                self.itemconfigure(rectangle, fill=bg)
                self.itemconfigure(caption, text=cell.text, fill=fg)

        rows = tuple(sorted({row for row, _ in cells}))
        columns = tuple(sorted({col for _, col in cells}))
        axes_changed = (rows, columns) != (self._rows, self._columns)
        self._rows, self._columns = rows, columns
        if axes_changed:
            self._row_index = {row: index for index, row in enumerate(rows, 1)}
            self._col_index = {col: index for index, col in enumerate(columns, 1)}
            headings = {(row, None): str(row) for row in rows}
            headings.update({(None, col): make_position_label(1, col).split("-")[1] for col in columns})
            for position in self._headers.keys() - headings.keys():
                self.delete(self._headers.pop(position))
            for position, caption in headings.items():
                if position not in self._headers:
                    self._headers[position] = self.create_text(0, 0, text=caption, font=self._font, fill=COLORS["text"])
        labels = ({cell.text for cell in cells.values()} | {str(row) for row in rows}
                  | {make_position_label(1, col).split("-")[1] for col in columns})
        self._minimum_width = max(SPACING["xl"] + SPACING["xs"],
                                  max(map(self._font.measure, labels), default=0) + SPACING["sm"])
        if self._position not in cells:
            self._position = min(cells, default=None)
        if self.selected not in cells:
            self.selected = None
        self._layout(force=axes_changed or previous.keys() != self._cells.keys())

    def select(self, position):
        if position is not None and position not in self._cells:
            return
        self.selected = position
        if position is not None:
            self._position = position
            self._reveal_cell(position)
        self._update_rings()

    def _bounds(self, position):
        row, col = position
        left = self._col_index.get(col, 0) * self.cell_width
        top = self._row_index.get(row, 0) * self.cell_height
        return left, top, left + self.cell_width, top + self.cell_height

    def _layout(self, force=False):
        fitted = self.winfo_width() // (len(self._columns) + 1)
        width = max(self._minimum_width, min(SPACING["xxl"] + SPACING["md"], fitted))
        height = max(self._font.metrics("linespace") + SPACING["sm"], min(SPACING["xl"], width))
        if not force and (width, height) == (self.cell_width, self.cell_height):
            return
        self.cell_width, self.cell_height = width, height
        self.configure(height=min(len(self._rows) + 1, 11) * height,
                       scrollregion=(0, 0, (len(self._columns) + 1) * width, (len(self._rows) + 1) * height))
        for position, (rectangle, caption) in self._items.items():
            left, top, right, bottom = self._bounds(position)
            self.coords(rectangle, left + 1, top + 1, right - 1, bottom - 1)
            self.coords(caption, (left + right) / 2, (top + bottom) / 2)
        for position, caption in self._headers.items():
            left, top, right, bottom = self._bounds(position)
            self.coords(caption, (left + right) / 2, (top + bottom) / 2)
        self._update_rings()

    def _hit(self, event):
        row = int(self.canvasy(event.y) // self.cell_height)
        col = int(self.canvasx(event.x) // self.cell_width)
        if 0 < row <= len(self._rows) and 0 < col <= len(self._columns):
            position = self._rows[row - 1], self._columns[col - 1]
            if position in self._cells:
                return position
        return None

    def _click(self, event):
        position = self._hit(event)
        pressed, self._pressed = self._pressed, None
        if position is not None and position == pressed:
            self._position = position
            self.focus_set()
            self._show_cursor()
            self._invoke()

    def _move(self, dr, dc):
        if self._position is None:
            return "break"
        row, col = self._position
        r, c = self._row_index[row] - 1 + dr, self._col_index[col] - 1 + dc
        while 0 <= r < len(self._rows) and 0 <= c < len(self._columns):
            position = self._rows[r], self._columns[c]
            if position in self._cells:
                self._position = position
                self._show_cursor()
                return "break"
            r, c = r + dr, c + dc

        # Uma posição calibrada fora do retângulo pode não ter vizinhos no mesmo eixo.
        def distance(position):
            dy, dx = position[0] - row, position[1] - col
            return (abs(dc * dy + dr * dx), dr * dy + dc * dx, position)

        candidates = (distance(position) for position in self._cells)
        closest = min((rank for rank in candidates if rank[1] > 0), default=None)
        if closest is not None:
            self._position = closest[2]
            self._show_cursor()
        return "break"

    def _move_sequential(self, step):
        if self._position is not None:
            index = bisect_left(self._positions_in_order, self._position) + step
            if 0 <= index < len(self._positions_in_order):
                self._position = self._positions_in_order[index]
                self._show_cursor()
        return "break"

    def _show_cursor(self):
        if self._position is not None:
            self._reveal_cell(self._position)
            _, top, _, bottom = self._bounds(self._position)
            offset = self.canvasy(0)
            reveal_widget(self, top=top - offset, bottom=bottom - offset)
            if self._inspect is not None:
                self._inspect(self._position)
        self._update_rings()

    def _update_rings(self):
        for ring, position, inset in (
            (self._selection_ring, self.selected, 2),
            (self._focus_ring, self._position if self.focus_get() is self else None, 4),
        ):
            if position is None:
                self.itemconfigure(ring, state="hidden")
                continue
            left, top, right, bottom = self._bounds(position)
            self.coords(ring, left + inset, top + inset, right - inset, bottom - inset)
            self.itemconfigure(ring, state="normal")
            self.tag_raise(ring)

    def _reveal_cell(self, position):
        left, top, right, bottom = self._bounds(position)
        for view, start, end, offset, span, extent in (
            (self.xview_moveto, left, right, self.canvasx(0), self.winfo_width(), (len(self._columns) + 1) * self.cell_width),
            (self.yview_moveto, top, bottom, self.canvasy(0), self.winfo_height(), (len(self._rows) + 1) * self.cell_height),
        ):
            if start < offset or end > offset + span:
                target = start if start < offset or end - start > span else end - span
                view(max(0, target) / extent)

    def _invoke(self, _event=None):
        if self._position is not None:
            self._activate(self._position)
        return "break"
