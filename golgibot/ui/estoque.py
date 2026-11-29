import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from golgibot.dados.usuarios import has_full_access
from golgibot.dados.estoque import (
    add_medicine_type,
    add_stock_unit,
    deactivate_medicine_type,
    get_stock_summary_by_position,
    get_stock_unit_by_qrcode,
    list_medicines,
    list_occupied_positions,
    list_stock_units_for_medicine,
    normalize_expiration_date,
    update_medicine_type,
)
from golgibot.ui.componentes import add_fixed_footer, frame_base
from golgibot.ui.relatorios import _format_date_entry
from golgibot.ui.tema import COLORS, info_banner, make_card


def cadastrar_medicamento(root, nusp):
    from golgibot.ui.usuarios import menu_tipo

    wrapper = frame_base(root, "Cadastro de tipos de medicamentos", nusp)
    tk.Label(wrapper, text="Aqui são cadastrados os TIPOS de medicamentos. Validade, lote e Código de barras ficam no estoque/unidade.", fg="#555").pack(anchor="w", pady=(0, 10))

    form = tk.Frame(wrapper)
    form.pack(anchor="w")
    entries = {}
    fields = [
        ("Nome do medicamento", "name"),
        ("Concentração", "concentration"),
        ("Forma farmacêutica", "pharmaceutical_form"),
        ("Via", "route"),
        ("Dose padrão / observação", "default_dose"),
        ("Estoque mínimo para alerta", "min_stock_quantity"),
    ]
    for i, (label, key) in enumerate(fields):
        tk.Label(form, text=label + ":").grid(row=i, column=0, sticky="w", pady=3)
        entry = tk.Entry(form, width=42)
        entry.grid(row=i, column=1, sticky="w", pady=3, padx=6)
        entries[key] = entry

    occupied_rows = list_occupied_positions()
    occupied = {
        (int(m["position_row"]), int(m["position_col"])): m
        for m in occupied_rows
        if m.get("position_row") is not None and m.get("position_col") is not None
    }

    first_free = None
    for rr in range(1, 11):
        for cc in range(1, 21):
            if (rr, cc) not in occupied:
                first_free = (rr, cc)
                break
        if first_free:
            break

    if not first_free:
        tk.Label(wrapper, text="Todas as posições da matriz já estão ocupadas. Não é possível cadastrar novo tipo sem liberar uma posição.", fg=COLORS["danger"]).pack(anchor="w", pady=8)
        tk.Button(wrapper, text="Voltar ao menu", command=lambda: menu_tipo(root, nusp)).pack(anchor="w", pady=6)
        return

    def _col_label(c):
        label = ""
        while c:
            c, rem = divmod(c - 1, 26)
            label = chr(65 + rem) + label
        return label

    def _pos_label(r, c):
        return f"{r}-{_col_label(c)}"

    position_var = tk.StringVar(value=f"{first_free[0]},{first_free[1]}")
    position_display_var = tk.StringVar(value=f"Posição selecionada: {_pos_label(first_free[0], first_free[1])}")
    tk.Label(wrapper, text="Posição no equipamento (linhas numeradas e colunas com letras):", font=("Arial", 10, "bold")).pack(anchor="w", pady=(12, 4))
    tk.Label(wrapper, text="Livre = selecionável | Ocupada = X. Uma posição só pode ter um tipo de medicamento. Exemplo de posição: 3-C.", fg="#666").pack(anchor="w")
    tk.Label(wrapper, textvariable=position_display_var, fg="#333").pack(anchor="w")
    matrix_frame = tk.Frame(wrapper)
    matrix_frame.pack(anchor="w", pady=6)
    selected_button = {"button": None}

    tk.Label(matrix_frame, text="", width=4).grid(row=0, column=0)
    for c in range(1, 21):
        tk.Label(matrix_frame, text=_col_label(c), width=3, font=("Arial", 9, "bold")).grid(row=0, column=c, padx=1, pady=(0, 3))

    def selecionar_posicao(r, c, btn):
        if (r, c) in occupied:
            med = occupied[(r, c)]
            messagebox.showwarning("Posição ocupada", f"A posição {med.get('position_label')} já está ocupada por {med.get('name')} {med.get('concentration') or ''}.")
            return
        if selected_button["button"]:
            selected_button["button"].config(relief="raised", bg="SystemButtonFace")
        btn.config(relief="sunken", bg="#bfe3ff")
        selected_button["button"] = btn
        position_var.set(f"{r},{c}")
        position_display_var.set(f"Posição selecionada: {_pos_label(r, c)}")

    for r in range(1, 11):
        tk.Label(matrix_frame, text=str(r), width=4, font=("Arial", 9, "bold")).grid(row=r, column=0, padx=(0, 3), pady=1)
        for c in range(1, 21):
            if (r, c) in occupied:
                btn = tk.Button(matrix_frame, text="X", width=2, height=1, state="disabled", bg="#d9d9d9", disabledforeground="#555")
                btn.grid(row=r, column=c, padx=1, pady=1)
            else:
                btn = tk.Button(matrix_frame, text="", width=2, height=1)
                btn.config(command=lambda r=r, c=c, btn=btn: selecionar_posicao(r, c, btn))
                btn.grid(row=r, column=c, padx=1, pady=1)
                if (r, c) == first_free:
                    selecionar_posicao(r, c, btn)

    if occupied_rows:
        resumo = "; ".join([f"{m.get('position_label')}: {m.get('name')} {m.get('concentration') or ''}".strip() for m in occupied_rows[:8]])
        if len(occupied_rows) > 8:
            resumo += f"; +{len(occupied_rows)-8} posição(ões)"
        tk.Label(wrapper, text=f"Posições ocupadas: {resumo}", fg="#555", wraplength=950, justify="left").pack(anchor="w", pady=(0, 6))

    def salvar():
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
            messagebox.showinfo("Sucesso", "Tipo de medicamento cadastrado. Ele já aparecerá na lista do app de prescrição.")
            cadastrar_medicamento(root, nusp)
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível cadastrar.\n{erro}")

    tk.Button(wrapper, text="Salvar tipo de medicamento", command=salvar).pack(anchor="w", pady=10)
    tk.Button(wrapper, text="Voltar ao menu", command=lambda: menu_tipo(root, nusp)).pack(anchor="w", pady=6)


