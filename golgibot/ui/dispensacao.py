import sys
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta

import customtkinter as ctk

from golgibot.dados.dispensacoes import (
    get_item_dispensed_count,
    list_active_dispensations_for_prescription,
    reverse_dispensation,
    save_dispensation,
)
from golgibot.dados.estoque import get_stock_unit_by_qrcode
from golgibot.dados.prescricoes import get_prescription_items, get_prescriptions, shift_label
from golgibot.exportacao import export_dispensation_report_pdf, export_hu_receipt_pdf
from golgibot.comunicacao.serial import _enviar_coordenadas_lote
from golgibot.ui.componentes import (
    action_button, form_entry, light_button, light_entry,
    _trace_auto_filter,
    add_fixed_footer, layout_buttons,
    frame_base, track_changes, page_transition,
    session_page,
)
from golgibot.ui.documentos import processar_pdf
from golgibot.ui.relatorios import CLINIC_OPTIONS, STATUS_OPTIONS
from golgibot.ui.tema import COLORS, info_banner, make_card, plain_label


def _prescricao_datetime(p):
    """Converte data + horário programado em datetime para filtrar próximas 24h."""
    data = p.get("date_stamp") or datetime.now().date().isoformat()
    hora = p.get("programmed_time") or p.get("time_stamp") or "00:00"
    try:
        return datetime.strptime(f"{data} {hora}", "%Y-%m-%d %H:%M")
    except Exception:
        return datetime.now()


def buscar_dispensacoes_pendentes(shift=None, proximas_24h=True):
    # Para permitir estorno, a tela mostra prescrições pendentes, parciais e
    # dispensadas dentro de uma janela móvel de 24h antes e 24h depois do momento
    # atual. Prescrições fora desse intervalo deixam de aparecer para reduzir ruído.
    rows_all = list(get_prescriptions())
    rows = list(rows_all)

    if proximas_24h:
        agora = datetime.now()
        inicio = agora - timedelta(hours=24)
        fim = agora + timedelta(hours=24)
        filtradas = []
        for p in rows_all:
            dt = _prescricao_datetime(p)
            if inicio <= dt <= fim:
                filtradas.append(p)
        rows = filtradas

        # Proteção para demonstração: se alguma prescrição foi criada com data/horário
        # fora da janela por erro de teste, ainda mostramos as prescrições existentes.
        if not rows and rows_all:
            rows = rows_all

    if shift:
        rows = [p for p in rows if str(p.get("shift") or "").upper() == shift]
    rows.sort(key=_prescricao_datetime)
    return rows


