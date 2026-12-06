import tkinter as tk
from tkinter import ttk, messagebox
import serial.tools.list_ports

import customtkinter as ctk

from golgibot.dados.configuracao import (
    list_coordinates,
    populate_default_coordinates,
    set_coordinates,
    set_setting,
)
from golgibot.comunicacao.serial import _get_esp_port
from golgibot.ui.componentes import (
    action_button, add_fixed_footer, can_manage, form_entry, frame_base, pack_table, session_page, track_changes,
)
from golgibot.ui.tema import COLORS, SPACING, info_banner, make_card


@session_page(section="equipment", require_full_access=True)
def mostrar_configuracoes_equipamento(root, nusp, full_access):
    content, _footer = frame_base(root, "Configurações do equipamento")
    card = make_card(content)
    card.pack(fill="x")
    for label, open_page in (
        ("Seleção de porta serial", mostrar_portas),
        ("Calibração de coordenadas", mostrar_calibracao),
    ):
        action_button(card, text=label, command=lambda open_page=open_page: open_page(root, nusp)).pack(
            fill="x", pady=SPACING["xs"])


@session_page(section="equipment", require_full_access=True, primary_route=False)
def mostrar_calibracao(root, nusp, full_access):
    wrapper, footer = frame_base(root, "Calibração de coordenadas do braço", nusp, full_access=full_access)
    info_banner(
        wrapper,
        "Ajuste os valores de X e Z (em cm) para cada posição. Os valores atuais foram gerados como provisórios (10 cm por linha/coluna).",
    ).pack(fill="x", pady=(0, 10))

    empty = ctk.CTkLabel(wrapper, text="Nenhuma coordenada cadastrada. Cadastre medicamentos para preencher as posições.",
                         wraplength=380, justify="left")
    body = tk.Frame(wrapper, bg=COLORS["bg"])
    cols = ("label", "x", "z", "upd")
    tree = ttk.Treeview(body, columns=cols, show="headings", height=15)
    for c, h, w in [("label", "Posição", 100), ("x", "X (cm)", 100), ("z", "Z (cm)", 100), ("upd", "Atualizado em", 200)]:
        tree.heading(c, text=h); tree.column(c, width=w)
    pack_table(tree, pady=8)
    form = make_card(body, padx=10, pady=6)
    form.pack(anchor="w", pady=8)
    ctk.CTkLabel(form, text="Posição:").grid(row=0, column=0, sticky="w")
    pos_entry = form_entry(form, width=96); pos_entry.grid(row=0, column=1, padx=6)
    ctk.CTkLabel(form, text="X (cm):").grid(row=0, column=2, sticky="w")
    x_entry = form_entry(form, width=80); x_entry.grid(row=0, column=3, padx=6)
    ctk.CTkLabel(form, text="Z (cm):").grid(row=1, column=0, sticky="w")
    z_entry = form_entry(form, width=80); z_entry.grid(row=1, column=1, padx=6)

    mark_saved = track_changes(footer, pos_entry.get, x_entry.get, z_entry.get)

    def salvar():
        if not can_manage(root, nusp):
            return
        try:
            set_coordinates(pos_entry.get().strip(), float(x_entry.get()), float(z_entry.get()))
            mark_saved()
            messagebox.showinfo("Salvo", "Coordenada atualizada.")
            mostrar_calibracao(root, nusp)
        except Exception as erro:
            messagebox.showerror("Erro", str(erro))

    action_button(form, text="Salvar/atualizar", command=salvar, role="primary").grid(row=2, column=0, columnspan=4, sticky="w", pady=4)
    def repopular():
        shell = root._app_shell
        if not can_manage(root, nusp):
            return
        with shell.transition() as allowed:
            if not allowed:
                return
            populate_default_coordinates(100.0)
            atualizar_pagina()

    add_fixed_footer(footer, [("Repopular padrão (100 cm)", repopular),
                              ("Configurações do equipamento", lambda: mostrar_configuracoes_equipamento(root, nusp))])


    def atualizar_pagina():
        rows = list_coordinates()
        tree.delete(*tree.get_children())
        for entry in (pos_entry, x_entry, z_entry):
            entry.delete(0, tk.END)
        mark_saved()
        if rows:
            empty.pack_forget()
            body.pack(fill="x")
            for row in rows:
                tree.insert("", "end", values=(row["position_label"], f"{row['x']:.1f}",
                                               f"{row['z']:.1f}", row["updated_at"]))
            tree.xview_moveto(0)
        else:
            body.pack_forget()
            empty.pack(anchor="w", pady=8)

    return atualizar_pagina


@session_page(section="equipment", require_full_access=True, primary_route=False)
def mostrar_portas(root, nusp, full_access):
    wrapper, footer = frame_base(root, "Seleção de porta serial", nusp, full_access=full_access)
    info_banner(
        wrapper,
        "Portas USB detectadas. A porta selecionada será usada para enviar as coordenadas ao robô durante a dispensação.",
    ).pack(fill="x", pady=(0, 10))
    listings = tk.Frame(wrapper, bg=COLORS["bg"])
    listings.pack(fill="x")
    add_fixed_footer(footer, [("Configurações do equipamento", lambda: mostrar_configuracoes_equipamento(root, nusp))])

    def atualizar_pagina():
        current = _get_esp_port()
        ports = list(serial.tools.list_ports.comports())
        for child in listings.winfo_children():
            child.destroy()
        if not ports:
            ctk.CTkLabel(listings, text="Nenhuma porta serial detectada no momento.",
                         text_color=COLORS["danger"]).pack(anchor="w", pady=10)
            return

        for port in ports:
            row = make_card(listings, padx=12, pady=8)
            row.pack(anchor="w", fill="x", pady=4)
            if port.device == current:
                ctk.CTkLabel(row, text=f"● {port.device} — {port.description}  (atual)",
                             font=("Arial", 15, "bold"), text_color=COLORS["success"]).pack(anchor="w")
            else:
                ctk.CTkLabel(row, text=f"○ {port.device} — {port.description}", wraplength=360,
                             justify="left").pack(anchor="w")

                def selecionar(device=port.device):
                    if not can_manage(root, nusp):
                        return
                    set_setting("esp_port", device)
                    messagebox.showinfo("Porta atualizada", f"Porta definida para {device}.")
                    mostrar_portas(root, nusp)

                action_button(row, text="Selecionar", command=selecionar, role="primary").pack(anchor="w", pady=(4, 0))

        ctk.CTkLabel(listings, text=f"Porta em uso: {current or '(nenhuma)'}",
                     text_color=COLORS["muted"]).pack(anchor="w", pady=(12, 4))

    return atualizar_pagina
