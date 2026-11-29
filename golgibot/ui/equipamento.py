import tkinter as tk
from tkinter import ttk, messagebox
import serial.tools.list_ports

from golgibot.dados.configuracao import (
    list_coordinates,
    populate_default_coordinates,
    set_coordinates,
    set_setting,
)
from golgibot.comunicacao.serial import _get_esp_port
from golgibot.ui.componentes import add_fixed_footer, frame_base
from golgibot.ui.tema import COLORS, info_banner


def mostrar_calibracao(root, nusp):
    from golgibot.ui.usuarios import menu_tipo

    wrapper = frame_base(root, "Calibração de coordenadas do braço", nusp)
    info_banner(
        wrapper,
        "Ajuste os valores de X e Z (em cm) para cada posição. Os valores atuais foram gerados como provisórios (10 cm por linha/coluna).",
    ).pack(fill="x", pady=(0, 10))

    rows = list_coordinates()
    if not rows:
        tk.Label(wrapper, text="Nenhuma coordenada cadastrada ainda. Cadastre medicamentos para popular posições.").pack(anchor="w", pady=8)
        add_fixed_footer(wrapper, [("Repopular com default (100 cm)", lambda: (populate_default_coordinates(100.0), mostrar_calibracao(root, nusp))), ("Voltar ao menu", lambda: menu_tipo(root, nusp))])
        return

    cols = ("label", "x", "z", "upd")
    tree = ttk.Treeview(wrapper, columns=cols, show="headings", height=15)
    for c, h, w in [("label", "Posição", 100), ("x", "X (cm)", 100), ("z", "Z (cm)", 100), ("upd", "Atualizado em", 200)]:
        tree.heading(c, text=h); tree.column(c, width=w)
    tree.pack(fill="both", expand=True, pady=8)
    for r in rows:
        tree.insert("", "end", values=(r["position_label"], f"{r['x']:.1f}", f"{r['z']:.1f}", r["updated_at"]))

    form = tk.Frame(wrapper)
    form.pack(anchor="w", pady=8)
    tk.Label(form, text="Posição:").grid(row=0, column=0, sticky="w")
    pos_entry = tk.Entry(form, width=12); pos_entry.grid(row=0, column=1, padx=6)
    tk.Label(form, text="X (cm):").grid(row=0, column=2, sticky="w")
    x_entry = tk.Entry(form, width=10); x_entry.grid(row=0, column=3, padx=6)
    tk.Label(form, text="Z (cm):").grid(row=0, column=4, sticky="w")
    z_entry = tk.Entry(form, width=10); z_entry.grid(row=0, column=5, padx=6)

    def salvar():
        try:
            set_coordinates(pos_entry.get().strip(), float(x_entry.get()), float(z_entry.get()))
            messagebox.showinfo("Salvo", "Coordenada atualizada.")
            mostrar_calibracao(root, nusp)
        except Exception as erro:
            messagebox.showerror("Erro", str(erro))

    tk.Button(form, text="Salvar/atualizar", command=salvar).grid(row=0, column=6, padx=8)
    add_fixed_footer(wrapper, [("Repopular default (10 cm)", lambda: (populate_default_coordinates(100.0), mostrar_calibracao(root, nusp))), ("Voltar ao menu", lambda: menu_tipo(root, nusp))])


def mostrar_portas(root, nusp):
    from golgibot.ui.usuarios import menu_tipo

    wrapper = frame_base(root, "Seleção de porta serial", nusp)
    info_banner(
        wrapper,
        "Portas USB detectadas. A porta selecionada será usada para enviar as coordenadas ao robô durante a dispensação.",
    ).pack(fill="x", pady=(0, 10))

    current = _get_esp_port()
    ports = list(serial.tools.list_ports.comports())

    if not ports:
        tk.Label(wrapper, text="Nenhuma porta serial detectada no momento.", fg=COLORS["danger"]).pack(anchor="w", pady=10)
        add_fixed_footer(wrapper, [("Voltar ao menu", lambda: menu_tipo(root, nusp))])
        return

    for p in ports:
        row = tk.Frame(wrapper, bg=COLORS["surface"], padx=12, pady=8, highlightbackground=COLORS["border"], highlightthickness=1)
        row.pack(anchor="w", fill="x", pady=4)

        if p.device == current:
            tk.Label(row, text=f"● {p.device} — {p.description}  (atual)", fg=COLORS["success"], bg=COLORS["surface"], font=("Arial", 12, "bold")).pack(side="left")
        else:
            tk.Label(row, text=f"○ {p.device} — {p.description}", bg=COLORS["surface"]).pack(side="left")

            def selecionar(dev=p.device):
                set_setting("esp_port", dev)
                messagebox.showinfo("Porta atualizada", f"Porta definida para {dev}.")
                mostrar_portas(root, nusp)

            tk.Button(row, text="Selecionar", command=selecionar).pack(side="right")

    tk.Label(wrapper, text=f"Porta em uso: {current or '(nenhuma)'}", fg=COLORS["muted"], bg=COLORS["bg"]).pack(anchor="w", pady=(12, 4))
    add_fixed_footer(wrapper, [("Voltar ao menu", lambda: menu_tipo(root, nusp))])