@session_page(section="prescriptions")
def mostrar_prescricoes(root, nusp, full_access):
    from golgibot.ui.usuarios import menu_tipo

    titulo = tk.StringVar(master=root)
    wrapper, footer = frame_base(root, titulo, nusp, full_access=full_access)
    info_banner(wrapper, "Use os filtros para localizar prescrições por matrícula, clínica e status. Os filtros atualizam a lista automaticamente.").pack(fill="x", pady=(0, 10))

    turno_frame = tk.Frame(wrapper, bg=COLORS["bg"])
    turno_frame.pack(fill="x", pady=(0, 8))
    turnos = [("Manhã", "MANHA"), ("Tarde", "TARDE"), ("Noite", "NOITE"), ("Todos os turnos", None)]
    layout_buttons(turno_frame, [
        light_button(turno_frame, texto, lambda turno=turno: mostrar_prescricoes(root, nusp, turno))
        for texto, turno in turnos
    ])

    filtro_card = make_card(wrapper, padx=14, pady=12)
    filtro_card.pack(anchor="w", fill="x", pady=(0, 10))
    plain_label(filtro_card, text="Filtros automáticos", font=('Arial', 14, 'bold'), fg=COLORS["text"]).grid(row=0, column=0, columnspan=8, sticky="w", pady=(0, 6))

    matricula_var = tk.StringVar()
    medico_var = tk.StringVar()
    clinica_var = tk.StringVar(value="Todas")
    status_var = tk.StringVar(value="Todos")
    ordenar_var = tk.StringVar(value="Turno")

    filtro_card.columnconfigure(1, weight=1)
    fields = [
        ("Matrícula", light_entry(filtro_card, textvariable=matricula_var, width=17)),
        ("Médico", light_entry(filtro_card, textvariable=medico_var, width=17)),
        ("Clínica", ttk.Combobox(filtro_card, textvariable=clinica_var, values=["Todas"] + CLINIC_OPTIONS,
                                 state="readonly", width=14)),
        ("Status", ttk.Combobox(filtro_card, textvariable=status_var, values=STATUS_OPTIONS,
                                state="readonly", width=14)),
        ("Ordenar por", ttk.Combobox(filtro_card, textvariable=ordenar_var,
                                     values=["Turno", "Matrícula", "Clínica", "Status"],
                                     state="readonly", width=14)),
    ]
    for row, (label, field) in enumerate(fields, start=1):
        plain_label(filtro_card, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8))
        field.grid(row=row, column=1, sticky="ew", pady=3)
    total_var = tk.StringVar(value="")
    plain_label(filtro_card, textvariable=total_var, fg=COLORS["muted"]).grid(
        row=6, column=0, columnspan=2, sticky="w"
    )

    list_frame = tk.Frame(wrapper, bg=COLORS["bg"])
    list_frame.pack(anchor="w", fill="both", expand=True)
    base_rows = []

    def render_lista():
        for child in list_frame.winfo_children():
            child.destroy()
        rows = _filtrar_ordenar_prescricoes_v17(base_rows, matricula_var.get(), medico_var.get(), clinica_var.get(), status_var.get(), ordenar_var.get())
        total_var.set(f"{len(rows)} prescrição(ões) encontrada(s)")
        if not rows:
            plain_label(list_frame, text="Nenhuma prescrição encontrada para os filtros atuais.").pack(anchor="w")
            return
        for prescricao in rows:
            status = _get_prescription_status(prescricao)
            rec = " | contínua" if prescricao.get('recurrence_interval_hours') else ""
            texto = (
                f"Matrícula: {prescricao.get('patient_record') or '-'}\nClínica: {prescricao.get('sector') or '-'} "
                f"\nTurno: {shift_label(prescricao.get('shift'))} | Status: {status}{rec}"
            )
            style = {"DISPENSADA": "Dispensada.Prescription.TButton",
                     "PARCIAL": "Parcial.Prescription.TButton"}.get(status, "Prescription.TButton")
            light_button(
                list_frame, text=texto, style=style,
                command=lambda p=prescricao: mostrar_dispensacao(root, nusp, p),
            ).pack(fill="x", pady=4)

    def limpar_filtros():
        matricula_var.set("")
        medico_var.set("")
        clinica_var.set("Todas")
        status_var.set("Todos")
        ordenar_var.set("Turno")
    light_button(filtro_card, text="Limpar filtros", command=limpar_filtros).grid(row=7, column=0, columnspan=2, sticky="w", pady=3)
    render_agora = _trace_auto_filter(list_frame, [matricula_var, medico_var, clinica_var, status_var, ordenar_var], render_lista)

    def atualizar_pagina(filtro_turno=None):
        nonlocal base_rows
        base_rows = buscar_dispensacoes_pendentes(filtro_turno)
        titulo.set("Prescrições - 24h antes/depois" if not filtro_turno else f"Prescrições - {shift_label(filtro_turno)}")
        limpar_filtros()
        render_agora()

    add_fixed_footer(footer, [("Voltar ao menu", lambda: menu_tipo(root, nusp))])
    return atualizar_pagina