def _medicine_combo_values():
    meds = list_medicines()
    values = []
    lookup = {}
    for m in meds:
        label = f"{m['id']} - {m['name']} {m.get('concentration') or ''} ({m.get('position_label') or 'sem posição'})"
        values.append(label)
        lookup[label] = m
    return values, lookup


def gerenciar_estoque(root, nusp, preselected_medicine_id=None):
    from golgibot.ui.usuarios import menu_tipo

    wrapper = frame_base(root, "Gerenciamento de estoque / reestocagem", nusp)
    info_banner(wrapper, "Bipe várias unidades e salve todas de uma vez. Erros de validade, duplicidade ou código inválido aparecem antes de salvar.").pack(fill="x", pady=(0, 10))
    values, lookup = _medicine_combo_values()
    if not values:
        tk.Label(wrapper, text="Nenhum tipo de medicamento cadastrado.").pack(anchor="w")
        add_fixed_footer(wrapper, [("Voltar ao menu", lambda: menu_tipo(root, nusp))])
        return
    form = tk.Frame(wrapper, bg=COLORS["bg"]); form.pack(anchor="w")
    tk.Label(form, text="Tipo de medicamento:").grid(row=0, column=0, sticky="w", pady=3)
    combo = ttk.Combobox(form, values=values, width=58, state="readonly")
    combo.grid(row=0, column=1, pady=3, padx=6)
    selected_index=0
    if preselected_medicine_id is not None:
        for idx,label in enumerate(values):
            if int(lookup[label]["id"]) == int(preselected_medicine_id): selected_index=idx; break
    combo.current(selected_index)
    tk.Label(form, text="Validade (dd/mm/aaaa):").grid(row=1, column=0, sticky="w", pady=3)
    validade_entry=tk.Entry(form, width=18)
    validade_entry.grid(row=1, column=1, sticky="w", pady=3, padx=6)
    validade_entry.bind("<KeyRelease>", lambda e: _format_date_entry(e, validade_entry))
    tk.Label(form, text="Código de barras:").grid(row=2, column=0, sticky="w", pady=3)
    codigo_entry=tk.Entry(form, width=42)
    codigo_entry.grid(row=2, column=1, sticky="w", pady=3, padx=6)
    tree=ttk.Treeview(wrapper, columns=("codigo","validade","status"), show="headings", height=10)
    for c,h,w in [("codigo","Código de barras",230),("validade","Validade",130),("status","Status",360)]:
        tree.heading(c,text=h); tree.column(c,width=w)
    tree.pack(anchor="w", fill="x", pady=10)
    staged=[]
    status_var=tk.StringVar(value="")
    tk.Label(wrapper, textvariable=status_var, fg=COLORS["danger"], wraplength=1000).pack(anchor="w")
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
            tree.insert("", "end", values=(code, datetime.strptime(exp_norm, "%Y-%m-%d").strftime("%d/%m/%Y"), "OK - aguardando salvar"))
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
            messagebox.showinfo("Reestoque salvo", f"{len(staged)} unidade(s) salvas no estoque.")
            gerenciar_estoque(root, nusp, preselected_medicine_id=med["id"])
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível salvar o lote.\n{erro}")
    btns=tk.Frame(wrapper,bg=COLORS["bg"]); btns.pack(anchor="w", pady=8)
    tk.Button(btns, text="Bipar / adicionar à lista", command=bipar).pack(side="left", padx=(0,8))
    tk.Button(btns, text="Salvar lote de reestoque", command=salvar_lote).pack(side="left", padx=8)
    tk.Button(btns, text="Limpar lista", command=lambda: (staged.clear(), [tree.delete(i) for i in tree.get_children()], status_var.set(""))).pack(side="left", padx=8)
    add_fixed_footer(wrapper, [("Consultar estoque", lambda: mostrar_estoque(root, nusp)), ("Voltar ao menu", lambda: menu_tipo(root, nusp))])


