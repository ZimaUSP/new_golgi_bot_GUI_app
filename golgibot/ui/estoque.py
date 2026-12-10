import tkinter as tk
from tkinter import ttk, messagebox
from tkinter import font as tkfont
from datetime import datetime

import customtkinter as ctk

from golgibot.dados.configuracao import stock_grid_positions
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
    _trace_auto_filter, add_fixed_footer, frame_base, layout_buttons, page_transition, reveal_widget, session_page,
)
from golgibot.ui.stock_grid import STATES, StockCell, StockGrid, stock_legend
from golgibot.ui.tabela import DataTable, TableColumn
from golgibot.ui.tema import COLORS, SPACING, info_banner, make_card, plain_label
from golgibot.ui.widgets import AlertBanner, Card, CardGrid, FormField, PrimaryButton, SearchField, SectionHeader, SecondaryButton, StatCard


_MEDICINE_FIELDS = (
    ("Nome do medicamento", "name"),
    ("Concentração", "concentration"),
    ("Forma farmacêutica", "pharmaceutical_form"),
    ("Via", "route"),
    ("Dose padrão / observação", "default_dose"),
    ("Estoque mínimo", "min_stock_quantity"),
)


def _position(item):
    try:
        row, col = int(item.get("position_row")), int(item.get("position_col"))
    except (TypeError, ValueError):
        return None
    return (row, col) if row > 0 and col > 0 else None


def _medicine_title(item):
    return " ".join(filter(None, (item.get("name"), item.get("concentration"))))


class _PositionPicker(Card):
    def __init__(self, parent):
        super().__init__(parent)
        SectionHeader(self.body, "Posição no dispensador",
                      "Setas para navegar, Ctrl + ←/→ para percorrer todas as posições e Enter para selecionar.").pack(fill="x")
        stock_legend(self.body, ("available", "occupied", "selected")).pack(fill="x", pady=(SPACING["sm"], 0))
        self._positions = set()
        self._occupied = {}
        self.grid_view = StockGrid(self.body, self._choose, on_inspect=self._describe)
        self._selection = SectionHeader(self.body, None, "")
        self._selection.pack(fill="x")
        self._details = SectionHeader(self.body, None, "")
        self._details.pack(fill="x")

    def reset(self, occupied, initial=None, *, choose_first=False):
        self._occupied = occupied
        self._positions = stock_grid_positions()
        positions = self._positions | occupied.keys()
        if initial is not None:
            # Uma edição pode conservar a posição já armazenada fora da grade padrão.
            positions.add(initial)
            self._positions.add(initial)
        self.grid_view.set_cells({
            position: StockCell("occupied" if position in occupied else "available") for position in positions
        })
        available = self._positions - occupied.keys()
        selected = initial if initial in available else None
        if choose_first and selected is None:
            selected = min(available, default=None)
        self.grid_view.select(selected)
        self._show_selection()
        if selected is None:
            self._details.set_description("Selecione uma posição disponível." if available else "Todas as posições estão ocupadas.")
        else:
            self._describe(selected)
        return bool(available)

    def position(self):
        return self.grid_view.selected

    def _choose(self, position):
        if position in self._positions and position not in self._occupied:
            self.grid_view.select(position)
            self._show_selection()
        self._describe(position)

    def _show_selection(self):
        position = self.position()
        label = make_position_label(*position) if position else "nenhuma"
        self._selection.set_description(f"Posição selecionada · {label}")

    def _describe(self, position):
        label = make_position_label(*position)
        occupied = self._occupied.get(position)
        description = f"Ocupada por {_medicine_title(occupied)}" if occupied else "Disponível para cadastro"
        self._details.set_description(f"{label} · {description}")


def _medicine_editor(parent, footer, save_label, save, *, med=None, on_return=None):
    grid = CardGrid(parent, min_width=SPACING["xxl"] * 7, max_columns=2)
    grid.pack(fill="x")
    form = Card(grid)
    SectionHeader(form.body, "Dados do medicamento").pack(fill="x")
    fields = {}
    for label, key in _MEDICINE_FIELDS:
        field = FormField(form.body, label, width=1)
        field.pack(fill="x", pady=(SPACING["sm"], 0))
        value = (med or {}).get(key)
        if value not in (None, ""):
            field.entry.insert(0, str(value))
        fields[key] = field
    grid.add(form)
    picker = _PositionPicker(grid)
    grid.add(picker)
    feedback = AlertBanner(parent, "", kind="danger")
    mark_saved = track_changes(footer, *(field.get for field in fields.values()), picker.position)

    def show_error(text, widget=feedback):
        if widget is feedback:
            feedback.set_message(text, "danger")
            feedback.pack(fill="x", before=grid, pady=(0, SPACING["sm"]))
        widget.update_idletasks()
        reveal_widget(widget)

    def submit():
        feedback.pack_forget()
        name = fields["name"]
        values = [fields[key].get().strip() for _, key in _MEDICINE_FIELDS]
        name.set_error(None if values[0] else "Informe o nome do medicamento.")
        if not values[0]:
            name.entry.focus_set()
            show_error("", name)
            return
        position = picker.position()
        if position is None:
            show_error("Selecione uma posição disponível na matriz.")
            return
        save(values, position, mark_saved, show_error)

    footer.grid(row=2, column=0, sticky="ew")
    button = PrimaryButton(footer, save_label, submit)
    actions = [button]
    if on_return is not None:
        actions.append(SecondaryButton(footer, "Voltar ao estoque", on_return))
    layout_buttons(footer, actions)
    return fields, picker, button, feedback, mark_saved