@page_transition(section="prescriptions")
def mostrar_dispensacao(root, nusp, prescricao):
    from golgibot.ui.usuarios import menu_tipo

    wrapper, footer = frame_base(root, "Dispensação - prescrição", nusp)
    ctk.CTkLabel(wrapper, text=f"Matrícula: {prescricao.get('patient_record') or '-'} | Paciente: {prescricao.get('patient_name') or '-'} | Clínica: {prescricao.get('sector') or '-'}\n"
        f"Turno: {shift_label(prescricao.get('shift'))} | Status: {prescricao.get('status') or 'PENDENTE'}", font=('Arial', 15, 'bold'), justify="left", wraplength=390).pack(anchor="w", pady=6)
    ctk.CTkLabel(wrapper, text="Selecione os itens ou use Dispensar todos.", text_color=COLORS["muted"]).pack(anchor="w", pady=(0, 8))

    items = get_prescription_items(prescricao["id"])
    selected_vars = {}
    list_frame = make_card(wrapper, padx=12, pady=10)
    list_frame.pack(fill="x", expand=False, pady=(0, 10))
    for item in items:
        dispensed_count = get_item_dispensed_count(item["id"])
        quantity = int(item.get("quantity") or 1)
        remaining = max(quantity - dispensed_count, 0)
        var = tk.BooleanVar(value=remaining > 0)
        selected_vars[item["id"]] = (var, item)
        row = tk.Frame(list_frame, bg=COLORS["surface"], pady=3)
        row.pack(fill="x", anchor="w")
        cb = ttk.Checkbutton(row, variable=var, state="normal" if remaining > 0 else "disabled")
        cb.pack(side="left")
        label = f"{item['name']} {item.get('concentration') or ''} | qtd: {quantity} | dispensado: {dispensed_count}/{quantity} | posição: {item.get('position_label') or '-'} | status: {item.get('status')}"
        ctk.CTkLabel(row, text=label, anchor="w", justify="left", wraplength=350).pack(side="left", fill="x", expand=True)

    action_frame = tk.Frame(wrapper, bg=COLORS["bg"])
    action_frame.pack(fill="x", pady=10)
    def selected_items(all_items=False):
        result=[]
        for _iid,(var,it) in selected_vars.items():
            if all_items or var.get():
                if max(int(it.get("quantity") or 1) - get_item_dispensed_count(it["id"]), 0) > 0:
                    result.append(it)
        return result
    layout_buttons(action_frame, [
        action_button(action_frame, text="Dispensar todos", command=lambda: dispensar_itens_lote(root, nusp, prescricao, selected_items(True)), role="primary"),
        action_button(action_frame, text="Dispensar apenas selecionados", command=lambda: dispensar_itens_lote(root, nusp, prescricao, selected_items(False))),
        action_button(action_frame, text="Relatórios da dispensação", command=lambda: gerar_relatorio_dispensacao(root, nusp, prescricao)),
        action_button(action_frame, text="Estornar medicamento", command=lambda: mostrar_estorno(root, nusp, prescricao), role="destructive"),
    ])
    add_fixed_footer(footer, [("Voltar para prescrições", lambda: mostrar_prescricoes(root, nusp)), ("Voltar ao menu", lambda: menu_tipo(root, nusp))])


def gerar_relatorio_dispensacao(root, nusp, prescricao):
    janela = ctk.CTkToplevel(root)
    janela.title("Relatórios da dispensação")
    janela.transient(root)
    janela.grab_set()

    pid = prescricao["id"]
    modelos = {
        "Recibo institucional HU": (
            f"golgi_recibo_hu_{pid}.pdf",
            lambda caminho: export_hu_receipt_pdf(caminho, pid),
        ),
        "Relatório de dispensação (padrão Golgi)": (
            f"golgi_relatorio_dispensacao_{pid}.pdf",
            lambda caminho: export_dispensation_report_pdf(caminho, pid, nusp),
        ),
    }
    modelo = tk.StringVar(master=janela, value=next(iter(modelos)))
    ttk.Label(janela, text="Modelo do PDF").pack(padx=24, pady=(18, 6))
    ttk.Combobox(janela, textvariable=modelo, values=list(modelos), state="readonly", width=46).pack(padx=24)

    def executar(imprimir=False):
        nome, gerar = modelos[modelo.get()]
        processar_pdf(janela, nome, gerar, imprimir=imprimir)

    botoes = tk.Frame(janela, bg=COLORS["bg"])
    botoes.pack(padx=24, pady=18)
    action_button(botoes, text="Salvar PDF", command=executar, role="primary").pack(side="left", padx=4)
    if sys.platform.startswith("linux"):
        action_button(botoes, text="Imprimir", command=lambda: executar(imprimir=True)).pack(side="left", padx=4)
    action_button(botoes, text="Fechar", command=janela.destroy).pack(side="left", padx=4)


