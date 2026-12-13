import os
import sys
import tempfile
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

import customtkinter as ctk

from golgibot.dados.estoque import list_medicines
from golgibot.dados.eventos import get_events
from golgibot.dados.usuarios import list_users
from golgibot.exportacao import export_events_csv, export_events_pdf
from golgibot.ui.componentes import (
    _trace_auto_filter, activate_modal, frame_base, layout_buttons, reveal_focused_widget, session_page,
)
from golgibot.ui.documentos import processar_pdf
from golgibot.ui.tabela import DataTable, TableColumn
from golgibot.ui.tema import SPACING, configure_window
from golgibot.ui.widgets import (
    AlertBanner, Card, DateField, EmptyState, FormField, PrimaryButton, SecondaryButton,
    SectionHeader, SelectField, StatusLabel,
)

CLINIC_OPTIONS = ["Clínica Médica", "Clínica Cirúrgica", "Pediatria", "Pronto-Socorro", "UTI"]
STATUS_OPTIONS = ["Todos", "PENDENTE", "PARCIAL", "DISPENSADA"]
EVENT_COLUMNS = (
    TableColumn("created_at", "Horário", 160, sortable=True),
    TableColumn("event_type", "Evento", 170, sortable=True),
    TableColumn("nusp", "Usuário", 90, sortable=True),
    TableColumn("patient_record", "Matrícula", 120, sortable=True),
    TableColumn("patient_name", "Paciente", 150, sortable=True),
    TableColumn("doctor", "Médico", 140, sortable=True),
    TableColumn("sector", "Clínica", 130, sortable=True),
    TableColumn("medicine_name", "Medicamento", 170, sortable=True),
    TableColumn("qrcode", "Código", 120, sortable=True),
    TableColumn("prescription_status", "Status", 110, sortable=True),
    TableColumn("details", "Detalhes", 240),
)
DEFAULT_PDF_COLUMNS = {
    "created_at", "event_type", "nusp", "patient_record", "sector", "medicine_name", "qrcode", "prescription_status",
}


def _show_event(root, event):
    dialog = ctk.CTkToplevel(root)
    dialog.title("Detalhes do evento")
    configure_window(dialog, preferred=(650, 500), minimum=(320, 240))
    dialog.transient(root)
    dialog.rowconfigure(0, weight=1)
    dialog.columnconfigure(0, weight=1)
    detail = ctk.CTkTextbox(dialog, wrap="word")
    detail.grid(row=0, column=0, sticky="nsew", padx=SPACING["md"], pady=SPACING["md"])
    identifiers = (
        ("id", "Identificador do evento"),
        ("prescription_id", "Identificador da prescrição"),
        ("prescription_item_id", "Identificador do item prescrito"),
        ("medicine_id", "Identificador do medicamento"),
        ("stock_unit_id", "Identificador da unidade"),
        ("medicine_concentration", "Concentração"),
    )
    fields = [(col.key, col.title) for col in EVENT_COLUMNS if col.key != "details"]
    fields.extend(identifiers)
    fields.append(("details", "Detalhes"))
    detail.insert("1.0", "\n\n".join(f"{label}\n{event.get(key) or '—'}" for key, label in fields))
    detail.configure(state="disabled")
    close = SecondaryButton(dialog, "Fechar", dialog.destroy)
    close.grid(row=1, column=0, sticky="e", padx=SPACING["md"], pady=(0, SPACING["md"]))
    activate_modal(dialog, close)


