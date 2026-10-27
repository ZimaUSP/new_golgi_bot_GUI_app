import tkinter as tk
from tkinter import ttk

COLORS = {
    "bg": "#F4F7FA",
    "surface": "#FFFFFF",
    "surface_2": "#EDF3F8",
    "border": "#D7E2EA",
    "text": "#1F2933",
    "muted": "#5E6B75",
    "primary": "#256A8A",
    "primary_hover": "#1F5A75",
    "primary_soft": "#DCECF3",
    "success": "#2F7D51",
    "success_soft": "#DDEFE5",
    "warning": "#B7791F",
    "warning_soft": "#FFF3CD",
    "danger": "#A94442",
    "danger_soft": "#F8D7DA",
    "neutral_btn": "#E7EDF3",
    "neutral_btn_hover": "#D9E4EC",
    "disabled": "#DDE3E8",
}

_original_button = None


def _button_palette(text: str):
    t = (text or "").lower()
    if any(w in t for w in ["estornar", "apagar", "desativar", "excluir", "erro", "cancelar"]):
        return COLORS["danger_soft"], COLORS["danger"], "#F2C4C8"
    if any(w in t for w in ["salvar", "confirmar", "validar", "entrar", "enviar", "criar", "registrar", "gerar relatório", "imprimir"]):
        return COLORS["primary"], "#FFFFFF", COLORS["primary_hover"]
    if any(w in t for w in ["dispensar", "consultar", "relatórios", "gerenciamento", "cadastro", "repor", "adicionar", "recarregar"]):
        return COLORS["primary_soft"], COLORS["primary"], "#CFE3ED"
    return COLORS["neutral_btn"], COLORS["text"], COLORS["neutral_btn_hover"]


def install_button_defaults(tk_module=tk):
    """Instala um botão padrão, sem alterar botões pequenos/matriciais com cor própria."""
    global _original_button
    if _original_button is not None:
        return
    _original_button = tk_module.Button

    class AppButton(_original_button):
        def __init__(self, master=None, cnf=None, **kw):
            cnf = cnf or {}
            merged = dict(cnf)
            merged.update(kw)
            text = str(merged.get("text", ""))
            width = merged.get("width")
            height = merged.get("height")
            explicit_bg = any(k in merged for k in ["bg", "background"])
            # Botões pequenos de matriz continuam neutros, salvo quando a função definir cor.
            is_matrix_like = False
            try:
                is_matrix_like = width is not None and int(width) <= 4
            except Exception:
                is_matrix_like = False
            if not explicit_bg and not is_matrix_like:
                bg, fg, active = _button_palette(text)
                merged.setdefault("bg", bg)
                merged.setdefault("fg", fg)
                merged.setdefault("activebackground", active)
                merged.setdefault("activeforeground", fg)
            if not is_matrix_like:
                merged.setdefault("relief", "flat")
                merged.setdefault("bd", 0)
                merged.setdefault("padx", 14)
                merged.setdefault("pady", 9)
                merged.setdefault("cursor", "hand2")
            super().__init__(master, **merged)

    tk_module.Button = AppButton


def apply_theme(root):
    install_button_defaults(tk)
    root.configure(bg=COLORS["bg"])
    root.option_add("*Font", "Arial 13")
    root.option_add("*Button.Font", "Arial 13 bold")
    root.option_add("*Label.Background", COLORS["bg"])
    root.option_add("*Frame.Background", COLORS["bg"])
    root.option_add("*Entry.Font", "Arial 13")
    root.option_add("*Entry.Background", COLORS["surface"])
    root.option_add("*Listbox.Font", "Arial 13")
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("Treeview", font=("Arial", 12), rowheight=30, background=COLORS["surface"], fieldbackground=COLORS["surface"], foreground=COLORS["text"])
    style.configure("Treeview.Heading", font=("Arial", 12, "bold"), background=COLORS["surface_2"], foreground=COLORS["text"])
    style.configure("TCombobox", font=("Arial", 13), padding=6)
    style.configure("Vertical.TScrollbar", gripcount=0, background=COLORS["border"], troughcolor=COLORS["bg"])


def make_card(parent, padx=18, pady=14):
    card = tk.Frame(parent, bg=COLORS["surface"], padx=padx, pady=pady, highlightbackground=COLORS["border"], highlightthickness=1)
    return card


def info_banner(parent, text, kind="info", wraplength=1000):
    if kind == "warning":
        bg, fg = COLORS["warning_soft"], COLORS["warning"]
    elif kind == "danger":
        bg, fg = COLORS["danger_soft"], COLORS["danger"]
    elif kind == "success":
        bg, fg = COLORS["success_soft"], COLORS["success"]
    else:
        bg, fg = COLORS["primary_soft"], COLORS["primary"]
    label = tk.Label(parent, text=text, bg=bg, fg=fg, justify="left", wraplength=wraplength, padx=12, pady=8)
    return label


def section_title(parent, text):
    return tk.Label(parent, text=text, font=("Arial", 15, "bold"), fg=COLORS["text"], bg=COLORS["bg"])
