import tkinter as tk
from tkinter import ttk, messagebox
from tkinter.font import Font
from datetime import datetime

import customtkinter as ctk

from golgibot.dados.estoque import (
    add_medicine_type,
    add_stock_unit,
    deactivate_medicine_type,
    get_stock_summary_by_position,
    get_stock_unit_by_qrcode,
    list_medicines,
    list_occupied_positions,
    list_stock_units_for_medicine,
    make_position_label,
    normalize_expiration_date,
    update_medicine_type,
)
from golgibot.ui.componentes import (
    action_button, form_entry, format_date_entry, pack_table, track_changes,
    can_manage as has_management_access,
    HorizontalScrollCanvas, add_fixed_footer, bind_scrollbar_wheel,
    frame_base, layout_buttons, light_button, light_entry, page_transition, reveal_widget, session_page,
)
from golgibot.ui.tema import COLORS, info_banner, make_card, plain_label


class PositionMatrix(HorizontalScrollCanvas):
    """Matriz de posições desenhada em um único controle navegável."""
    rows = 10
    columns = 20

    def __init__(self, parent, cells, activate, *, selected=None, blocked=()):
        self._font = Font(root=parent, family="Arial", size=10)
        self.cell_width = self._required_width(cells)
        self.cell_height = max(30, self._font.metrics("linespace") + 10)
        super().__init__(parent, width=1, height=(self.rows + 1) * self.cell_height,
                         highlightthickness=0, bg=COLORS["surface"], takefocus=True,
                         scrollregion=(0, 0, (self.columns + 1) * self.cell_width,
                                       (self.rows + 1) * self.cell_height),
                         xscrollincrement=self.cell_width)
        self.pack(fill="x", padx=8)
        scrollbar = ttk.Scrollbar(parent, orient="horizontal", command=self.xview)
        bind_scrollbar_wheel(scrollbar, self.xview)
        scrollbar.pack(fill="x", padx=8, pady=(2, 8))
        self.configure(xscrollcommand=scrollbar.set)
        self._activate = activate
        self._blocked = blocked
        self._pressed_cell = None
        self._cursor_cell = next((cell for cell in cells if cell not in blocked), None)
        if selected is not None and selected in cells and selected not in blocked:
            self._cursor_cell = selected
        self._selection = None
        self._items = {}
        self._cells = cells
        for col in range(1, self.columns + 1):
            self._draw_caption(0, col, make_position_label(1, col).split("-", 1)[1])
        for row in range(1, self.rows + 1):
            self._draw_caption(row, 0, str(row))
        for (row, col), (label, color) in cells.items():
            left, top, right, bottom = self._bounds(row, col)
            rect = self.create_rectangle(left + 1, top + 1, right - 1, bottom - 1, fill=color, width=0)
            caption = self._draw_caption(row, col, label)
            self._items[row, col] = rect, caption
        if self._cursor_cell == selected and selected is not None:
            self.mark_selected(*selected)

        self._focus_ring = self.create_rectangle(0, 0, 0, 0, outline=COLORS["primary"],
                                                 width=2, dash=(3, 2), state="hidden")
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._click)
        self.bind("<FocusIn>", self._show_focus)
        self.bind("<FocusOut>", lambda _: self.itemconfigure(self._focus_ring, state="hidden"))
        for key, step in {"Left": (0, -1), "Right": (0, 1), "Up": (-1, 0), "Down": (1, 0)}.items():
            self.bind(f"<{key}>", lambda event, step=step: self._move(*step))
        for key in ("Return", "space"):
            self.bind(f"<{key}>", self._invoke)

    def _required_width(self, cells):
        labels = {label for label, _ in cells.values()}
        return max(46, max(map(self._font.measure, labels), default=0) + 12)

    def update_cells(self, cells):
        width = self._required_width(cells)
        if width > self.cell_width:
            self.scale("all", 0, 0, width / self.cell_width, 1)
            self.cell_width = width
            self.configure(scrollregion=(0, 0, (self.columns + 1) * width,
                                         (self.rows + 1) * self.cell_height), xscrollincrement=width)
        for cell, (label, color) in cells.items():
            old_label, old_color = self._cells[cell]
            rect, caption = self._items[cell]
            if color != old_color:
                self.itemconfigure(rect, fill=color)
            if label != old_label:
                self.itemconfigure(caption, text=label)
        self._cells = cells

    def reset_view(self):
        self._cursor_cell = self._selection or next((cell for cell in self._items if cell not in self._blocked), None)
        self._pressed_cell = None
        self.itemconfigure(self._focus_ring, state="hidden")
        self.xview_moveto(0)

    def _bounds(self, row, col):
        return (col * self.cell_width, row * self.cell_height,
                (col + 1) * self.cell_width, (row + 1) * self.cell_height)

    def _draw_caption(self, row, col, label):
        left, top, _, _ = self._bounds(row, col)
        return self.create_text(left + self.cell_width / 2, top + self.cell_height / 2,
                                text=label, fill=COLORS["text"], font=self._font)

    def clear_selection(self):
        if self._selection is not None:
            rect, caption = self._items[self._selection]
            label, color = self._cells[self._selection]
            self.itemconfigure(rect, fill=color, width=0)
            self.itemconfigure(caption, text=label)
            self._selection = None

    def mark_selected(self, row, col):
        self.clear_selection()
        self._selection = row, col
        rect, caption = self._items[self._selection]
        self.itemconfigure(rect, fill=COLORS["primary_soft"], outline=COLORS["primary"], width=1)
        self.itemconfigure(caption, text="●")

    def set_occupied(self, occupied, selected):
        self.clear_selection()
        self._blocked = occupied
        self.update_cells(self.picker_cells(occupied))
        if selected in self._items and selected not in occupied:
            self.mark_selected(*selected)
        self.reset_view()

    @classmethod
    def picker_cells(cls, occupied):
        return {(row, col): ("X", COLORS["disabled"]) if (row, col) in occupied else ("", COLORS["neutral_btn"])
                for row in range(1, cls.rows + 1)
                for col in range(1, cls.columns + 1)}

    def _cell_at(self, event):
        return int(self.canvasy(event.y) // self.cell_height), int(self.canvasx(event.x) // self.cell_width)

    def _press(self, event):
        self._pressed_cell = self._cell_at(event)

    def _click(self, event):
        cell = self._cell_at(event)
        pressed, self._pressed_cell = self._pressed_cell, None
        if cell == pressed and cell in self._items and cell not in self._blocked:
            self._cursor_cell = cell
            self.focus_set()
            self._show_focus()
            self._invoke()

    def _move(self, rows, columns):
        if self._cursor_cell is not None:
            row, col = self._cursor_cell
            while True:
                row += rows
                col += columns
                if (row, col) not in self._items:
                    break
                if (row, col) not in self._blocked:
                    self._cursor_cell = row, col
                    self._show_focus()
                    break
        return "break"

    def _show_focus(self, _event=None):
        if self._cursor_cell is None:
            return
        left, top, right, bottom = self._bounds(*self._cursor_cell)
        self.coords(self._focus_ring, left + 2, top + 2, right - 2, bottom - 2)
        self.itemconfigure(self._focus_ring, state="normal")
        first = self.canvasx(0)
        offset = left - first if left < first else max(0, right - first - self.winfo_width())
        if offset:
            units = int(abs(offset) + self.cell_width - 1) // self.cell_width
            self.xview_scroll(units if offset > 0 else -units, "units")
        reveal_widget(self, top=top, bottom=bottom)

    def _invoke(self, _event=None):
        if self._cursor_cell is not None:
            self._activate(*self._cursor_cell)
        return "break"


def _position_picker(parent, occupied, initial):
    card = make_card(parent, padx=6, pady=6)
    card.pack(fill="x", pady=8)
    position = tk.StringVar(master=card)
    caption = tk.StringVar(master=card)
    ctk.CTkLabel(card, textvariable=caption, font=("Arial", 16, "bold")).pack(anchor="w", padx=8)
    ctk.CTkLabel(card, text="X = ocupada · Use as setas para navegar e Enter para selecionar",
                 text_color=COLORS["muted"], font=("Arial", 13), wraplength=380).pack(anchor="w", padx=8)

    def select(row, col):
        matrix.mark_selected(row, col)
        position.set(f"{row},{col}")
        caption.set(f"Posição selecionada: {make_position_label(row, col)}")

    matrix = PositionMatrix(card, PositionMatrix.picker_cells(occupied), select, blocked=occupied)

    def reset(occupied, initial):
        matrix.set_occupied(occupied, initial)
        if initial is not None:
            row, col = initial
            position.set(f"{row},{col}")
            caption.set(f"Posição selecionada: {make_position_label(row, col)}")
        else:
            position.set("")
            caption.set("")

    if initial is not None:
        reset(occupied, initial)
    return position, reset


@session_page(section="medicine", require_full_access=True)
def cadastrar_medicamento(root, nusp, full_access):
    from golgibot.ui.usuarios import menu_tipo

    wrapper, footer = frame_base(root, "Cadastro de tipos de medicamentos", nusp, full_access=full_access)
    ctk.CTkLabel(wrapper, text="Cadastre o tipo de medicamento. Validade e código de barras são registrados no reestoque.", wraplength=380, justify="left", text_color=COLORS["muted"]).pack(anchor="w", pady=(0, 10))

    form = make_card(wrapper, padx=10, pady=8)
    form.pack(fill="x")
    form.columnconfigure(1, weight=1)
    entries = {}
    fields = [
        ("Nome do medicamento", "name"),
        ("Concentração", "concentration"),
        ("Forma farmacêutica", "pharmaceutical_form"),
        ("Via", "route"),
        ("Dose padrão / observação", "default_dose"),
        ("Estoque mínimo", "min_stock_quantity"),
    ]
    for i, (label, key) in enumerate(fields):
        ctk.CTkLabel(form, text=label + ":").grid(row=i, column=0, sticky="w", pady=3)
        entry = form_entry(form, width=170)
        entry.grid(row=i, column=1, sticky="ew", pady=3, padx=6)
        entries[key] = entry

    picker_area = tk.Frame(wrapper, bg=COLORS["bg"])
    position_var, reset_picker = _position_picker(picker_area, {}, None)
    mark_saved = track_changes(footer, *(entry.get for entry in entries.values()), position_var.get)
    status = plain_label(wrapper, wraplength=380, justify="left", fg=COLORS["danger"])
    resumo = plain_label(picker_area, wraplength=360, justify="left", fg=COLORS["muted"])
    resumo.pack(anchor="w", pady=(0, 6))

    def salvar():
        if not has_management_access(root, nusp):
            return
        try:
            name = entries["name"].get().strip()
            if not name:
                messagebox.showerror("Erro", "Informe o nome do medicamento.")
                return
            r, c = [int(x) for x in position_var.get().split(",")]
            add_medicine_type(
                name,
                entries["concentration"].get().strip(),
                entries["pharmaceutical_form"].get().strip(),
                entries["route"].get().strip(),
                entries["default_dose"].get().strip(),
                r,
                c,
                entries["min_stock_quantity"].get().strip() or 0,
            )
            mark_saved()
            messagebox.showinfo("Sucesso", "Tipo de medicamento cadastrado. Ele já aparecerá na lista do app de prescrição.")
            cadastrar_medicamento(root, nusp)
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível cadastrar.\n{erro}")

    save_button = light_button(picker_area, text="Salvar tipo de medicamento", command=salvar, role="primary")
    save_button.pack(anchor="w", pady=10)
    add_fixed_footer(footer, [("Voltar ao menu", lambda: menu_tipo(root, nusp))])

    def atualizar_pagina():
        occupied_rows = list_occupied_positions()
        occupied = {(int(m["position_row"]), int(m["position_col"])) for m in occupied_rows
                    if m.get("position_row") is not None and m.get("position_col") is not None}
        first_free = next((cell for cell in PositionMatrix.picker_cells(()) if cell not in occupied), None)
        for entry in entries.values():
            entry.delete(0, tk.END)
        reset_picker(occupied, first_free)
        mark_saved()
        if first_free is None:
            picker_area.pack_forget()
            status.configure(text="Todas as posições estão ocupadas. Libere uma posição antes de cadastrar outro tipo.")
            status.pack(anchor="w", pady=8)
        else:
            status.pack_forget()
            labels = [f"{m.get('position_label')}: {m.get('name')} {m.get('concentration') or ''}".strip()
                      for m in occupied_rows[:8]]
            if len(occupied_rows) > 8:
                labels.append(f"+{len(occupied_rows)-8} posição(ões)")
            if labels:
                resumo.configure(text="Posições ocupadas: " + "; ".join(labels))
                resumo.pack(anchor="w", pady=(0, 6), before=save_button)
            else:
                resumo.pack_forget()
            picker_area.pack(fill="x")

    return atualizar_pagina


def _medicine_combo_values():
    meds = list_medicines()
    values = []
    lookup = {}
    for m in meds:
        label = f"{m['id']} - {m['name']} {m.get('concentration') or ''} ({m.get('position_label') or 'sem posição'})"
        values.append(label)
        lookup[label] = m
    return values, lookup


@session_page(section="restock")
def gerenciar_estoque(root, nusp, full_access):
    from golgibot.ui.usuarios import menu_tipo

    wrapper, footer = frame_base(root, "Gerenciamento de estoque / reestocagem", nusp, full_access=full_access)
    info_banner(wrapper, "Bipe várias unidades e salve todas de uma vez. Erros de validade, duplicidade ou código inválido aparecem antes de salvar.").pack(fill="x", pady=(0, 10))
    status_vazio = plain_label(wrapper, text="Nenhum tipo de medicamento cadastrado.")
    body = tk.Frame(wrapper, bg=COLORS["bg"])
    lookup = {}
    form = make_card(body, padx=10, pady=8)
    form.pack(fill="x")
    form.columnconfigure(1, weight=1)
    ctk.CTkLabel(form, text="Tipo de medicamento:").grid(row=0, column=0, sticky="w", pady=3)
    combo = ttk.Combobox(form, width=14, state="readonly")
    combo.grid(row=0, column=1, sticky="ew", pady=3, padx=6)
    ctk.CTkLabel(form, text="Validade (dd/mm/aaaa):").grid(row=1, column=0, sticky="w", pady=3)
    validade_entry=form_entry(form, width=144)
    validade_entry.grid(row=1, column=1, sticky="w", pady=3, padx=6)
    validade_entry.bind("<KeyRelease>", lambda e: format_date_entry(e, validade_entry))
    ctk.CTkLabel(form, text="Código de barras:").grid(row=2, column=0, sticky="w", pady=3)
    codigo_entry=form_entry(form, width=170)
    codigo_entry.grid(row=2, column=1, sticky="w", pady=3, padx=6)
    tree=ttk.Treeview(body, columns=("codigo","validade","status"), show="headings", height=10)
    for c,h,w in [("codigo","Código de barras",230),("validade","Validade",130),("status","Status",360)]:
        tree.heading(c,text=h); tree.column(c,width=w)
    pack_table(tree, pady=10)
    staged=[]
    mark_saved = track_changes(footer, lambda: bool(staged), combo.get, validade_entry.get, codigo_entry.get)
    footer.master.leave_message = (
        "Deseja descartar os campos e a lista de reposição desta página? "
        "As unidades já gravadas no estoque serão mantidas."
    )
    status_var=tk.StringVar(value="")
    ctk.CTkLabel(body, textvariable=status_var, wraplength=360, text_color=COLORS["danger"]).pack(anchor="w")
    def bipar():
        code=codigo_entry.get().strip(); exp=validade_entry.get().strip()
        if not code:
            status_var.set("Informe o código de barras."); return
        try:
            exp_norm=normalize_expiration_date(exp)
            # add_stock_unit fará a validação final de vencimento/duplicidade. Aqui simulamos inserindo em lista temporária.
            if get_stock_unit_by_qrcode(code):
                raise ValueError("Código já cadastrado no estoque.")
            if any(x[0]==code for x in staged):
                raise ValueError("Código já bipado nesta reposição.")
            if datetime.strptime(exp_norm, "%Y-%m-%d").date() < datetime.now().date():
                raise ValueError("Medicamento vencido. Cadastro bloqueado.")
            staged.append((code, exp_norm))
            line = tree.insert("", "end", values=(code, datetime.strptime(exp_norm, "%Y-%m-%d").strftime("%d/%m/%Y"), "OK - aguardando salvar"))
            tree.see(line)
            codigo_entry.delete(0, tk.END); codigo_entry.focus_set(); status_var.set("")
        except Exception as erro:
            status_var.set(str(erro))
    def salvar_lote():
        if not staged:
            messagebox.showwarning("Sem itens", "Bipe ao menos uma unidade antes de salvar."); return
        try:
            med=lookup[combo.get()]
            for code, exp_norm in staged:
                add_stock_unit(med["id"], code, "", exp_norm, "", "", nusp)
            mark_saved()
            messagebox.showinfo("Reestoque salvo", f"{len(staged)} unidade(s) salvas no estoque.")
            gerenciar_estoque(root, nusp, preselected_medicine_id=med["id"])
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível salvar o lote.\n{erro}")
    codigo_entry.bind("<Return>", lambda event: bipar())
    btns = tk.Frame(body, bg=COLORS["bg"])
    btns.pack(fill="x", pady=8)

    def limpar_lote():
        staged.clear()
        tree.delete(*tree.get_children())
        status_var.set("")

    layout_buttons(btns, [
        action_button(btns, text="Bipar / adicionar à lista", command=bipar),
        action_button(btns, text="Salvar lote de reestoque", command=salvar_lote, role="primary"),
        action_button(btns, text="Limpar lista", command=limpar_lote),
    ])

    def atualizar_pagina(preselected_medicine_id=None):
        nonlocal lookup
        values, lookup = _medicine_combo_values()
        combo.configure(values=values)
        limpar_lote()
        validade_entry.delete(0, tk.END)
        codigo_entry.delete(0, tk.END)
        if values:
            selected_index = next((i for i, label in enumerate(values)
                                   if preselected_medicine_id is not None
                                   and int(lookup[label]["id"]) == int(preselected_medicine_id)), 0)
            combo.current(selected_index)
            status_vazio.pack_forget()
            body.pack(fill="x")
            footer.master.initial_focus = codigo_entry
        else:
            combo.set("")
            body.pack_forget()
            status_vazio.pack(anchor="w")
            footer.master.initial_focus = None
        mark_saved()

    add_fixed_footer(footer, [("Consultar estoque", lambda: mostrar_estoque(root, nusp)),
                              ("Voltar ao menu", lambda: menu_tipo(root, nusp))])
    return atualizar_pagina


@session_page(section="stock")
def mostrar_estoque(root, nusp, can_manage):
    from golgibot.ui.usuarios import menu_tipo

    wrapper, footer = frame_base(root, "Consulta visual de estoque", nusp, full_access=can_manage)
    can_restock = True

    summary_rows = []
    by_pos = {}

    def carregar_posicoes():
        nonlocal summary_rows, by_pos
        summary_rows = get_stock_summary_by_position()
        by_pos = {
            (int(m["position_row"]), int(m["position_col"])): m
            for m in summary_rows
            if m.get("position_row") is not None and m.get("position_col") is not None
        }
        cells = {}
        for row in range(1, PositionMatrix.rows + 1):
            for col in range(1, PositionMatrix.columns + 1):
                data = by_pos.get((row, col))
                if data is None:
                    cells[row, col] = "", COLORS["neutral_btn"]
                    continue
                qty = int(data.get("stock_qty") or 0)
                min_qty = int(data.get("min_stock_quantity") or 0)
                if qty == 0:
                    color = COLORS["warning_soft"]
                elif qty < min_qty:
                    color = COLORS["danger_soft"]
                else:
                    color = COLORS["success_soft"]
                cells[row, col] = str(qty), color
        return cells

    main_area = tk.Frame(wrapper, bg=COLORS["bg"])
    main_area.pack(fill="x")

    matrix_card = make_card(main_area, padx=0, pady=0)
    plain_label(matrix_card, text="Posições do equipamento",
                 font=("Arial", 13, "bold")).pack(anchor="w", padx=12, pady=(8, 0))
    plain_label(matrix_card, text="Use a barra horizontal, Shift + roda ou as setas.",
                 fg=COLORS["muted"], font=("Arial", 10)).pack(anchor="w", padx=12)
    legend = tk.Frame(matrix_card, bg=COLORS["surface"])
    legend.pack(anchor="w", padx=12, pady=(0, 6))
    for index, (label, color) in enumerate([
        ("Abaixo do mínimo", "danger_soft"), ("Estoque OK", "success_soft"),
        ("Sem estoque", "warning_soft"), ("Sem cadastro", "neutral_btn"),
    ]):
        plain_label(legend, text=label, bg=COLORS[color], padx=6, pady=2, font=("Arial", 10)).grid(
            row=index // 2, column=index % 2, sticky="ew", padx=(0, 4), pady=2
        )

    search_card = make_card(main_area, padx=0, pady=0)
    plain_label(search_card, text="Buscar medicamento", font=("Arial", 13, "bold")).pack(
        anchor="w", padx=12, pady=(8, 0)
    )
    busca_var = tk.StringVar(master=wrapper)
    busca_entry = light_entry(search_card, textvariable=busca_var, width=22)
    busca_entry.pack(fill="x", padx=12, pady=(4, 8))
    results = tk.Frame(search_card, bg=COLORS["surface"])
    results.pack(fill="x", padx=12)
    result_list = tk.Listbox(results, width=1, height=5, font=("Arial", 11),
                             borderwidth=0, highlightthickness=1, highlightbackground=COLORS["border"],
                             selectbackground=COLORS["primary"], selectforeground="white")
    result_scrollbar = ttk.Scrollbar(results, orient="vertical", command=result_list.yview)
    bind_scrollbar_wheel(result_scrollbar, result_list.yview)
    result_scrollbar.pack(side="right", fill="y")
    result_list.configure(yscrollcommand=result_scrollbar.set)
    result_list.pack(side="left", fill="both", expand=True)
    result_horizontal = ttk.Scrollbar(search_card, orient="horizontal", command=result_list.xview)
    bind_scrollbar_wheel(result_horizontal, result_list.xview)
    result_horizontal.pack(fill="x", padx=12)
    result_list.configure(xscrollcommand=result_horizontal.set)

    main_area.columnconfigure(0, weight=1)
    search_card.grid(row=0, column=0, sticky="ew", pady=(0, 8))
    matrix_card.grid(row=1, column=0, sticky="ew")

    def layout(event):
        wide = event.width >= main_area.winfo_fpixels("1i") * (850 / 96)
        if wide:
            matrix_card.grid(row=0, column=0, sticky="new", padx=(0, 8))
            search_card.grid(row=0, column=1, sticky="new", pady=0)
        else:
            search_card.grid(row=0, column=0, sticky="ew", pady=(0, 8))
            matrix_card.grid(row=1, column=0, sticky="ew", padx=0)
        result_list.configure(height=12 if wide else 5)

    main_area.bind("<Configure>", layout)
    result_lookup = {}

    def medicine_display(m):
        nome = f"{m.get('name')} {m.get('concentration') or ''}".strip()
        pos = m.get("position_label") or "sem posição"
        qty = int(m.get("stock_qty") or 0)
        min_q = int(m.get("min_stock_quantity") or 0)
        alerta = " - abaixo do mínimo" if min_q > 0 and qty < min_q else ""
        return f"{nome} | {pos} | estoque: {qty}{alerta}"

    def atualizar_busca(*_):
        termo = busca_var.get().strip().lower()
        result_list.delete(0, tk.END)
        result_lookup.clear()
        candidatos = []
        for m in summary_rows:
            nome = f"{m.get('name') or ''} {m.get('concentration') or ''} {m.get('position_label') or ''}".lower()
            if not termo or termo in nome:
                candidatos.append(m)
        for idx, m in enumerate(candidatos[:80]):
            result_lookup[idx] = m
            result_list.insert(tk.END, medicine_display(m))

    def abrir_resultado(_event=None):
        sel = result_list.curselection()
        if not sel:
            return
        med = result_lookup.get(sel[0])
        if med:
            mostrar_detalhe_posicao(root, nusp, med, can_restock, can_manage)

    busca_var.trace_add("write", atualizar_busca)
    result_list.bind("<Double-Button-1>", abrir_resultado)
    result_list.bind("<Return>", abrir_resultado)
    light_button(search_card, "Abrir selecionado", abrir_resultado, role="primary").pack(fill="x", padx=12, pady=(4, 10))
    busca_entry.bind("<Down>", lambda event: result_list.focus_set())

    def open_position(row, col):
        data = by_pos.get((row, col))
        if not data:
            messagebox.showinfo("Posição sem cadastro", f"A posição {make_position_label(row, col)} ainda não possui tipo de medicamento cadastrado.")
            return
        mostrar_detalhe_posicao(root, nusp, data, can_restock, can_manage)

    cells = {(row, col): ("", COLORS["neutral_btn"])
             for row in range(1, PositionMatrix.rows + 1)
             for col in range(1, PositionMatrix.columns + 1)}
    matrix = PositionMatrix(matrix_card, cells, open_position)
    add_fixed_footer(footer, [("Voltar ao menu", lambda: menu_tipo(root, nusp))])

    def atualizar_pagina():
        matrix.update_cells(carregar_posicoes())
        matrix.reset_view()
        if busca_var.get():
            busca_var.set("")
        else:
            atualizar_busca()

    return atualizar_pagina


@page_transition(section="stock")
def mostrar_detalhe_posicao(root, nusp, medicine_summary, can_restock=True, can_manage=False):
    wrapper, footer = frame_base(root, f"Estoque da posição {medicine_summary.get('position_label')}", nusp)
    med_title = f"{medicine_summary.get('name')} {medicine_summary.get('concentration') or ''}".strip()
    stock_qty = int(medicine_summary.get("stock_qty") or 0)
    min_q = int(medicine_summary.get("min_stock_quantity") or 0)
    ctk.CTkLabel(wrapper, text=f"Medicamento: {med_title}\n"
        f"Forma/via: {medicine_summary.get('pharmaceutical_form') or '-'} / {medicine_summary.get('route') or '-'}\n"
        f"Estoque atual: {stock_qty} unidade(s) | Estoque mínimo: {min_q} unidade(s)", font=('Arial', 14, 'bold'), justify="left").pack(anchor="w", pady=6)

    if min_q > 0 and stock_qty < min_q:
        ctk.CTkLabel(wrapper, text="Atenção: estoque abaixo do mínimo definido para esta posição.", text_color=COLORS["danger"]).pack(anchor="w", pady=(0, 6))

    columns = ("qr", "validade", "status", "entrada", "usuario")
    tree = ttk.Treeview(wrapper, columns=columns, show="headings", height=13)
    headers = [("qr", "Código de barras"), ("validade", "Validade"), ("status", "Status"), ("entrada", "Entrada"), ("usuario", "Reposto por")]
    for col, header in headers:
        tree.heading(col, text=header)
        tree.column(col, width=170)
    pack_table(tree, pady=6)
    for unit in list_stock_units_for_medicine(medicine_summary["medicine_id"]):
        tree.insert("", "end", values=(unit.get("qrcode") or "", unit.get("expiration") or "", unit.get("status") or "", unit.get("created_at") or "", unit.get("created_by_nusp") or ""))

    buttons = tk.Frame(wrapper, bg=COLORS["bg"])
    buttons.pack(fill="x", pady=8)
    actions = []
    if can_restock:
        actions.append(action_button(buttons, text="Repor este medicamento", role="primary",
                                     command=lambda: gerenciar_estoque(root, nusp, preselected_medicine_id=medicine_summary["medicine_id"])))
    if can_manage and has_management_access(root, nusp):
        actions.append(action_button(buttons, text="Editar cadastro do tipo",
                                     command=lambda: editar_medicamento(root, nusp, medicine_summary["medicine_id"])))
        actions.append(action_button(buttons, text="Apagar/desativar tipo", role="destructive",
                                     command=lambda: apagar_medicamento(root, nusp, medicine_summary["medicine_id"])))
    if actions:
        layout_buttons(buttons, actions)
    add_fixed_footer(footer, [("Voltar ao estoque visual", lambda: mostrar_estoque(root, nusp))])


def editar_medicamento(root, nusp, medicine_id):
    if not has_management_access(root, nusp):
        return
    meds = [m for m in list_medicines(active_only=True) if int(m["id"]) == int(medicine_id)]
    if not meds:
        messagebox.showerror("Erro", "Medicamento não encontrado.")
        mostrar_estoque(root, nusp)
        return
    return _mostrar_edicao(root, nusp, medicine_id, meds[0])


@page_transition(section="stock", require_full_access=True)
def _mostrar_edicao(root, nusp, medicine_id, med):
    wrapper, footer = frame_base(root, "Editar cadastro do tipo de medicamento", nusp)
    ctk.CTkLabel(wrapper, text="Edite os dados do tipo e o estoque mínimo. Para mudar de posição, selecione uma célula livre.", wraplength=380, justify="left", text_color=COLORS["muted"]).pack(anchor="w", pady=(0, 10))

    form = make_card(wrapper, padx=10, pady=8)
    form.pack(fill="x")
    form.columnconfigure(1, weight=1)
    entries = {}
    fields = [
        ("Nome do medicamento", "name"),
        ("Concentração", "concentration"),
        ("Forma farmacêutica", "pharmaceutical_form"),
        ("Via", "route"),
        ("Dose padrão / observação", "default_dose"),
        ("Estoque mínimo", "min_stock_quantity"),
    ]
    for i, (label, key) in enumerate(fields):
        ctk.CTkLabel(form, text=label + ":").grid(row=i, column=0, sticky="w", pady=3)
        entry = form_entry(form, width=170)
        entry.insert(0, str(med.get(key) or ""))
        entry.grid(row=i, column=1, sticky="ew", pady=3, padx=6)
        entries[key] = entry

    occupied_rows = list_occupied_positions()
    occupied = {
        (int(m["position_row"]), int(m["position_col"])): m
        for m in occupied_rows
        if m.get("position_row") is not None and m.get("position_col") is not None and int(m.get("id")) != int(medicine_id)
    }
    current = (int(med.get("position_row") or 1), int(med.get("position_col") or 1))
    position_var, _ = _position_picker(wrapper, occupied, current)
    mark_saved = track_changes(footer, *(entry.get for entry in entries.values()), position_var.get)

    def salvar_edicao():
        if not has_management_access(root, nusp):
            return
        try:
            if not entries["name"].get().strip():
                messagebox.showerror("Erro", "Informe o nome do medicamento.")
                return
            r, c = [int(x) for x in position_var.get().split(",")]
            update_medicine_type(
                medicine_id,
                entries["name"].get().strip(),
                entries["concentration"].get().strip(),
                entries["pharmaceutical_form"].get().strip(),
                entries["route"].get().strip(),
                entries["default_dose"].get().strip(),
                r,
                c,
                entries["min_stock_quantity"].get().strip() or 0,
            )
            mark_saved()
            messagebox.showinfo("Sucesso", "Cadastro atualizado.")
            mostrar_estoque(root, nusp)
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível editar.\n{erro}")

    action_button(wrapper, text="Salvar alterações", command=salvar_edicao, role="primary").pack(anchor="w", pady=10)
    add_fixed_footer(footer, [("Voltar ao estoque", lambda: mostrar_estoque(root, nusp))])


def apagar_medicamento(root, nusp, medicine_id):
    if not has_management_access(root, nusp):
        return
    if not messagebox.askyesno("Confirmar", "Deseja apagar/desativar este tipo de medicamento? A ação libera a posição apenas se não houver unidades em estoque."):
        return
    try:
        deactivate_medicine_type(medicine_id)
        messagebox.showinfo("Sucesso", "Medicamento desativado e posição liberada.")
        mostrar_estoque(root, nusp)
    except Exception as erro:
        messagebox.showerror("Erro", f"Não foi possível apagar/desativar.\n{erro}")