@page_transition(section="prescriptions")
def mostrar_estorno(root, nusp, prescricao):
    wrapper, footer = frame_base(root, "Estorno de medicamentos dispensados", nusp)
    ctk.CTkLabel(wrapper, text="Use quando a prescrição for cancelada ou houver necessidade de devolver uma unidade ao estoque. Observação é opcional, mas recomendada.", wraplength=360, text_color="#555").pack(anchor="w", pady=(0, 10))
    rows = list_active_dispensations_for_prescription(prescricao["id"])
    if not rows:
        ctk.CTkLabel(wrapper, text="Ainda não há unidades ativas dispensadas nesta prescrição.").pack(anchor="w", pady=8)
        add_fixed_footer(footer, [("Voltar para prescrição", lambda: mostrar_dispensacao(root, nusp, prescricao))])
        return
    selected = tk.StringVar(value=str(rows[0]["id"]))
    for d in rows:
        text = f"ID {d['id']} | {d.get('medicine_name')} {d.get('concentration') or ''} | código de barras: {d.get('qrcode') or d.get('medicine_qrcode')} | dispensado em {d.get('time_stamp')}"
        tk.Radiobutton(wrapper, text=text, variable=selected, value=str(d["id"]), anchor="w", justify="left", wraplength=370).pack(anchor="w", pady=3)
    ctk.CTkLabel(wrapper, text="Observação do estorno (opcional):").pack(anchor="w", pady=(12, 2))
    obs = ctk.CTkTextbox(wrapper, width=1, height=96)
    obs.pack(fill="x")
    mark_saved = track_changes(footer, selected.get, lambda: obs.get("1.0", "end"))
    def confirmar():
        try:
            reverse_dispensation(int(selected.get()), nusp, obs.get("1.0", "end").strip())
            mark_saved()
            messagebox.showinfo("Estorno registrado", "A unidade voltou ao estoque e o evento ficou registrado para rastreabilidade.")
            mostrar_dispensacao(root, nusp, prescricao)
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível estornar.\n{erro}")
    action_button(wrapper, text="Confirmar estorno", command=confirmar, role="destructive").pack(anchor="w", pady=10)
    add_fixed_footer(footer, [("Voltar para prescrição", lambda: mostrar_dispensacao(root, nusp, prescricao))])


def _get_prescription_status(p):
    return str(p.get("status") or "PENDENTE").upper()


def _filtrar_ordenar_prescricoes_v17(rows, matricula=None, medico=None, clinica=None, status=None, ordenar_por="Turno"):
    def contains(value, term):
        if not term:
            return True
        return term.lower() in str(value or "").lower()
    matricula = (matricula or "").strip()
    medico = (medico or "").strip()
    clinica = (clinica or "").strip()
    status = (status or "Todos").strip().upper()
    filtradas = []
    for p in rows:
        if not contains(p.get("patient_record"), matricula):
            continue
        if not contains(p.get("doctor"), medico):
            continue
        if clinica and clinica != "Todas" and str(p.get("sector") or "") != clinica:
            continue
        if status and status != "TODOS" and _get_prescription_status(p) != status:
            continue
        filtradas.append(p)
    if ordenar_por == "Matrícula":
        filtradas.sort(key=lambda p: (str(p.get("patient_record") or ""), _prescricao_datetime(p)))
    elif ordenar_por == "Clínica":
        filtradas.sort(key=lambda p: (str(p.get("sector") or ""), str(p.get("shift") or ""), _prescricao_datetime(p)))
    elif ordenar_por == "Status":
        filtradas.sort(key=lambda p: (_get_prescription_status(p), _prescricao_datetime(p)))
    else:
        order = {"MANHA": 0, "TARDE": 1, "NOITE": 2}
        filtradas.sort(key=lambda p: (order.get(str(p.get("shift") or ""), 9), _prescricao_datetime(p)))
    return filtradas


