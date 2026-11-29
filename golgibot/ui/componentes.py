import tkinter as tk
from tkinter import ttk

from golgibot.dados.usuarios import has_full_access
from golgibot.ui.tema import COLORS


def limpar_tela(root):
    for widget in root.winfo_children():
        widget.destroy()


def frame_base(root, titulo, nusp=None):
    """Página padrão com cabeçalho fixo e rolagem.

    O protótipo agora é pensado para monitor de computador, com mouse e teclado.
    Mesmo assim, as telas mantêm fontes grandes, áreas de clique confortáveis e
    rolagem vertical para evitar janelas apertadas ou excesso de informação.
    """
    limpar_tela(root)

    outer = tk.Frame(root, bg=COLORS["bg"])
    outer.pack(fill="both", expand=True)

    header = tk.Frame(outer, bg=COLORS["primary"], padx=22, pady=14)
    header.pack(fill="x")
    tk.Label(header, text="GolgiBot", font=("Arial", 22, "bold"), bg=COLORS["primary"], fg="white").pack(side="left")
    tk.Label(header, text=titulo, font=("Arial", 16, "bold"), bg=COLORS["primary"], fg="white").pack(side="left", padx=24)
    if nusp:
        perfil = "Farmacêutico" if has_full_access(nusp) else "Operacional"
        tk.Label(header, text=f"Usuário: {nusp}  |  Perfil: {perfil}", bg=COLORS["primary"], fg="#E9F6FA", font=("Arial", 12)).pack(side="right")

    scroll_area = tk.Frame(outer, bg=COLORS["bg"])
    scroll_area.pack(fill="both", expand=True)
    canvas = tk.Canvas(scroll_area, highlightthickness=0, bg=COLORS["bg"])
    scrollbar = ttk.Scrollbar(scroll_area, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=scrollbar.set)

    scrollbar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)

    wrapper = tk.Frame(canvas, padx=24, pady=18, bg=COLORS["bg"])
    window_id = canvas.create_window((0, 0), window=wrapper, anchor="nw")

    def _on_frame_configure(event=None):
        canvas.configure(scrollregion=canvas.bbox("all"))

    def _on_canvas_configure(event):
        canvas.itemconfigure(window_id, width=event.width)

    def _on_mousewheel(event):
        try:
            if canvas.winfo_exists():
                canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except Exception:
            pass

    wrapper.bind("<Configure>", _on_frame_configure)
    canvas.bind("<Configure>", _on_canvas_configure)
    canvas.bind_all("<MouseWheel>", _on_mousewheel)

    tk.Label(wrapper, text=titulo, font=("Arial", 24, "bold"), fg=COLORS["text"], bg=COLORS["bg"]).pack(anchor="w", pady=(0, 6))
    return wrapper


def add_fixed_footer(wrapper, buttons):
    """Adiciona uma barra fixa no rodapé da tela, fora da área com scroll.

    buttons: lista de tuplas (texto, comando).
    """
    try:
        outer = wrapper.master.master.master
    except Exception:
        outer = None
    if outer is None:
        bar = tk.Frame(wrapper, bg=COLORS["surface"], padx=12, pady=10)
        bar.pack(fill="x", pady=(10, 0))
    else:
        bar = tk.Frame(outer, bg=COLORS["surface"], padx=18, pady=10, bd=1, relief="solid")
        bar.pack(fill="x", side="bottom")
    for text, command in buttons:
        tk.Button(bar, text=text, height=2, command=command).pack(side="left", padx=6)
    return bar


def _trace_auto_filter(vars_, callback):
    for v in vars_:
        try:
            v.trace_add("write", lambda *_: callback())
        except Exception:
            pass
