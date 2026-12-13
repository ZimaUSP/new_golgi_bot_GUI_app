import sys
import tkinter as tk
from tkinter import font as tkfont, ttk, messagebox
from datetime import datetime, timedelta

import customtkinter as ctk

from golgibot.dados.dispensacoes import (
    get_item_dispensed_count,
    list_active_dispensations_for_prescription,
    reverse_dispensation,
    save_dispensation,
)
from golgibot.dados.estoque import get_stock_unit_by_qrcode
from golgibot.dados.prescricoes import get_prescription_by_id, get_prescription_items, get_prescriptions, shift_label
from golgibot.exportacao import export_dispensation_report_pdf, export_hu_receipt_pdf
from golgibot.comunicacao.serial import _enviar_coordenadas_lote
from golgibot.ui.coleta import aguardar_coleta
from golgibot.ui.componentes import (
    bind_page_scroll, reveal_widget, scrollable_content,
    _trace_auto_filter,
    activate_modal, add_fixed_footer, layout_buttons,
    frame_base, track_changes, page_transition,
    session_page,
)
from golgibot.ui.documentos import processar_pdf
from golgibot.ui.relatorios import CLINIC_OPTIONS, STATUS_OPTIONS
from golgibot.ui.tabela import DataTable, TableColumn
from golgibot.ui.tema import COLORS, SPACING, configure_window, ctk_font, tk_font
from golgibot.ui.widgets import (
    AlertBanner, Card, CardGrid, DangerButton, EmptyState, FormField, PrimaryButton, SecondaryButton,
    SectionHeader, SegmentedSelector, SelectField, StatusLabel, StepIndicator,
)

_TURNOS = {"Todos": None, "Manhã": "MANHA", "Tarde": "TARDE", "Noite": "NOITE"}
_ETAPAS_DISPENSACAO = ("Seleção", "Coleta", "Bipagem", "Baixa")
_STATUS_LABELS = {"PENDENTE": "Pendente", "PARCIAL": "Parcial", "DISPENSADA": "Dispensada",
                  "DISPENSADO": "Dispensado"}
_STATUS_KINDS = {"PENDENTE": "warning", "PARCIAL": "warning", "DISPENSADA": "success", "DISPENSADO": "success"}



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


def _horario_programado(prescricao):
    day = prescricao.get("date_stamp")
    time = prescricao.get("programmed_time") or prescricao.get("time_stamp")
    if day:
        try:
            day = datetime.strptime(day, "%Y-%m-%d").strftime("%d/%m/%Y")
        except ValueError:
            pass
    return " ".join(part for part in (day, time) if part) or "—"