def mostrar_estoque(root, nusp):
    from golgibot.ui.usuarios import menu_tipo

    wrapper = frame_base(root, "Consulta visual de estoque", nusp)
    can_restock = True
    can_manage = has_full_access(nusp)

    tk.Label(wrapper, text=(
        "Cada quadrado representa uma posição física do equipamento. O número indica a quantidade em estoque. "
        "Quadrados vazios ainda não possuem medicamento cadastrado. Use a busca lateral para localizar rapidamente um medicamento."
    ), fg="#555", wraplength=1000, justify="left").pack(anchor="w", pady=(0, 8))

    summary_rows = get_stock_summary_by_position()
    by_pos = {
        (int(m["position_row"]), int(m["position_col"])): m
        for m in summary_rows
        if m.get("position_row") is not None and m.get("position_col") is not None
    }

    legend = tk.Frame(wrapper, bg=COLORS["bg"])
    legend.pack(anchor="w", pady=(0, 6))
    tk.Label(legend, text="Legenda: ", bg=COLORS["bg"]).pack(side="left")
    tk.Label(legend, text=" abaixo do mínimo ", bg=COLORS["danger_soft"]).pack(side="left", padx=4)
    tk.Label(legend, text=" ok ", bg=COLORS["success_soft"]).pack(side="left", padx=4)
    tk.Label(legend, text=" cadastrado, sem estoque ", bg=COLORS["warning_soft"]).pack(side="left", padx=4)
    tk.Label(legend, text=" sem cadastro ", bg=COLORS["neutral_btn"]).pack(side="left", padx=4)

    main_area = tk.Frame(wrapper, bg=COLORS["bg"])
    main_area.pack(anchor="w", fill="both", expand=True, pady=6)

    matrix_frame = tk.Frame(main_area, bg=COLORS["bg"])
    matrix_frame.pack(side="left", anchor="nw", padx=(0, 18))

    search_card = make_card(main_area)
    search_card.pack(side="left", anchor="n", fill="y", padx=(8, 0), pady=0)
    tk.Label(search_card, text="Buscar medicamento", font=("Arial", 16, "bold"), fg=COLORS["text"], bg=COLORS["surface"]).pack(anchor="w")
    tk.Label(search_card, text="Digite parte do nome ou concentração. Clique no resultado para abrir o gerenciamento da posição.", fg=COLORS["muted"], bg=COLORS["surface"], wraplength=300, justify="left").pack(anchor="w", pady=(2, 8))
    busca_var = tk.StringVar()
    busca_entry = tk.Entry(search_card, textvariable=busca_var, width=34, font=("Arial", 12))
    busca_entry.pack(anchor="w", fill="x", pady=(0, 8))
    result_list = tk.Listbox(search_card, width=42, height=18, font=("Arial", 11))
    result_list.pack(anchor="w", fill="both", expand=True)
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
    tk.Button(search_card, text="Abrir medicamento selecionado", command=abrir_resultado).pack(anchor="w", pady=8)

    def _col_label(c):
        label = ""
        c = int(c)
        while c > 0:
            c, rem = divmod(c - 1, 26)
            label = chr(65 + rem) + label
        return label

    def _pos_label(row, col):
        return f"{row}-{_col_label(col)}"

    def open_position(row, col):
        data = by_pos.get((row, col))
        if not data:
            messagebox.showinfo("Posição sem cadastro", f"A posição {_pos_label(row, col)} ainda não possui tipo de medicamento cadastrado.")
            return
        mostrar_detalhe_posicao(root, nusp, data, can_restock, can_manage)

    tk.Label(matrix_frame, text="", width=4, bg=COLORS["bg"]).grid(row=0, column=0)
    for c in range(1, 21):
        tk.Label(matrix_frame, text=_col_label(c), width=4, font=("Arial", 10, "bold"), bg=COLORS["bg"], fg=COLORS["text"]).grid(row=0, column=c, padx=1, pady=(0, 3))
    for r in range(1, 11):
        tk.Label(matrix_frame, text=str(r), width=4, font=("Arial", 10, "bold"), bg=COLORS["bg"], fg=COLORS["text"]).grid(row=r, column=0, padx=(0, 3), pady=1)
        for c in range(1, 21):
            data = by_pos.get((r, c))
            if not data:
                text = ""
                bg = COLORS["neutral_btn"]
            else:
                qty = int(data.get("stock_qty") or 0)
                min_q = int(data.get("min_stock_quantity") or 0)
                text = str(qty)
                if qty == 0:
                    bg = COLORS["warning_soft"]
                elif min_q > 0 and qty < min_q:
                    bg = COLORS["danger_soft"]
                else:
                    bg = COLORS["success_soft"]
            btn = tk.Button(matrix_frame, text=text, width=4, height=2, bg=bg, command=lambda r=r, c=c: open_position(r, c))
            btn.grid(row=r, column=c, padx=1, pady=1)

    atualizar_busca()
    tk.Label(wrapper, text="Clique em uma posição ocupada ou use a busca lateral para ver código de barras, validade, status e opções de reposição/edição.", fg="#666", bg=COLORS["bg"]).pack(anchor="w", pady=(6, 2))
    tk.Button(wrapper, text="Voltar ao menu", command=lambda: menu_tipo(root, nusp)).pack(anchor="w", pady=8)