@page_transition(section="prescriptions")
def dispensar_itens_lote(root, nusp, prescricao, items):
    from golgibot.ui.usuarios import menu_tipo

    if not items:
        messagebox.showwarning("Nenhum item", "Selecione ao menos um item pendente para dispensar.")
        return

    ok, erros, enviados = _enviar_coordenadas_lote(items)
    if not ok:
        erro_txt = "\n".join(erros[:6])
        if enviados:
            erro_txt += f"\n{len(enviados)} coleta(s) já confirmada(s) pelo equipamento."
        continuar = messagebox.askyesno(
            "Falha ao enviar ao robô",
            f"Não foi possível enviar as coordenadas à ESP32:\n\n{erro_txt}\n\n"
            "Se faltou resposta, uma coleta pode ter ocorrido sem confirmação. "
            "Confira as unidades antes de tentar novamente.\n\n"
            "Deseja continuar para a baixa no banco sem enviar novos comandos ao robô?",
        )
        if not continuar:
            return
    wrapper, footer = frame_base(root, "Bipagem consolidada da dispensação", nusp)
    info_banner(wrapper, "Bipe todos os medicamentos listados. A baixa só será registrada ao clicar em Confirmar baixa.").pack(fill="x", pady=(0, 10))
    ctk.CTkLabel(wrapper, text=f"Matrícula: {prescricao.get('patient_record') or '-'} | Clínica: {prescricao.get('sector') or '-'} | Turno: {shift_label(prescricao.get('shift'))}", font=('Arial', 15, 'bold')).pack(anchor="w", pady=6)
    entries = []
    frame = make_card(wrapper, padx=12, pady=10)
    frame.pack(fill="x")
    for item in items:
        quantity = int(item.get("quantity") or 1)
        already = get_item_dispensed_count(item["id"])
        for unit in range(already + 1, quantity + 1):
            ctk.CTkLabel(frame, text=f"{item['name']} {item.get('concentration') or ''} — unidade {unit}/{quantity}",
                         anchor="w", justify="left", wraplength=370).pack(fill="x")
            entry = form_entry(frame)
            entry.pack(fill="x", pady=(0, 6))
            entries.append((item, entry))

    def next_barcode(current, following):
        if current.get().strip():
            following.focus_set()
        return "break"

    for (_, entry), (_, following) in zip(entries, entries[1:]):
        entry.bind("<Return>", lambda event, current=entry, target=following: next_barcode(current, target))
    if entries:
        entries[-1][1].bind("<Return>", lambda event: "break")
        footer.master.initial_focus = entries[0][1]

    pending = bool(entries or enviados)
    footer.master.has_unsaved = lambda: pending
    footer.master.leave_message = (
        "A dispensação está em andamento. As leituras da tela serão descartadas e as baixas já registradas serão mantidas. "
        "Verifique as unidades no equipamento antes de iniciar outra dispensação. Deseja sair?"
    )
    status_var=tk.StringVar(value="")
    ctk.CTkLabel(wrapper, textvariable=status_var, wraplength=360, justify="left", text_color=COLORS["danger"]).pack(anchor="w", pady=8)

    def validar_codigos():
        seen=set(); errors=[]
        for item,e in entries:
            qr=e.get().strip()
            if not qr:
                errors.append("Há campos de código de barras em branco."); continue
            if qr in seen:
                errors.append(f"Código repetido: {qr}"); continue
            seen.add(qr)
            su=get_stock_unit_by_qrcode(qr)
            if not su:
                errors.append(f"{qr}: código não encontrado no estoque."); continue
            if int(su.get("medicine_id")) != int(item.get("medicine_id")):
                errors.append(f"{qr}: pertence a {su.get('medicine_name')}, mas era esperado {item.get('name')}."); continue
            if su.get("status") != "EM_ESTOQUE":
                errors.append(f"{qr}: status atual {su.get('status')}; não pode ser dispensado."); continue
            exp=su.get("expiration")
            if exp:
                try:
                    if datetime.strptime(str(exp), "%Y-%m-%d").date() < datetime.now().date():
                        errors.append(f"{qr}: unidade vencida em {exp}.")
                except Exception:
                    errors.append(f"{qr}: validade inválida ({exp}).")
        return errors

    def confirmar():
        nonlocal pending
        errors = validar_codigos()
        if errors:
            status_var.set("Não foi possível confirmar. Verifique na máquina e use 'Dispensar novamente'.\n" + "\n".join(errors[:8]))
            return

        try:
            for item, e in entries:
                save_dispensation(nusp, prescricao["id"], item["id"], e.get().strip())
            pending = False
            messagebox.showinfo("Baixa registrada", f"{len(entries)} unidade(s) dispensada(s) com rastreabilidade.")
            mostrar_dispensacao(root, nusp, prescricao)
        except Exception as erro:
            status_var.set(f"Erro ao salvar: {erro}\nVerifique o equipamento e clique em Dispensar novamente.")

    def limpar_para_tentar():
        for _item,e in entries:
            e.delete(0, tk.END)
        status_var.set("Campos limpos. Verifique fisicamente o estoque antes de bipar novamente.")
        if entries:
            entries[0][1].focus_set()

    btns = tk.Frame(wrapper, bg=COLORS["bg"])
    btns.pack(fill="x", pady=12)
    confirm_button = action_button(btns, text="Confirmar baixa", command=confirmar, role="primary")
    if not entries:
        confirm_button.configure(state="disabled")
    layout_buttons(btns, [
        confirm_button,
        action_button(btns, text="Dispensar novamente", command=limpar_para_tentar),
        action_button(btns, text="Pausar para emergência", command=lambda: mostrar_prescricoes(root, nusp)),
    ])
    add_fixed_footer(footer, [("Voltar para prescrição", lambda: mostrar_dispensacao(root, nusp, prescricao)), ("Voltar ao menu", lambda: menu_tipo(root, nusp))])