@session_page(section="prescriptions")
def mostrar_prescricoes(root, nusp, full_access):
    wrapper, footer = frame_base(root, "Prescrições", nusp, full_access=full_access, horizontal=False)
    filters = Card(wrapper)
    filters.pack(fill="x", pady=(0, SPACING["md"]))
    SectionHeader(filters.body, "Filtros").pack(fill="x", pady=(0, SPACING["sm"]))

    turno = tk.StringVar(master=filters, value="Todos")
    selector = SegmentedSelector(filters.body, _TURNOS, variable=turno)
    selector.pack(fill="x", pady=(0, SPACING["sm"]))
    grid = CardGrid(filters.body, min_width=SPACING["xl"] * 5, max_columns=3)
    grid.pack(fill="x")
    matricula_var = tk.StringVar(master=grid)
    medico_var = tk.StringVar(master=grid)
    clinica_var = tk.StringVar(master=grid, value="Todas")
    status_var = tk.StringVar(master=grid, value="Todos")
    ordenar_var = tk.StringVar(master=grid, value="Turno")
    for field in (
        FormField(grid, "Matrícula", textvariable=matricula_var, width=1),
        FormField(grid, "Médico", textvariable=medico_var, width=1),
        SelectField(grid, "Clínica", ["Todas", *CLINIC_OPTIONS], textvariable=clinica_var),
        SelectField(grid, "Status", STATUS_OPTIONS, textvariable=status_var),
        SelectField(grid, "Ordenar por", ["Turno", "Matrícula", "Clínica", "Status"], textvariable=ordenar_var),
    ):
        grid.add(field)
    SecondaryButton(filters.body, "Limpar filtros", lambda: limpar_filtros()).pack(anchor="e")

    results = Card(wrapper)
    results.pack(fill="x")
    SectionHeader(results.body, "Resultados", "Consulta padrão · 24 h antes e depois do horário atual.").pack(fill="x")
    total_var = tk.StringVar(master=results)
    ctk.CTkLabel(results.body, textvariable=total_var, font=ctk_font(results, "body"),
                 text_color=COLORS["text_secondary"], anchor="w").pack(fill="x")
    columns = (
        TableColumn("matricula", "Matrícula", width=SPACING["xl"] * 5, stretch=False),
        TableColumn("clinica", "Clínica", width=SPACING["xl"] * 5),
        TableColumn("turno", "Turno", width=SPACING["xl"] * 5, stretch=False),
        TableColumn("horario", "Programada para", width=SPACING["xl"] * 5, stretch=False),
        TableColumn("status", "Status", width=SPACING["xl"] * 4, stretch=False),
        TableColumn("continua", "Contínua", width=SPACING["xl"] * 3, stretch=False),
    )
    visible_rows = {}
    base_rows = []
    applied_filters = None

    def abrir(row_id):
        render_agora()
        if row_id in visible_rows:
            mostrar_dispensacao(root, nusp, visible_rows[row_id])

    def atualizar_acao(selection):
        open_button.configure(state="normal" if selection else "disabled")

    table = DataTable(results.body, columns, on_select=atualizar_acao, on_activate=abrir, autohide_scrollbars=True)
    for column in columns:
        table.tree.column(column.key, minwidth=column.width)
    font = tkfont.Font(root=root, font=ttk.Style(root).lookup("Treeview", "font"))

    def abrir_selecionada():
        selection = table.tree.selection()
        if selection:
            abrir(selection[0])

    open_button = PrimaryButton(results.body, "Abrir prescrição selecionada", abrir_selecionada, state="disabled")
    empty = EmptyState(results.body, "Nenhuma prescrição encontrada", "Ajuste os filtros para ampliar a busca.")

    def render_lista():
        nonlocal applied_filters, visible_rows
        shift = _TURNOS[turno.get()]
        fields = (matricula_var.get(), medico_var.get(), clinica_var.get(), status_var.get(), ordenar_var.get())
        filters = (shift, *fields)
        if filters == applied_filters:
            return
        filtered_by_shift = (p for p in base_rows if not shift or str(p.get("shift") or "").upper() == shift)
        rows = _filtrar_ordenar_prescricoes_v17(filtered_by_shift, *fields)
        visible_rows = {str(p["id"]): p for p in rows}
        size = len(rows)
        total_var.set(f"{size} prescrição encontrada" if size == 1 else f"{size} prescrições encontradas")
        values = {
            key: (
                p.get("patient_record") or "—", p.get("sector") or "—", shift_label(p.get("shift")),
                _horario_programado(p), _STATUS_LABELS.get(_get_prescription_status(p), _get_prescription_status(p)),
                "Sim" if p.get("recurrence_interval_hours") else "Não",
            )
            for key, p in visible_rows.items()
        }
        record_width = max((font.measure(str(row[0])) + SPACING["md"] for row in values.values()), default=0)
        width = max(columns[0].width, record_width)
        table.tree.column("matricula", width=width, minwidth=width)
        table.tree.configure(height=min(8, max(1, size)))
        table.set_rows(values)
        applied_filters = filters
        atualizar_acao(table.tree.selection())
        if size:
            empty.pack_forget()
            table.pack(fill="x", pady=(SPACING["sm"], 0))
            open_button.pack(anchor="e", pady=(SPACING["sm"], 0))
        else:
            table.pack_forget()
            open_button.pack_forget()
            empty.pack(fill="x", pady=SPACING["sm"])

    def reset_fields(filtro_turno=None):
        matricula_var.set("")
        medico_var.set("")
        clinica_var.set("Todas")
        status_var.set("Todos")
        ordenar_var.set("Turno")
        selector.select(next((label for label, value in _TURNOS.items() if value == filtro_turno), "Todos"))

    def limpar_filtros():
        reset_fields()
        render_agora()

    render_agora = _trace_auto_filter(
        table, (turno, matricula_var, medico_var, clinica_var, status_var, ordenar_var),
        render_lista, debounce_ms=140,
    )

    def atualizar_pagina(filtro_turno=None):
        nonlocal applied_filters, base_rows
        base_rows = buscar_dispensacoes_pendentes()
        applied_filters = None
        reset_fields(filtro_turno)
        render_agora()

    return atualizar_pagina