def mostrar_detalhe_posicao(root, nusp, medicine_summary, can_restock=True, can_manage=False):
    wrapper = frame_base(root, f"Estoque da posição {medicine_summary.get('position_label')}", nusp)
    med_title = f"{medicine_summary.get('name')} {medicine_summary.get('concentration') or ''}".strip()
    stock_qty = int(medicine_summary.get("stock_qty") or 0)
    min_q = int(medicine_summary.get("min_stock_quantity") or 0)
    tk.Label(wrapper, text=(
        f"Medicamento: {med_title}\n"
        f"Forma/via: {medicine_summary.get('pharmaceutical_form') or '-'} / {medicine_summary.get('route') or '-'}\n"
        f"Estoque atual: {stock_qty} unidade(s) | Estoque mínimo: {min_q} unidade(s)"
    ), font=("Arial", 11, "bold"), justify="left").pack(anchor="w", pady=6)

    if min_q > 0 and stock_qty < min_q:
        tk.Label(wrapper, text="Atenção: estoque abaixo do mínimo definido para esta posição.", fg=COLORS["danger"]).pack(anchor="w", pady=(0, 6))

    columns = ("qr", "validade", "status", "entrada", "usuario")
    tree = ttk.Treeview(wrapper, columns=columns, show="headings", height=13)
    headers = [("qr", "Código de barras"), ("validade", "Validade"), ("status", "Status"), ("entrada", "Entrada"), ("usuario", "Reposto por")]
    for col, header in headers:
        tree.heading(col, text=header)
        tree.column(col, width=170)
    tree.pack(fill="both", expand=True, pady=6)
    for unit in list_stock_units_for_medicine(medicine_summary["medicine_id"]):
        tree.insert("", "end", values=(unit.get("qrcode") or "", unit.get("expiration") or "", unit.get("status") or "", unit.get("created_at") or "", unit.get("created_by_nusp") or ""))

    buttons = tk.Frame(wrapper)
    buttons.pack(anchor="w", pady=8)
    if can_restock:
        tk.Button(buttons, text="Repor este medicamento", command=lambda: gerenciar_estoque(root, nusp, preselected_medicine_id=medicine_summary["medicine_id"])).pack(side="left", padx=(0, 6))
    if can_manage:
        tk.Button(buttons, text="Editar cadastro do tipo", command=lambda: editar_medicamento(root, nusp, medicine_summary["medicine_id"])).pack(side="left", padx=6)
        tk.Button(buttons, text="Apagar/desativar tipo", command=lambda: apagar_medicamento(root, nusp, medicine_summary["medicine_id"])).pack(side="left", padx=6)
    tk.Button(buttons, text="Voltar ao estoque visual", command=lambda: mostrar_estoque(root, nusp)).pack(side="left", padx=6)