@session_page(section="medicine", require_full_access=True)
def cadastrar_medicamento(root, nusp, full_access):
    wrapper, footer = frame_base(root, "Cadastro de tipos de medicamentos", nusp, full_access=full_access, horizontal=False)

    def save(values, position, mark_saved, show_error):
        if not has_management_access(root, nusp):
            return
        try:
            add_medicine_type(*values[:5], *position, values[5] or 0)
        except Exception as error:
            show_error(f"Não foi possível cadastrar. {error}")
            return
        mark_saved()
        messagebox.showinfo("Sucesso", "Tipo de medicamento cadastrado. Ele já aparecerá na lista do app de prescrição.")
        cadastrar_medicamento(root, nusp)

    fields, picker, button, feedback, mark_saved = _medicine_editor(wrapper, footer, "Salvar tipo de medicamento", save)

    def atualizar_pagina():
        occupied = {_position(item): item for item in list_occupied_positions() if _position(item) is not None}
        for field in fields.values():
            field.entry.delete(0, tk.END)
            field.set_error()
        feedback.pack_forget()
        available = picker.reset(occupied, choose_first=True)
        button.configure(state="normal" if available else "disabled")
        mark_saved()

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


def _stock_state(item):
    quantity = int(item.get("stock_qty") or 0)
    if quantity == 0:
        return "empty"
    return "low" if quantity < int(item.get("min_stock_quantity") or 0) else "adequate"


def _stock_description(item):
    state = STATES[_stock_state(item)][1]
    return (
        f"{_medicine_title(item)}\n"
        f"Posição · {item.get('position_label') or 'Sem posição cadastrada'}\n"
        f"Estoque · {item.get('stock_qty') or 0} unidades  |  Mínimo · {item.get('min_stock_quantity') or 0}\n"
        f"Estado · {state}\n"
        f"Forma farmacêutica · {item.get('pharmaceutical_form') or '—'}  |  Via · {item.get('route') or '—'}\n"
        f"Dose padrão / observação · {item.get('default_dose') or '—'}"
    )