def _dados_prescricao(parent, prescricao):
    grid = CardGrid(parent, min_width=SPACING["xxl"] * 7, max_columns=2)
    grid.pack(fill="x", pady=(0, SPACING["sm"]))
    identification = Card(grid)
    SectionHeader(
        identification.body, "Paciente e prescrição",
        f"Paciente · {prescricao.get('patient_name') or '—'}\n"
        f"Matrícula · {prescricao.get('patient_record') or '—'}\n"
        f"Prescrição nº {prescricao['id']}",
    ).pack(fill="x")
    grid.add(identification)
    administrative = Card(grid)
    SectionHeader(
        administrative.body, "Informações administrativas",
        f"Clínica · {prescricao.get('sector') or '—'}\n"
        f"Médico · {prescricao.get('doctor') or '—'}\n"
        f"Leito · {prescricao.get('bed') or '—'}\n"
        f"Programada para · {_horario_programado(prescricao)} · {shift_label(prescricao.get('shift'))}",
    ).pack(fill="x")
    if prescricao.get("recurrence_interval_hours"):
        StatusLabel(administrative.body, f"Contínua a cada {prescricao['recurrence_interval_hours']} h",
                    kind="info").pack(anchor="w", pady=(SPACING["xs"], 0))
    grid.add(administrative)


@page_transition(section="prescriptions")
def mostrar_dispensacao(root, nusp, prescricao):
    wrapper, footer = frame_base(root, "Detalhes da prescrição", nusp, horizontal=False)
    details = get_prescription_by_id(prescricao["id"]) or prescricao
    _dados_prescricao(wrapper, details)

    status = _get_prescription_status(details)
    SectionHeader(wrapper, "Estado da operação").pack(fill="x")
    StatusLabel(wrapper, _STATUS_LABELS.get(status, status),
                kind=_STATUS_KINDS.get(status, "neutral")).pack(anchor="w", pady=(0, SPACING["sm"]))
    progress = StepIndicator(wrapper, _ETAPAS_DISPENSACAO)
    progress.pack(fill="x", pady=(0, SPACING["md"]))

    items = get_prescription_items(prescricao["id"])
    selected_vars = {}
    list_frame = Card(wrapper)
    list_frame.pack(fill="x", pady=(0, SPACING["md"]))
    SectionHeader(list_frame.body, "Medicamentos prescritos", "Selecione os itens ou use Dispensar todos.").pack(fill="x")
    if not items:
        EmptyState(list_frame.body, "Nenhum medicamento prescrito").pack(fill="x")

    for item in items:
        dispensed_count = get_item_dispensed_count(item["id"])
        quantity = int(item.get("quantity") or 1)
        remaining = max(quantity - dispensed_count, 0)
        var = tk.BooleanVar(master=list_frame, value=remaining > 0)
        selected_vars[item["id"]] = (var, item)
        row = ctk.CTkFrame(list_frame.body, fg_color=COLORS["background"])
        row.pack(fill="x", pady=(SPACING["sm"], 0))
        cb = ttk.Checkbutton(row, variable=var, state="normal" if remaining > 0 else "disabled")
        cb.pack(side="left", padx=SPACING["sm"])
        cb.bind("<FocusIn>", lambda event: reveal_widget(event.widget), add="+")
        header = " ".join(filter(None, (item.get("name"), item.get("concentration"))))
        item_status = str(item.get("status") or "PENDENTE").upper()
        description = (
            f"Quantidade · {quantity}  |  Dispensado · {dispensed_count}/{quantity}\n"
            f"Posição · {item.get('position_label') or '—'}  |  Status · {_STATUS_LABELS.get(item_status, item_status)}"
        )
        if item.get("dose_text"):
            description += f"\nDose · {item['dose_text']}"
        if item.get("observations"):
            description += f"\nObservações · {item['observations']}"
        SectionHeader(row, header, description).pack(side="left", fill="x", expand=True,
                                                                   pady=(0, SPACING["xs"]))

    def selected_items(all_items=False):
        return [
            item for var, item in selected_vars.values()
            if (all_items or var.get()) and int(item.get("quantity") or 1) > get_item_dispensed_count(item["id"])
        ]

    def dispense(all_items=False):
        try:
            dispensar_itens_lote(root, nusp, prescricao, selected_items(all_items), progress=progress)
        finally:
            if progress.winfo_exists():
                progress.set_step(0)

    SectionHeader(wrapper, "Ações disponíveis").pack(fill="x")
    actions = tk.Frame(wrapper, bg=COLORS["background"])
    actions.pack(fill="x", pady=(SPACING["xs"], 0))
    layout_buttons(actions, [
        PrimaryButton(actions, "Dispensar todos", lambda: dispense(True)),
        SecondaryButton(actions, "Dispensar apenas selecionados", dispense),
        SecondaryButton(actions, "Relatórios da dispensação", lambda: gerar_relatorio_dispensacao(root, nusp, prescricao)),
        DangerButton(actions, "Estornar medicamento", lambda: mostrar_estorno(root, nusp, prescricao)),
    ])
    add_fixed_footer(footer, [("Voltar para prescrições", lambda: mostrar_prescricoes(root, nusp))])