@session_page(section="reports")
def mostrar_relatorios(root, nusp, acesso_total):
    wrapper, footer = frame_base(root, "Relatórios e rastreabilidade", horizontal=False)
    filters = Card(wrapper)
    filters.pack(fill="x", pady=(0, SPACING["md"]))
    description = ("Eventos de todos os usuários." if acesso_total else "Eventos registrados pelo seu usuário.")
    SectionHeader(filters.body, "Filtros", description).grid(
        row=0, column=0, columnspan=2, sticky="ew", pady=(0, SPACING["sm"]))
    filter_defaults = (
        "", "Todas", "Todos", "", "", "Todos", "Todos" if acesso_total else f"{nusp} - meu usuário",
    )
    variables = tuple(tk.StringVar(master=filters, value=value) for value in filter_defaults)
    record, clinic, status, start, end, medicine, user = variables
    data_ini = DateField(filters.body, "Data inicial", required=False, textvariable=start, width=1)
    data_fim = DateField(filters.body, "Data final", required=False, textvariable=end, width=1)
    med_field = SelectField(filters.body, "Medicamento", (), textvariable=medicine)
    user_field = SelectField(filters.body, "Usuário", (), textvariable=user,
                             state="readonly" if acesso_total else "disabled")
    fields = (
        FormField(filters.body, "Matrícula", textvariable=record, width=1),
        SelectField(filters.body, "Clínica", ["Todas", *CLINIC_OPTIONS], textvariable=clinic),
        SelectField(filters.body, "Status", STATUS_OPTIONS, textvariable=status),
        data_ini, data_fim, med_field, user_field,
    )
    for column in range(2):
        filters.body.columnconfigure(column, weight=1, uniform="filters")
    for index, field in enumerate(fields):
        row, column = divmod(index, 2)
        field.grid(row=row + 1, column=column, sticky="ew", padx=SPACING["xs"], pady=SPACING["xs"])

    columns = Card(wrapper)
    SectionHeader(columns.body, "Colunas do PDF").grid(row=0, column=0, columnspan=2, sticky="ew")
    selected_columns = {}
    for index, col in enumerate(EVENT_COLUMNS):
        selected_columns[col.key] = tk.BooleanVar(master=columns, value=col.key in DEFAULT_PDF_COLUMNS)
        row, column = divmod(index, 2)
        checkbox = ttk.Checkbutton(columns.body, text=col.title, variable=selected_columns[col.key])
        checkbox.grid(row=row + 1, column=column, sticky="w", padx=SPACING["xs"])
        checkbox.bind("<FocusIn>", reveal_focused_widget, add="+")

    results = Card(wrapper)
    results.pack(fill="x")
    SectionHeader(results.body, "Eventos").pack(fill="x")
    total = StatusLabel(results.body, "0 evento(s) encontrado(s)")
    total.pack(anchor="w", pady=SPACING["xs"])
    empty = EmptyState(results.body, "Nenhum evento encontrado")
    error_banner = AlertBanner(results.body, "", kind="danger")
    events = {}

    def show_event(row_id):
        event = events.get(row_id)
        if event is not None:
            _show_event(root, event)

    def select_event(selection):
        detail_button.configure(state="normal" if selection and selection[0] in events else "disabled")

    table = DataTable(results.body, EVENT_COLUMNS, height=8, on_select=select_event, on_activate=show_event)
    detail_button = SecondaryButton(results.body, "Ver detalhes",
                                    lambda: show_event(next(iter(table.tree.selection()), "")), state="disabled")

    med_lookup = {}
    user_lookup = {}

    def obter():
        return dict(
            patient_filter=record.get().strip() or None,
            medicine_id=med_lookup.get(medicine.get()),
            nusp_filter=user_lookup.get(user.get()) if acesso_total else nusp,
            current_user=nusp,
            can_view_all=acesso_total,
            clinic_filter=None if clinic.get() == "Todas" else clinic.get(),
            start_date=data_ini.get_iso(),
            end_date=data_fim.get_iso(),
            status_filter=None if status.get() == "Todos" else status.get(),
        )

    def carregar():
        nonlocal events
        error_banner.pack_forget()
        empty.pack_forget()
        try:
            events = {str(event["id"]): event for event in get_events(**obter())}
        except Exception as error:
            events = {}
            total.set_status("Consulta indisponível", kind="danger")
            error_banner.set_message(f"Não foi possível consultar os eventos. {error}", "danger")
            error_banner.pack(fill="x")
        else:
            total.set_status(f"{len(events)} evento(s) encontrado(s)")
            if not events:
                empty.pack(fill="x")
        table.set_rows({row_id: tuple(event.get(col.key) or "" for col in EVENT_COLUMNS)
                        for row_id, event in events.items()})
        select_event(table.tree.selection())
        if events:
            table.pack(fill="x")
            detail_button.pack(anchor="w", pady=(SPACING["sm"], 0))
        else:
            table.pack_forget()
            detail_button.pack_forget()

    carregar_agora = _trace_auto_filter(filters, variables, carregar, debounce_ms=250)

    def limpar():
        for variable, value in zip(variables, filter_defaults):
            variable.set(value)

    def close_columns():
        columns.pack_forget()
        columns_button.configure(text="Colunas do PDF")

    def toggle_columns():
        if columns.winfo_manager():
            close_columns()
        else:
            columns.pack(fill="x", before=results, pady=(0, SPACING["md"]))
            columns_button.configure(text="Ocultar colunas do PDF")

    def atualizar_pagina():
        nonlocal med_lookup, user_lookup
        med_lookup = {"Todos": None}
        for med in list_medicines():
            label = f"{med['id']} - {med['name']} {med.get('concentration') or ''}"
            med_lookup[label] = med["id"]
        user_lookup = {filter_defaults[-1]: None if acesso_total else nusp}
        if acesso_total:
            for account in list_users():
                user_lookup[f"{account['nusp']} - {account['name']}"] = account["nusp"]
        med_field.combo.configure(values=tuple(med_lookup))
        user_field.combo.configure(values=tuple(user_lookup))
        for key, variable in selected_columns.items():
            variable.set(key in DEFAULT_PDF_COLUMNS)
        close_columns()
        limpar()
        carregar_agora()
        table.tree.xview_moveto(0)
        table.tree.yview_moveto(0)

    def exportar_pdf(imprimir=False):
        campos = [key for key, variable in selected_columns.items() if variable.get()]
        if not campos:
            messagebox.showwarning("Colunas", "Selecione ao menos uma coluna para o relatório.", parent=root)
            return
        try:
            query = obter()
        except ValueError as error:
            messagebox.showerror("Filtro inválido", str(error), parent=root)
            return

        def gerar(path):
            return export_events_pdf(path, **query, selected_fields=campos)

        processar_pdf(root, "golgi_relatorio_filtrado.pdf", gerar, imprimir=imprimir)

    def exportar_csv():
        path = os.path.join(tempfile.gettempdir(), f"golgi_relatorio_{datetime.now():%Y%m%d_%H%M%S}.csv")
        try:
            export_events_csv(path, **obter())
        except (ValueError, OSError) as error:
            messagebox.showerror("Erro ao gerar CSV", str(error), parent=root)
        else:
            messagebox.showinfo("CSV gerado", path, parent=root)

    footer.grid(row=2, column=0, sticky="ew")
    columns_button = SecondaryButton(footer, "Colunas do PDF", toggle_columns)
    actions = [
        SecondaryButton(footer, "Limpar filtros", limpar),
        columns_button,
        PrimaryButton(footer, "Salvar PDF", exportar_pdf),
    ]
    if sys.platform.startswith("linux"):
        actions.append(SecondaryButton(footer, "Imprimir", lambda: exportar_pdf(imprimir=True)))
    if acesso_total:
        actions.append(SecondaryButton(footer, "Gerar CSV completo", exportar_csv))
    layout_buttons(footer, actions)
    return atualizar_pagina
