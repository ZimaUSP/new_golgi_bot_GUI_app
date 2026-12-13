import tkinter as tk
from tkinter import messagebox

import serial.tools.list_ports

from golgibot.comunicacao.serial import _get_esp_port
from golgibot.dados.configuracao import list_coordinates, populate_default_coordinates, set_coordinates, set_setting
from golgibot.ui.componentes import can_manage, frame_base, layout_buttons, reveal_widget, session_page, track_changes
from golgibot.ui.tabela import DataTable, TableColumn
from golgibot.ui.tema import SPACING
from golgibot.ui.widgets import AlertBanner, Card, ConfirmationDialog, EmptyState, FormField, PrimaryButton, SecondaryButton, SectionHeader


@session_page(section="equipment", require_full_access=True)
def mostrar_configuracoes_equipamento(root, nusp, full_access):
    content, _footer = frame_base(root, "Configurações do Golgi", horizontal=False)
    card = Card(content)
    card.pack(fill="x")
    for label, open_page in (
        ("Seleção de porta serial", mostrar_portas),
        ("Calibração de coordenadas", mostrar_calibracao),
    ):
        SecondaryButton(card.body, label, lambda open_page=open_page: open_page(root, nusp)).pack(
            fill="x", pady=SPACING["xs"])


@session_page(section="equipment", require_full_access=True, primary_route=False)
def mostrar_calibracao(root, nusp, full_access):
    wrapper, footer = frame_base(root, "Calibração de coordenadas do braço", horizontal=False)
    AlertBanner(wrapper, "Ajuste X e Z em centímetros para cada posição. Use as medidas verificadas no equipamento.").pack(
        fill="x", pady=(0, SPACING["md"]))
    table = DataTable(wrapper, (
        TableColumn("position", "Posição", SPACING["xxl"] * 2),
        TableColumn("x", "X (cm)", SPACING["xxl"] * 2),
        TableColumn("z", "Z (cm)", SPACING["xxl"] * 2),
        TableColumn("updated", "Atualizado em", SPACING["xxl"] * 4),
    ), height=6, autohide_scrollbars=True)
    empty = EmptyState(wrapper, "Nenhuma coordenada cadastrada")
    form = Card(wrapper)
    SectionHeader(form.body, "Editar coordenada").grid(row=0, column=0, columnspan=3, sticky="ew")
    fields = tuple(FormField(form.body, name, width=1) for name in ("Posição", "X (cm)", "Z (cm)"))
    for col, field in enumerate(fields):
        form.body.columnconfigure(col, weight=1)
        field.grid(row=1, column=col, sticky="ew", padx=SPACING["xs"], pady=SPACING["sm"])
    feedback = AlertBanner(form.body, "", kind="danger")
    mark_saved = track_changes(footer, *(field.get for field in fields))

    def salvar():
        if not can_manage(root, nusp):
            return
        pos, x, z = (field.get() for field in fields)
        try:
            set_coordinates(pos.strip(), float(x), float(z))
        except Exception as error:
            feedback.set_message(f"Não foi possível salvar a coordenada. {error}", "danger")
            feedback.grid(row=2, column=0, columnspan=3, sticky="ew")
            feedback.update_idletasks()
            reveal_widget(feedback)
            return
        mark_saved()
        messagebox.showinfo("Coordenada atualizada", "As coordenadas foram salvas.", parent=root)
        mostrar_calibracao(root, nusp)

    def repopular():
        if not can_manage(root, nusp):
            return
        with root._app_shell.transition() as allowed:
            if not allowed or not ConfirmationDialog.ask(
                root, "Repopular coordenadas",
                "As coordenadas das posições em uso serão substituídas por valores provisórios de 100 cm por linha e coluna. Continuar?",
            ):
                return
            try:
                populate_default_coordinates(100.0)
            except Exception as error:
                messagebox.showerror("Falha ao repopular coordenadas", str(error), parent=root)
                return
            atualizar_pagina()

    footer.grid(row=2, column=0, sticky="ew")
    save = PrimaryButton(footer, "Salvar/atualizar", salvar)
    layout_buttons(footer, [
        save,
        SecondaryButton(footer, "Repopular padrão (100 cm)", repopular),
        SecondaryButton(footer, "Configurações do Golgi", lambda: mostrar_configuracoes_equipamento(root, nusp)),
    ])

    def atualizar_pagina():
        rows = list_coordinates()
        table.set_rows({
            f"position:{row['position_label']}": (row["position_label"], f"{row['x']:.1f}",
                                                  f"{row['z']:.1f}", row["updated_at"])
            for row in rows
        })
        for field in fields:
            field.entry.delete(0, tk.END)
        mark_saved()
        feedback.grid_remove()
        save.configure(state="normal" if rows else "disabled")
        if rows:
            empty.pack_forget()
            table.pack(fill="x", pady=(0, SPACING["md"]))
            form.pack(fill="x")
            table.tree.xview_moveto(0)
        else:
            table.pack_forget()
            form.pack_forget()
            empty.pack(fill="x")

    return atualizar_pagina


@session_page(section="equipment", require_full_access=True, primary_route=False)
def mostrar_portas(root, nusp, full_access):
    wrapper, footer = frame_base(root, "Seleção de porta serial", horizontal=False)
    AlertBanner(wrapper, "A porta selecionada será usada para enviar as coordenadas ao robô durante a dispensação.").pack(
        fill="x", pady=(0, SPACING["md"]))
    listings = tk.Frame(wrapper, bg=wrapper.cget("bg"))
    listings.pack(fill="x")
    footer.grid(row=2, column=0, sticky="ew")
    layout_buttons(footer, [
        SecondaryButton(footer, "Configurações do Golgi", lambda: mostrar_configuracoes_equipamento(root, nusp)),
    ])

    def selecionar(device):
        if not can_manage(root, nusp):
            return
        try:
            set_setting("esp_port", device)
        except Exception as error:
            messagebox.showerror("Falha ao selecionar a porta", str(error), parent=root)
            return
        messagebox.showinfo("Porta atualizada", f"Porta definida para {device}.", parent=root)
        mostrar_portas(root, nusp)

    def atualizar_pagina():
        current = _get_esp_port()
        ports = list(serial.tools.list_ports.comports())
        for child in listings.winfo_children():
            child.destroy()
        SectionHeader(listings, "Portas detectadas", f"Porta configurada · {current or 'Nenhuma'}").pack(
            fill="x", pady=(0, SPACING["sm"]))
        if not ports:
            EmptyState(listings, "Nenhuma porta serial detectada").pack(fill="x")
            return
        for port in ports:
            card = Card(listings)
            card.pack(fill="x", pady=(0, SPACING["sm"]))
            description = port.description
            if port.device == current:
                description = f"{description} · Porta selecionada"
            SectionHeader(card.body, port.device, description).pack(fill="x")
            if port.device != current:
                PrimaryButton(card.body, "Selecionar", lambda device=port.device: selecionar(device)).pack(
                    anchor="w", pady=(SPACING["sm"], 0))

    return atualizar_pagina
