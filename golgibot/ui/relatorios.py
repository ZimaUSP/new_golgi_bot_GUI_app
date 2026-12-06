import os
import sys
import tempfile
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from golgibot.dados.estoque import list_medicines, normalize_expiration_date
from golgibot.dados.eventos import get_events
from golgibot.dados.usuarios import list_users
from golgibot.exportacao import export_events_csv, export_events_pdf
from golgibot.ui.componentes import (
    light_button, light_entry, pack_table, format_date_entry,
    _trace_auto_filter,
    add_fixed_footer, layout_buttons,
    frame_base, session_page,
)
from golgibot.ui.documentos import processar_pdf
from golgibot.ui.tema import COLORS, make_card, plain_label

CLINIC_OPTIONS = ["Clínica Médica", "Clínica Cirúrgica", "Pediatria", "Pronto-Socorro", "UTI"]
STATUS_OPTIONS = ["Todos", "PENDENTE", "PARCIAL", "DISPENSADA"]


@session_page(section="reports")
def mostrar_relatorios(root, nusp, acesso_total):
    from golgibot.ui.usuarios import menu_tipo

    wrapper, footer = frame_base(root, "Relatórios e rastreabilidade", nusp, full_access=acesso_total)
    plain_label(wrapper, text="Farmacêuticos podem ver todos os usuários." if acesso_total else "Usuários operacionais visualizam apenas suas próprias transações.", fg="#555", wraplength=390, justify="left").pack(anchor="w", pady=(0,8))
    filtros=make_card(wrapper, padx=12, pady=10); filtros.pack(anchor="w", fill="x", pady=(0,8))
    filtros.columnconfigure(1, weight=1)
    matricula_var=tk.StringVar(); clinica_var=tk.StringVar(value="Todas"); status_var=tk.StringVar(value="Todos")
    data_ini_var=tk.StringVar(); data_fim_var=tk.StringVar()
    plain_label(filtros, text="Matrícula:").grid(row=0,column=0,sticky="w",pady=3)
    light_entry(filtros, textvariable=matricula_var, width=19).grid(row=0,column=1,sticky="ew",padx=6,pady=3)
    plain_label(filtros, text="Clínica:").grid(row=1,column=0,sticky="w",pady=3)
    ttk.Combobox(filtros,textvariable=clinica_var,values=["Todas"]+CLINIC_OPTIONS,state="readonly",width=14).grid(row=1,column=1,sticky="ew",padx=6,pady=3)
    plain_label(filtros, text="Status:").grid(row=2,column=0,sticky="w",pady=3)
    ttk.Combobox(filtros,textvariable=status_var,values=STATUS_OPTIONS,state="readonly",width=14).grid(row=2,column=1,sticky="ew",padx=6,pady=3)
    plain_label(filtros, text="Data inicial:").grid(row=3,column=0,sticky="w",pady=3)
    data_ini=light_entry(filtros, textvariable=data_ini_var, width=14); data_ini.grid(row=3,column=1,sticky="ew",padx=6,pady=3); data_ini.bind("<KeyRelease>", lambda e:format_date_entry(e,data_ini))
    plain_label(filtros, text="Data final:").grid(row=4,column=0,sticky="w",pady=3)
    data_fim=light_entry(filtros, textvariable=data_fim_var, width=14); data_fim.grid(row=4,column=1,sticky="ew",padx=6,pady=3); data_fim.bind("<KeyRelease>", lambda e:format_date_entry(e,data_fim))
    med_lookup = {}
    user_lookup = {}
    default_user = "Todos" if acesso_total else f"{nusp} - meu usuário"
    med_var = tk.StringVar(master=filtros, value="Todos")
    user_var = tk.StringVar(master=filtros, value=default_user)
    plain_label(filtros, text="Medicamento:").grid(row=5, column=0, sticky="w", pady=3)
    med_combo = ttk.Combobox(filtros, textvariable=med_var, state="readonly", width=14)
    med_combo.grid(row=5, column=1, sticky="ew", padx=6, pady=3)
    plain_label(filtros, text="Usuário:").grid(row=6, column=0, sticky="w", pady=3)
    user_combo = ttk.Combobox(filtros, textvariable=user_var, width=14,
                              state="readonly" if acesso_total else "disabled")
    user_combo.grid(row=6, column=1, sticky="ew", padx=6, pady=3)
    total_var=tk.StringVar(value="")
    plain_label(filtros, textvariable=total_var, fg=COLORS["muted"]).grid(row=7,column=0,columnspan=2,sticky="w")
    # seleção de colunas
    cols_info=[("created_at","Horário"),("event_type","Evento"),("nusp","Usuário"),("patient_record","Matrícula"),("patient_name","Paciente"),("doctor","Médico"),("sector","Clínica"),("medicine_name","Medicamento"),("qrcode","Código"),("prescription_status","Status"),("details","Detalhes")]
    col_card=make_card(wrapper,padx=12,pady=10); col_card.pack(anchor="w",fill="x",pady=(0,8))
    plain_label(col_card, text="Colunas do relatório", font=('Arial', 14, 'bold')).grid(row=0,column=0,columnspan=3,sticky="w")
    col_vars={}
    default_cols={"created_at","event_type","nusp","patient_record","sector","medicine_name","qrcode","prescription_status"}
    for i,(key,label) in enumerate(cols_info):
        v=tk.BooleanVar(value=key in default_cols); col_vars[key]=v
        ttk.Checkbutton(col_card, text=label, variable=v).grid(row=1+i//3,column=i%3,sticky="w",padx=3)
    columns=("hora","evento","usuario","matricula","paciente","medico","clinica","med","codigo","status","det")
    tree=ttk.Treeview(wrapper,columns=columns,show="headings",height=12)
    headers=[("hora","Horário",120),("evento","Evento",110),("usuario","Usuário",80),("matricula","Matrícula",120),("paciente","Paciente",130),("medico","Médico",120),("clinica","Clínica",120),("med","Medicamento",130),("codigo","Código",120),("status","Status",100),("det","Detalhes",250)]
    for c,h,w in headers: tree.heading(c,text=h); tree.column(c,width=w)
    pack_table(tree, pady=6)
    def _date_to_iso(v):
        v=(v or "").strip()
        if not v: return None
        return normalize_expiration_date(v)
    def obter():
        return dict(patient_filter=matricula_var.get().strip() or None, medicine_id=med_lookup.get(med_var.get()), nusp_filter=(user_lookup.get(user_var.get()) if acesso_total else nusp), current_user=nusp, can_view_all=acesso_total, clinic_filter=(None if clinica_var.get()=="Todas" else clinica_var.get()), start_date=_date_to_iso(data_ini_var.get()), end_date=_date_to_iso(data_fim_var.get()), status_filter=(None if status_var.get()=="Todos" else status_var.get()))
    def carregar():
        tree.delete(*tree.get_children())
        try:
            kwargs=obter(); eventos=get_events(**kwargs)
            for ev in eventos:
                tree.insert("","end",values=(ev.get("created_at"),ev.get("event_type"),ev.get("nusp"),ev.get("patient_record") or "",ev.get("patient_name") or "",ev.get("doctor") or "",ev.get("sector") or "",ev.get("medicine_name") or "",ev.get("qrcode") or "",ev.get("prescription_status") or "",ev.get("details") or ""))
            total_var.set(f"{len(eventos)} evento(s) encontrado(s)")
        except Exception as erro:
            total_var.set(f"Filtro inválido: {erro}")
    filter_defaults = (
        (matricula_var, ""), (clinica_var, "Todas"), (status_var, "Todos"),
        (data_ini_var, ""), (data_fim_var, ""), (med_var, "Todos"), (user_var, default_user),
    )
    carregar_agora = _trace_auto_filter(filtros, [var for var, _ in filter_defaults], carregar)

    def limpar():
        for var, value in filter_defaults:
            var.set(value)

    def atualizar_pagina():
        nonlocal med_lookup, user_lookup
        med_lookup = {"Todos": None}
        for med in list_medicines():
            label = f"{med['id']} - {med['name']} {med.get('concentration') or ''}"
            med_lookup[label] = med["id"]
        user_lookup = {default_user: None if acesso_total else nusp}
        if acesso_total:
            for user in list_users():
                user_lookup[f"{user['nusp']} - {user['name']}"] = user["nusp"]
        med_combo.configure(values=tuple(med_lookup))
        user_combo.configure(values=tuple(user_lookup))
        for key, var in col_vars.items():
            var.set(key in default_cols)
        limpar()
        carregar_agora()
        tree.xview_moveto(0)
        tree.yview_moveto(0)

    def exportar_pdf(imprimir=False):
        campos = [chave for chave, variavel in col_vars.items() if variavel.get()]
        if not campos:
            messagebox.showwarning("Colunas", "Selecione ao menos uma coluna para o relatório.", parent=root)
            return
        try:
            filtros = obter()
        except ValueError as erro:
            messagebox.showerror("Filtro inválido", str(erro), parent=root)
            return

        def gerar(caminho):
            return export_events_pdf(caminho, **filtros, selected_fields=campos)

        processar_pdf(root, "golgi_relatorio_filtrado.pdf", gerar, imprimir=imprimir)

    btns = tk.Frame(wrapper, bg=COLORS["bg"])
    btns.pack(fill="x", pady=8)
    actions = [
        light_button(btns, text="Limpar filtros", command=limpar),
        light_button(btns, text="Salvar PDF", command=exportar_pdf, role="primary"),
    ]
    if sys.platform.startswith("linux"):
        actions.append(light_button(btns, text="Imprimir", command=lambda: exportar_pdf(imprimir=True)))
    if acesso_total:
        actions.append(light_button(btns, text="Gerar CSV completo", command=lambda: export_events_csv(
            os.path.join(tempfile.gettempdir(), f"golgi_relatorio_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"),
            **obter(),
        )))
    layout_buttons(btns, actions)
    add_fixed_footer(footer, [("Voltar ao menu", lambda: menu_tipo(root, nusp))])
    return atualizar_pagina
