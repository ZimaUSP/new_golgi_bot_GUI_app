import os
import sys
import tempfile
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from golgibot.dados.estoque import list_medicines, normalize_expiration_date
from golgibot.dados.eventos import get_events
from golgibot.dados.usuarios import has_full_access, list_users
from golgibot.exportacao import export_events_csv, export_events_pdf
from golgibot.ui.componentes import (
    _trace_auto_filter,
    add_fixed_footer,
    frame_base,
)
from golgibot.ui.documentos import processar_pdf
from golgibot.ui.tema import COLORS, make_card

CLINIC_OPTIONS = ["Clínica Médica", "Clínica Cirúrgica", "Pediatria", "Pronto-Socorro", "UTI"]
STATUS_OPTIONS = ["Todos", "PENDENTE", "PARCIAL", "DISPENSADA"]


def mostrar_relatorios(root, nusp):
    from golgibot.ui.usuarios import menu_tipo

    wrapper = frame_base(root, "Relatórios e rastreabilidade", nusp)
    acesso_total = has_full_access(nusp)
    tk.Label(wrapper, text=("Farmacêuticos podem ver todos os usuários." if acesso_total else "Usuários operacionais visualizam apenas suas próprias transações."), fg="#555").pack(anchor="w", pady=(0,8))
    filtros=make_card(wrapper, padx=12, pady=10); filtros.pack(anchor="w", fill="x", pady=(0,8))
    matricula_var=tk.StringVar(); clinica_var=tk.StringVar(value="Todas"); status_var=tk.StringVar(value="Todos")
    data_ini_var=tk.StringVar(); data_fim_var=tk.StringVar()
    tk.Label(filtros,text="Matrícula:",bg=COLORS["surface"]).grid(row=0,column=0,sticky="w",pady=3)
    tk.Entry(filtros,textvariable=matricula_var,width=22).grid(row=0,column=1,sticky="w",padx=6,pady=3)
    tk.Label(filtros,text="Clínica:",bg=COLORS["surface"]).grid(row=0,column=2,sticky="w",pady=3)
    ttk.Combobox(filtros,textvariable=clinica_var,values=["Todas"]+CLINIC_OPTIONS,state="readonly",width=24).grid(row=0,column=3,sticky="w",padx=6,pady=3)
    tk.Label(filtros,text="Status:",bg=COLORS["surface"]).grid(row=0,column=4,sticky="w",pady=3)
    ttk.Combobox(filtros,textvariable=status_var,values=STATUS_OPTIONS,state="readonly",width=16).grid(row=0,column=5,sticky="w",padx=6,pady=3)
    tk.Label(filtros,text="Data inicial:",bg=COLORS["surface"]).grid(row=1,column=0,sticky="w",pady=3)
    data_ini=tk.Entry(filtros,textvariable=data_ini_var,width=14); data_ini.grid(row=1,column=1,sticky="w",padx=6,pady=3); data_ini.bind("<KeyRelease>", lambda e:_format_date_entry(e,data_ini))
    tk.Label(filtros,text="Data final:",bg=COLORS["surface"]).grid(row=1,column=2,sticky="w",pady=3)
    data_fim=tk.Entry(filtros,textvariable=data_fim_var,width=14); data_fim.grid(row=1,column=3,sticky="w",padx=6,pady=3); data_fim.bind("<KeyRelease>", lambda e:_format_date_entry(e,data_fim))
    meds=list_medicines(); med_values=["Todos"]; med_lookup={"Todos":None}
    for med in meds:
        lab=f"{med['id']} - {med['name']} {med.get('concentration') or ''}"; med_values.append(lab); med_lookup[lab]=med["id"]
    med_var=tk.StringVar(value="Todos")
    tk.Label(filtros,text="Medicamento:",bg=COLORS["surface"]).grid(row=1,column=4,sticky="w",pady=3)
    ttk.Combobox(filtros,textvariable=med_var,values=med_values,state="readonly",width=34).grid(row=1,column=5,sticky="w",padx=6,pady=3)
    users=list_users(); user_values=["Todos"] if acesso_total else [f"{nusp} - meu usuário"]; user_lookup={"Todos":None, f"{nusp} - meu usuário":nusp}
    if acesso_total:
        for u in users:
            lab=f"{u['nusp']} - {u['name']}"; user_values.append(lab); user_lookup[lab]=u["nusp"]
    user_var=tk.StringVar(value=user_values[0])
    tk.Label(filtros,text="Usuário:",bg=COLORS["surface"]).grid(row=2,column=0,sticky="w",pady=3)
    ttk.Combobox(filtros,textvariable=user_var,values=user_values,state=("readonly" if acesso_total else "disabled"),width=30).grid(row=2,column=1,sticky="w",padx=6,pady=3)
    total_var=tk.StringVar(value="")
    tk.Label(filtros,textvariable=total_var,bg=COLORS["surface"],fg=COLORS["muted"]).grid(row=2,column=2,columnspan=4,sticky="w")
    # seleção de colunas
    cols_info=[("created_at","Horário"),("event_type","Evento"),("nusp","Usuário"),("patient_record","Matrícula"),("patient_name","Paciente"),("doctor","Médico"),("sector","Clínica"),("medicine_name","Medicamento"),("qrcode","Código"),("prescription_status","Status"),("details","Detalhes")]
    col_card=make_card(wrapper,padx=12,pady=10); col_card.pack(anchor="w",fill="x",pady=(0,8))
    tk.Label(col_card,text="Colunas do relatório",font=("Arial",14,"bold"),bg=COLORS["surface"]).grid(row=0,column=0,columnspan=6,sticky="w")
    col_vars={}
    default_cols={"created_at","event_type","nusp","patient_record","sector","medicine_name","qrcode","prescription_status"}
    for i,(key,label) in enumerate(cols_info):
        v=tk.BooleanVar(value=key in default_cols); col_vars[key]=v
        tk.Checkbutton(col_card,text=label,variable=v,bg=COLORS["surface"]).grid(row=1+i//6,column=i%6,sticky="w",padx=6)
    columns=("hora","evento","usuario","matricula","paciente","medico","clinica","med","codigo","status","det")
    tree=ttk.Treeview(wrapper,columns=columns,show="headings",height=12)
    headers=[("hora","Horário",120),("evento","Evento",110),("usuario","Usuário",80),("matricula","Matrícula",120),("paciente","Paciente",130),("medico","Médico",120),("clinica","Clínica",120),("med","Medicamento",130),("codigo","Código",120),("status","Status",100),("det","Detalhes",250)]
    for c,h,w in headers: tree.heading(c,text=h); tree.column(c,width=w)
    tree.pack(fill="both",expand=True,pady=6)
    def _date_to_iso(v):
        v=(v or "").strip()
        if not v: return None
        return normalize_expiration_date(v)
    def obter():
        return dict(patient_filter=matricula_var.get().strip() or None, medicine_id=med_lookup.get(med_var.get()), nusp_filter=(user_lookup.get(user_var.get()) if acesso_total else nusp), current_user=nusp, can_view_all=acesso_total, clinic_filter=(None if clinica_var.get()=="Todas" else clinica_var.get()), start_date=_date_to_iso(data_ini_var.get()), end_date=_date_to_iso(data_fim_var.get()), status_filter=(None if status_var.get()=="Todos" else status_var.get()))
    def carregar():
        for iid in tree.get_children(): tree.delete(iid)
        try:
            kwargs=obter(); eventos=get_events(**kwargs)
            for ev in eventos:
                tree.insert("","end",values=(ev.get("created_at"),ev.get("event_type"),ev.get("nusp"),ev.get("patient_record") or "",ev.get("patient_name") or "",ev.get("doctor") or "",ev.get("sector") or "",ev.get("medicine_name") or "",ev.get("qrcode") or "",ev.get("prescription_status") or "",ev.get("details") or ""))
            total_var.set(f"{len(eventos)} evento(s) encontrado(s)")
        except Exception as erro:
            total_var.set(f"Filtro inválido: {erro}")
    _trace_auto_filter([matricula_var, clinica_var, status_var, data_ini_var, data_fim_var, med_var, user_var], carregar)
    def limpar():
        matricula_var.set(""); clinica_var.set("Todas"); status_var.set("Todos"); data_ini_var.set(""); data_fim_var.set(""); med_var.set("Todos"); user_var.set(user_values[0]); carregar()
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
    btns.pack(anchor="w", pady=8)
    tk.Button(btns, text="Limpar filtros", command=limpar).pack(side="left", padx=(0, 8))
    tk.Button(btns, text="Salvar PDF", command=exportar_pdf).pack(side="left", padx=8)
    if sys.platform.startswith("linux"):
        tk.Button(btns, text="Imprimir", command=lambda: exportar_pdf(imprimir=True)).pack(side="left", padx=8)
    if acesso_total:
        tk.Button(btns,text="Gerar CSV completo",command=lambda: export_events_csv(os.path.join(tempfile.gettempdir(), f"golgi_relatorio_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"), **obter())).pack(side="left",padx=8)
    carregar()
    add_fixed_footer(wrapper, [("Voltar ao menu", lambda: menu_tipo(root, nusp))])


def _format_date_entry(event, entry):
    """Máscara simples dd/mm/aaaa: o usuário digita números e as barras aparecem."""
    raw = ''.join(ch for ch in entry.get() if ch.isdigit())[:8]
    parts = []
    if len(raw) >= 2:
        parts.append(raw[:2])
        if len(raw) >= 4:
            parts.append(raw[2:4])
            parts.append(raw[4:])
        else:
            parts.append(raw[2:])
    else:
        parts.append(raw)
    formatted = '/'.join([p for p in parts if p])
    if entry.get() != formatted:
        pos = len(formatted)
        entry.delete(0, tk.END)
        entry.insert(0, formatted)
        entry.icursor(pos)