@session_page(section="stock")
def mostrar_estoque(root, nusp, can_manage):
    wrapper, _footer = frame_base(root, "Consulta visual de estoque", nusp, full_access=can_manage, horizontal=False)
    stats = CardGrid(wrapper, min_width=SPACING["xxl"] * 4, max_columns=4)
    stats.pack(fill="x")
    indicators = [
        StatCard(stats, "Posições cadastradas", 0, icon="archive"),
        StatCard(stats, "Estoque adequado", 0, icon="chart"),
        StatCard(stats, "Abaixo do mínimo", 0, icon="restock"),
        StatCard(stats, "Sem estoque", 0, icon="medicine"),
    ]
    for indicator in indicators:
        stats.add(indicator)

    matrix_card = Card(wrapper)
    matrix_card.pack(fill="x", pady=(SPACING["sm"], SPACING["md"]))
    SectionHeader(matrix_card.body, "Posições do equipamento",
                  "Setas para navegar, Ctrl + ←/→ para percorrer todas as posições e Enter para selecionar.").pack(fill="x")
    stock_legend(matrix_card.body, ("unregistered", "adequate", "low", "empty", "selected")).pack(
        fill="x", pady=(SPACING["sm"], 0))

    summary_rows = []
    by_pos = {}
    result_lookup = {}
    current = None

    def select_position(position):
        results.tree.selection_remove(*results.tree.selection())
        results.tree.focus("")
        matrix.select(position)
        item = by_pos.get(position)
        present(item, position)

    matrix = StockGrid(matrix_card.body, select_position)
    lower = CardGrid(wrapper, min_width=SPACING["xxl"] * 7, max_columns=2)
    lower.pack(fill="x")

    search_card = Card(lower)
    lower.add(search_card)
    busca = tk.StringVar(master=search_card)
    search_field = SearchField(search_card.body, "Buscar medicamento", textvariable=busca, width=1)
    search_field.pack(fill="x", pady=(0, SPACING["sm"]))

    details = Card(lower)
    lower.add(details)
    description = SectionHeader(details.body, "Detalhes da posição", "Selecione uma posição ou um resultado da busca.")
    description.pack(fill="x")

    def open_current():
        if current is not None:
            mostrar_detalhe_posicao(root, nusp, current, True, can_manage)

    view_button = PrimaryButton(details.body, "Ver unidades", open_current, state="disabled")
    view_button.pack(anchor="w", pady=(SPACING["sm"], 0))

    def present(item, position):
        nonlocal current
        current = item
        if item is not None:
            description.set_description(_stock_description(item))
        elif position is not None:
            description.set_description(f"{make_position_label(*position)} · Posição sem cadastro")
        else:
            description.set_description("Selecione uma posição ou um resultado da busca.")
        view_button.configure(state="normal" if item is not None else "disabled")

    def select_result(ids):
        if not ids:
            return
        item = result_lookup.get(ids[0])
        if item is not None:
            position = _position(item)
            matrix.select(position)
            present(item, position)

    def open_result(row_id):
        render_now()
        if row_id in result_lookup:
            select_result((row_id,))
            open_current()

    name_width = SPACING["xxl"] * 4
    results = DataTable(
        search_card.body,
        (TableColumn("name", "Medicamento", width=name_width),
         TableColumn("position", "Posição", width=SPACING["xl"] * 3, stretch=False)),
        height=5, on_select=select_result, on_activate=open_result, autohide_scrollbars=True,
    )
    results.tree.column("position", minwidth=SPACING["xl"] * 3)
    results.pack(fill="x")
    font = tkfont.Font(root=root, font=ttk.Style(root).lookup("Treeview", "font"))

    def search():
        nonlocal result_lookup
        term = busca.get().strip().casefold()
        result_lookup = {
            str(item["medicine_id"]): item for item in summary_rows
            if term in f"{_medicine_title(item)} {item.get('position_label') or ''}".casefold()
        }
        values = {key: (_medicine_title(item), item.get("position_label") or "—") for key, item in result_lookup.items()}
        width = max((font.measure(name) + SPACING["md"] for name, _ in values.values()), default=name_width)
        width = max(width, name_width)
        results.tree.column("name", width=width, minwidth=width)
        results.tree.configure(height=max(1, min(5, len(values))))
        results.set_rows(values)

    def enter_results(_event):
        render_now()
        if result_lookup:
            results.tree.focus_set()
        return "break"

    for key in ("<Down>", "<Return>"):
        search_field.entry.bind(key, enter_results, add="+")
    render_now = _trace_auto_filter(results, (busca,), search, debounce_ms=120)

    def atualizar_pagina():
        nonlocal summary_rows, by_pos
        summary_rows = get_stock_summary_by_position()
        by_pos = {_position(item): item for item in summary_rows if _position(item) is not None}
        states = [_stock_state(item) for item in summary_rows]
        for card, value in zip(indicators, (len(by_pos), states.count("adequate"), states.count("low"), states.count("empty"))):
            card.set_value(value)
        matrix.set_cells({
            position: StockCell(_stock_state(by_pos[position]), int(by_pos[position].get("stock_qty") or 0))
            if position in by_pos else StockCell("unregistered")
            for position in stock_grid_positions() | by_pos.keys()
        })
        matrix.select(None)
        matrix.xview_moveto(0)
        matrix.yview_moveto(0)
        present(None, None)
        results.tree.selection_remove(*results.tree.selection())
        busca.set("")
        render_now()

    return atualizar_pagina


@page_transition(section="stock")
def mostrar_detalhe_posicao(root, nusp, medicine_summary, can_restock=True, can_manage=False):
    wrapper, footer = frame_base(root, "Unidades em estoque", nusp, horizontal=False)
    summary = Card(wrapper)
    summary.pack(fill="x", pady=(0, SPACING["sm"]))
    SectionHeader(summary.body, "Detalhes da posição", _stock_description(medicine_summary)).pack(fill="x")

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
    wrapper, footer = frame_base(root, "Editar cadastro do tipo de medicamento", nusp, horizontal=False)

    def save(values, position, mark_saved, show_error):
        if not has_management_access(root, nusp):
            return
        try:
            update_medicine_type(medicine_id, *values[:5], *position, values[5] or 0)
        except Exception as error:
            show_error(f"Não foi possível editar. {error}")
            return
        mark_saved()
        messagebox.showinfo("Sucesso", "Cadastro atualizado.")
        mostrar_estoque(root, nusp)

    _, picker, button, _, mark_saved = _medicine_editor(
        wrapper, footer, "Salvar alterações", save, med=med, on_return=lambda: mostrar_estoque(root, nusp))
    occupied = {_position(item): item for item in list_occupied_positions()
                if int(item["id"]) != int(medicine_id) and _position(item) is not None}
    available = picker.reset(occupied, _position(med) or (1, 1), choose_first=False)
    button.configure(state="normal" if available else "disabled")
    mark_saved()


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