def gerar_relatorio_dispensacao(root, nusp, prescricao):
    janela = ctk.CTkToplevel(root)
    janela.title("Relatórios da dispensação")
    janela.transient(root)
    configure_window(janela, preferred=(510, 330), minimum=(340, 240))
    bind_page_scroll(janela)
    body = Card(scrollable_content(janela))
    body.pack(fill="x")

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
    SelectField(body.body, "Modelo do PDF", modelos, textvariable=modelo).pack(fill="x")

    def executar(imprimir=False):
        nome, gerar = modelos[modelo.get()]
        processar_pdf(janela, nome, gerar, imprimir=imprimir)

    botoes = tk.Frame(body.body, bg=COLORS["surface"])
    botoes.pack(fill="x", pady=(SPACING["sm"], 0))
    actions = [PrimaryButton(botoes, "Salvar PDF", executar)]
    if sys.platform.startswith("linux"):
        actions.append(SecondaryButton(botoes, "Imprimir", lambda: executar(imprimir=True)))
    actions.append(SecondaryButton(botoes, "Fechar", janela.destroy))
    layout_buttons(botoes, actions)
    activate_modal(janela, actions[0])


@page_transition(section="prescriptions")
def mostrar_estorno(root, nusp, prescricao):
    wrapper, footer = frame_base(root, "Estorno de medicamentos dispensados", nusp, horizontal=False)
    AlertBanner(wrapper, "Selecione a unidade que deve voltar ao estoque. A observação é opcional.").pack(
        fill="x", pady=(0, SPACING["md"]))
    rows = list_active_dispensations_for_prescription(prescricao["id"])
    add_fixed_footer(footer, [("Voltar para prescrição", lambda: mostrar_dispensacao(root, nusp, prescricao))])
    if not rows:
        EmptyState(wrapper, "Nenhuma unidade dispensada disponível para estorno").pack(fill="x")
        return
    card = Card(wrapper)
    card.pack(fill="x")
    selected = tk.StringVar(master=card, value=str(rows[0]["id"]))
    for d in rows:
        medicine = " ".join(filter(None, (d.get("medicine_name"), d.get("concentration"))))
        text = (
            f"{medicine} · {d.get('qrcode') or d.get('medicine_qrcode')}\n"
            f"Baixa nº {d['id']} · {d.get('time_stamp')}"
        )
        radio = tk.Radiobutton(card.body, text=text, variable=selected, value=str(d["id"]),
                               bg=COLORS["surface"], fg=COLORS["text"], activebackground=COLORS["background"],
                               anchor="w", justify="left", font=tk_font(card, "body"))
        radio.pack(fill="x", pady=SPACING["xs"])
        radio.bind("<Configure>", lambda event: event.widget.configure(wraplength=max(1, event.width - SPACING["xl"])))
        radio.bind("<FocusIn>", lambda event: reveal_widget(event.widget), add="+")
    SectionHeader(card.body, None, "Observação do estorno (opcional)").pack(fill="x", pady=(SPACING["sm"], 0))
    obs = ctk.CTkTextbox(card.body, width=1, height=SPACING["xxl"] * 2)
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
    DangerButton(card.body, "Confirmar estorno", confirmar).pack(anchor="w", pady=(SPACING["sm"], 0))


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
def dispensar_itens_lote(root, nusp, prescricao, items, *, progress=None):
    from golgibot.ui.usuarios import menu_tipo

    if not items:
        messagebox.showwarning("Nenhum item", "Selecione ao menos um item pendente para dispensar.")
        return

    if progress is not None:
        progress.set_step(1)
        progress.update_idletasks()
        reveal_widget(progress)
        progress.update_idletasks()
    resultado = aguardar_coleta(root, _enviar_coordenadas_lote, items)
    if resultado is None:
        return
    ok, erros, enviados = resultado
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
    wrapper, footer = frame_base(root, "Bipagem consolidada da dispensação", nusp, horizontal=False)
    steps = StepIndicator(wrapper, _ETAPAS_DISPENSACAO, current=2, unconfirmed=() if ok else (1,))
    steps.pack(fill="x", pady=(0, SPACING["sm"]))
    if not ok:
        AlertBanner(
            wrapper, "Coleta sem confirmação completa. A baixa continuará sem novos comandos ao equipamento.",
            kind="warning",
        ).pack(fill="x", pady=(0, SPACING["sm"]))
    entries = []
    frame = Card(wrapper)
    frame.pack(fill="x", pady=(0, SPACING["sm"]))
    SectionHeader(
        frame.body, "Leitura dos códigos",
        f"Matrícula · {prescricao.get('patient_record') or '—'}  |  Clínica · {prescricao.get('sector') or '—'}\n"
        f"Turno · {shift_label(prescricao.get('shift'))}\n"
        "Bipe todos os medicamentos listados. Use Confirmar baixa para registrar a dispensação.",
    ).pack(fill="x", pady=(0, SPACING["sm"]))
    for item in items:
        quantity = int(item.get("quantity") or 1)
        already = get_item_dispensed_count(item["id"])
        for unit in range(already + 1, quantity + 1):
            field = FormField(frame.body, f"{item['name']} {item.get('concentration') or ''} · unidade {unit}/{quantity}")
            field.pack(fill="x", pady=(0, SPACING["sm"]))
            entry = field.entry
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
    feedback = AlertBanner(wrapper, "")
    btns = tk.Frame(wrapper, bg=COLORS["background"])
    btns.pack(fill="x", pady=SPACING["sm"])

    def show_feedback(message, kind, *, reveal=False):
        feedback.set_message(message, kind)
        feedback.pack(fill="x", before=btns)
        if reveal:
            feedback.update_idletasks()
            reveal_widget(feedback)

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
            show_feedback("Não foi possível confirmar. Verifique na máquina e use 'Limpar leituras'.\n"
                          + "\n".join(errors[:8]), "danger", reveal=True)
            return

        steps.set_step(3)
        steps.update_idletasks()
        reveal_widget(steps)
        steps.update_idletasks()
        try:
            for item, e in entries:
                save_dispensation(nusp, prescricao["id"], item["id"], e.get().strip())
            pending = False
            messagebox.showinfo("Baixa registrada", f"{len(entries)} unidade(s) dispensada(s) com rastreabilidade.")
            mostrar_dispensacao(root, nusp, prescricao)
        except Exception as erro:
            show_feedback(f"Erro ao salvar: {erro}\nVerifique o equipamento e use Limpar leituras.",
                          "danger", reveal=True)

    def limpar_para_tentar():
        for _item,e in entries:
            e.delete(0, tk.END)
        steps.set_step(2)
        show_feedback("Campos limpos. Verifique fisicamente o estoque antes de bipar novamente.", "warning")
        if entries:
            entries[0][1].focus_set()

    confirm_button = PrimaryButton(btns, "Confirmar baixa", confirmar)
    if not entries:
        confirm_button.configure(state="disabled")
    layout_buttons(btns, [
        confirm_button,
        SecondaryButton(btns, "Limpar leituras", limpar_para_tentar),
        SecondaryButton(btns, "Pausar para emergência", lambda: mostrar_prescricoes(root, nusp)),
    ])
    add_fixed_footer(footer, [("Voltar para prescrição", lambda: mostrar_dispensacao(root, nusp, prescricao)), ("Voltar ao menu", lambda: menu_tipo(root, nusp))])
