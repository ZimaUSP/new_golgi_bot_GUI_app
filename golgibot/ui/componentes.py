import tkinter as tk
from tkinter import ttk

from golgibot.dados.usuarios import has_full_access
from golgibot.ui.tema import COLORS


def limpar_tela(root):
    for widget in root.winfo_children():
        widget.destroy()


class _PageCanvas(tk.Canvas):
    pass


def bind_page_scroll(root):
    """Encaminha a roda à página sob o ponteiro."""
    is_aqua = root.tk.call("tk", "windowingsystem") == "aqua"

    def scroll(event):
        widget = event.widget
        if isinstance(widget, (tk.Listbox, tk.Text, ttk.Treeview)) and widget.yview() != (0.0, 1.0):
            return
        while widget is not None and not isinstance(widget, _PageCanvas):
            widget = getattr(widget, "master", None)
        if widget is None or widget.yview() == (0.0, 1.0):
            return

        if event.num == 4:
            units = -1
        elif event.num == 5:
            units = 1
        elif event.delta:
            steps = abs(event.delta) if is_aqua else max(1, abs(event.delta) // 120)
            units = -steps if event.delta > 0 else steps
        else:
            return
        widget.yview_scroll(units, "units")
        return "break"

    for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind(sequence, scroll, add="+")


def frame_base(root, titulo, nusp=None):
    """Página padrão com cabeçalho fixo e rolagem."""
    limpar_tela(root)

    outer = tk.Frame(root, bg=COLORS["bg"])
    outer.pack(fill="both", expand=True)

    header = tk.Frame(outer, bg=COLORS["primary"], padx=16, pady=8)
    header.pack(fill="x")
    brand = tk.Label(header, text="GolgiBot", font=("Arial", 22, "bold"), bg=COLORS["primary"], fg="white")
    brand.grid(row=0, column=0, sticky="w")
    title = tk.Label(header, text=titulo, font=("Arial", 16, "bold"), bg=COLORS["primary"], fg="white", justify="left")
    title.grid(row=0, column=1, sticky="w", padx=(12, 0))
    header.columnconfigure(1, weight=1)
    account = None
    if nusp:
        perfil = "Farmacêutico" if has_full_access(nusp) else "Operacional"
        account = tk.Label(header, text=f"Usuário: {nusp}  |  Perfil: {perfil}", bg=COLORS["primary"], fg="#E9F6FA", font=("Arial", 12))

    def resize_header(event):
        available = event.width - brand.winfo_reqwidth() - 48
        if account is not None:
            account_width = account.winfo_reqwidth() + 12
            if available - account_width >= 400:
                account.grid(row=0, column=2, columnspan=1, sticky="e", padx=(12, 0))
                available -= account_width
            else:
                account.grid(row=1, column=0, columnspan=3, sticky="w", padx=0)
        title.configure(wraplength=max(1, available))

    header.bind("<Configure>", resize_header)
    wrapper = scrollable_content(outer)
    heading = tk.Label(wrapper, text=titulo, font=("Arial", 24, "bold"), fg=COLORS["text"], bg=COLORS["bg"], justify="left")
    heading.pack(anchor="w", pady=(0, 6))
    wrapper.bind("<Configure>", lambda event: heading.configure(wraplength=max(1, event.width - 32)), add="+")
    return wrapper


def scrollable_content(outer):
    scroll_area = tk.Frame(outer, bg=COLORS["bg"])
    scroll_area.pack(fill="both", expand=True)
    canvas = _PageCanvas(scroll_area, highlightthickness=0, bg=COLORS["bg"])
    scrollbar = ttk.Scrollbar(scroll_area, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=scrollbar.set)

    scrollbar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)

    wrapper = tk.Frame(canvas, padx=16, pady=12, bg=COLORS["bg"])
    window_id = canvas.create_window((0, 0), window=wrapper, anchor="nw")

    def _on_frame_configure(event=None):
        canvas.configure(scrollregion=canvas.bbox("all"))

    def _on_canvas_configure(event):
        canvas.itemconfigure(window_id, width=event.width)

    wrapper.bind("<Configure>", _on_frame_configure)
    canvas.bind("<Configure>", _on_canvas_configure)
    return wrapper


def add_fixed_footer(wrapper, buttons):
    """Adiciona uma barra fixa no rodapé da tela, fora da área com scroll.

    buttons: lista de tuplas (texto, comando).
    """
    scroll_area = wrapper.master.master
    bar = tk.Frame(scroll_area.master, bg=COLORS["surface"], padx=12, pady=4, bd=1, relief="solid")
    bar.pack(fill="x", side="bottom", before=scroll_area)
    for text, command in buttons:
        tk.Button(bar, text=text, command=command).pack(side="left", padx=4)
    return bar


def _trace_auto_filter(vars_, callback):
    for v in vars_:
        try:
            v.trace_add("write", lambda *_: callback())
        except Exception:
            pass