def editar_medicamento(root, nusp, medicine_id):
    meds = [m for m in list_medicines(active_only=True) if int(m["id"]) == int(medicine_id)]
    if not meds:
        messagebox.showerror("Erro", "Medicamento não encontrado.")
        mostrar_estoque(root, nusp)
        return
    med = meds[0]
    wrapper = frame_base(root, "Editar cadastro do tipo de medicamento", nusp)
    tk.Label(wrapper, text="Edite dados do tipo e o estoque mínimo. A posição só pode ser alterada para uma posição livre.", fg="#555").pack(anchor="w", pady=(0, 10))

    form = tk.Frame(wrapper)
    form.pack(anchor="w")
    entries = {}
    fields = [
        ("Nome do medicamento", "name"),
        ("Concentração", "concentration"),
        ("Forma farmacêutica", "pharmaceutical_form"),
        ("Via", "route"),
        ("Dose padrão / observação", "default_dose"),
        ("Estoque mínimo para alerta", "min_stock_quantity"),
    ]
    for i, (label, key) in enumerate(fields):
        tk.Label(form, text=label + ":").grid(row=i, column=0, sticky="w", pady=3)
        entry = tk.Entry(form, width=42)
        entry.insert(0, str(med.get(key) or ""))
        entry.grid(row=i, column=1, sticky="w", pady=3, padx=6)
        entries[key] = entry

    occupied_rows = list_occupied_positions()
    occupied = {
        (int(m["position_row"]), int(m["position_col"])): m
        for m in occupied_rows
        if m.get("position_row") is not None and m.get("position_col") is not None and int(m.get("id")) != int(medicine_id)
    }
    def _col_label(c):
        label = ""
        while c:
            c, rem = divmod(c - 1, 26)
            label = chr(65 + rem) + label
        return label

    def _pos_label(r, c):
        return f"{r}-{_col_label(c)}"

    cur_r = int(med.get("position_row") or 1)
    cur_c = int(med.get("position_col") or 1)
    position_var = tk.StringVar(value=f"{cur_r},{cur_c}")
    position_display_var = tk.StringVar(value=f"Posição selecionada: {_pos_label(cur_r, cur_c)}")
    tk.Label(wrapper, text="Posição no equipamento (linhas numeradas e colunas com letras):", font=("Arial", 10, "bold")).pack(anchor="w", pady=(12, 4))
    tk.Label(wrapper, text="Livre = selecionável | Ocupada = X. Exemplo de posição: 3-C.", fg="#666").pack(anchor="w")
    tk.Label(wrapper, textvariable=position_display_var, fg="#333").pack(anchor="w")
    matrix_frame = tk.Frame(wrapper)
    matrix_frame.pack(anchor="w", pady=6)
    selected_button = {"button": None}

    tk.Label(matrix_frame, text="", width=4).grid(row=0, column=0)
    for c in range(1, 21):
        tk.Label(matrix_frame, text=_col_label(c), width=3, font=("Arial", 9, "bold")).grid(row=0, column=c, padx=1, pady=(0, 3))

    def selecionar_posicao(r, c, btn):
        if (r, c) in occupied:
            other = occupied[(r, c)]
            messagebox.showwarning("Posição ocupada", f"Esta posição já está ocupada por {other.get('name')} {other.get('concentration') or ''}.")
            return
        if selected_button["button"]:
            selected_button["button"].config(relief="raised", bg="SystemButtonFace")
        btn.config(relief="sunken", bg="#bfe3ff")
        selected_button["button"] = btn
        position_var.set(f"{r},{c}")
        position_display_var.set(f"Posição selecionada: {_pos_label(r, c)}")

    for r in range(1, 11):
        tk.Label(matrix_frame, text=str(r), width=4, font=("Arial", 9, "bold")).grid(row=r, column=0, padx=(0, 3), pady=1)
        for c in range(1, 21):
            if (r, c) in occupied:
                btn = tk.Button(matrix_frame, text="X", width=2, height=1, state="disabled", bg="#d9d9d9", disabledforeground="#555")
            else:
                btn = tk.Button(matrix_frame, text="●" if (r, c) == (cur_r, cur_c) else "", width=2, height=1)
                btn.config(command=lambda r=r, c=c, btn=btn: selecionar_posicao(r, c, btn))
            btn.grid(row=r, column=c, padx=1, pady=1)
            if (r, c) == (cur_r, cur_c):
                selecionar_posicao(r, c, btn)

    def salvar_edicao():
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
            messagebox.showinfo("Sucesso", "Cadastro atualizado.")
            mostrar_estoque(root, nusp)
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível editar.\n{erro}")

    tk.Button(wrapper, text="Salvar alterações", command=salvar_edicao).pack(anchor="w", pady=10)
    tk.Button(wrapper, text="Voltar ao estoque", command=lambda: mostrar_estoque(root, nusp)).pack(anchor="w", pady=6)


def apagar_medicamento(root, nusp, medicine_id):
    if not messagebox.askyesno("Confirmar", "Deseja apagar/desativar este tipo de medicamento? A ação libera a posição apenas se não houver unidades em estoque."):
        return
    try:
        deactivate_medicine_type(medicine_id)
        messagebox.showinfo("Sucesso", "Medicamento desativado e posição liberada.")
        mostrar_estoque(root, nusp)
    except Exception as erro:
        messagebox.showerror("Erro", f"Não foi possível apagar/desativar.\n{erro}")
