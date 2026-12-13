import tkinter as tk
from tkinter import font as tkfont, ttk

import customtkinter as ctk

COLORS = {
    "primary": "#236783",
    "primary_hover": "#1B526A",
    "sidebar": "#16465C",
    "sidebar_divider": "#103A4E",
    "sidebar_active": "#30728E",
    "primary_light": "#E3EFF5",
    "background": "#F4F7FA",
    "surface": "#FFFFFF",
    "border": "#DDE4EB",
    "text": "#1E293B",
    "text_secondary": "#526277",
    "success": "#15803D",
    "success_bg": "#DCFCE7",
    "warning": "#925708",
    "warning_bg": "#FEF3C7",
    "danger": "#B91C1C",
    "danger_bg": "#FEE2E2",
    "danger_hover": "#FED0D0",
    "neutral": "#526277",
    "neutral_bg": "#E2E8F0",
}

# Nomes preservados para as telas que ainda usam a paleta anterior.
COLOR_ALIASES = {
    "bg": "background",
    "surface_2": "background",
    "muted": "text_secondary",
    "primary_soft": "primary_light",
    "success_soft": "success_bg",
    "warning_soft": "warning_bg",
    "danger_soft": "danger_bg",
    "neutral_btn": "neutral_bg",
    "neutral_btn_hover": "border",
    "disabled": "neutral_bg",
}
COLORS.update({alias: COLORS[token] for alias, token in COLOR_ALIASES.items()})

TYPOGRAPHY = {
    "page_title": (28, "bold"),
    "section_title": (20, "bold"),
    "card_title": (16, "bold"),
    "body": (14, "normal"),
    "body_bold": (14, "bold"),
    "small": (12, "normal"),
    "caption": (11, "normal"),
    "button": (14, "bold"),
}
FONT_PREFERENCES = ("Inter", "Noto Sans", "DejaVu Sans", "Segoe UI", "Arial", "Liberation Sans")

SPACING = {"xs": 4, "sm": 8, "md": 16, "lg": 24, "xl": 32, "xxl": 48}
FIELD_HEIGHT = 40
BUTTON_HEIGHT = 42
TABLE_ROW_HEIGHT = 38
CORNER_RADIUS = 8
BORDER_WIDTH = 1
PAGE_MARGIN = SPACING["lg"]
ICON_SIZE = 18
PROGRESS_HEIGHT = SPACING["sm"]

# Usar **BUTTON_STYLES[role] nos CTkButton com ação secundária ou destrutiva.
BUTTON_STYLES = {
    "primary": dict(fg_color=COLORS["primary"], text_color=COLORS["surface"],
                    hover_color=COLORS["primary_hover"], text_color_disabled=COLORS["neutral_bg"]),
    "secondary": dict(fg_color=COLORS["neutral_bg"], text_color=COLORS["text"],
                      hover_color=COLORS["border"], text_color_disabled=COLORS["neutral"]),
    "destructive": dict(fg_color=COLORS["danger_bg"], text_color=COLORS["danger"],
                        hover_color=COLORS["danger_hover"], text_color_disabled=COLORS["neutral"]),
}


def _font_family(widget):
    window = widget.winfo_toplevel()
    family = getattr(window, "_golgibot_font_family", None)
    if family is None:
        installed = {name.casefold(): name for name in tkfont.families(window)}
        family = next((installed[name.casefold()] for name in FONT_PREFERENCES if name.casefold() in installed), None)
        if family is None:
            family = tkfont.nametofont("TkDefaultFont", root=window).actual("family")
        window._golgibot_font_family = family
    return family


def ctk_font(widget, role="body"):
    """CustomTkinter recebe pixels lógicos e aplica sua escala ao desenhar."""
    size, weight = TYPOGRAPHY[role]
    return _font_family(widget), size, weight


def _widget_scale(widget):
    window = widget.winfo_toplevel()
    if isinstance(window, (ctk.CTk, ctk.CTkToplevel)):
        return ctk.ScalingTracker.get_widget_scaling(window)
    return 1


def tk_font(widget, role="body"):
    """Tk interpreta tamanhos negativos como pixels e positivos como pontos."""
    family, size, weight = ctk_font(widget, role)
    return family, -max(1, round(size * _widget_scale(widget))), weight


def _font_linespace(root, spec):
    family, size, weight = spec
    return tkfont.Font(root=root, family=family, size=size, weight=weight).metrics("linespace")


def create_window():
    """Inicializa o tema claro antes de montar os controles da janela."""
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")
    theme = ctk.ThemeManager.theme
    for window in ("CTk", "CTkToplevel"):
        theme[window]["fg_color"] = COLORS["background"]
    theme["CTkFrame"].update(fg_color=COLORS["surface"], top_fg_color=COLORS["background"],
                             border_color=COLORS["border"], border_width=BORDER_WIDTH, corner_radius=CORNER_RADIUS)
    theme["CTkLabel"]["text_color"] = COLORS["text"]
    theme["CTkEntry"].update(fg_color=COLORS["surface"], border_color=COLORS["border"],
                             text_color=COLORS["text"], placeholder_text_color=COLORS["text_secondary"],
                             border_width=BORDER_WIDTH, corner_radius=CORNER_RADIUS)
    theme["CTkButton"].update(BUTTON_STYLES["primary"], border_width=BORDER_WIDTH,
                              border_color=COLORS["border"], corner_radius=CORNER_RADIUS)
    theme["CTkTextbox"].update(fg_color=COLORS["surface"], text_color=COLORS["text"],
                               border_color=COLORS["border"], border_width=BORDER_WIDTH,
                               corner_radius=CORNER_RADIUS, scrollbar_button_color=COLORS["neutral"],
                               scrollbar_button_hover_color=COLORS["primary"])
    root = ctk.CTk()
    family, size, weight = ctk_font(root)
    theme["CTkFont"].update(family=family, size=size, weight=weight)
    return root


def configure_window(root, preferred, minimum):
    """Converte o espaço disponível no monitor em unidades da janela."""
    scale = ctk.ScalingTracker.get_window_scaling(root) if isinstance(root, (ctk.CTk, ctk.CTkToplevel)) else 1
    width = min(preferred[0], max(1, int((root.winfo_screenwidth() - 32) / scale)))
    height = min(preferred[1], max(1, int((root.winfo_screenheight() - 80) / scale)))
    root.geometry(f"{width}x{height}")
    root.minsize(min(minimum[0], width), min(minimum[1], height))
    apply_theme(root)


def apply_theme(root):
    if not isinstance(root, (ctk.CTk, ctk.CTkToplevel)):
        root.configure(bg=COLORS["background"])

    body = tk_font(root)
    button = tk_font(root, "button")
    root.option_add("*Font", body)
    root.option_add("*Button.Font", button)
    root.option_add("*Label.Background", COLORS["background"])
    root.option_add("*Frame.Background", COLORS["background"])
    root.option_add("*Entry.Background", COLORS["surface"])
    root.option_add("*TCombobox*Listbox.font", body)
    root.option_add("*TCombobox*Listbox.background", COLORS["surface"])
    root.option_add("*TCombobox*Listbox.foreground", COLORS["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", COLORS["primary"])
    root.option_add("*TCombobox*Listbox.selectForeground", COLORS["surface"])

    # A roda segue para a página. O Listbox do menu aberto conserva sua rolagem.
    for sequence in ("<MouseWheel>", "<Option-MouseWheel>", "<Button-4>", "<Button-5>"):
        root.unbind_class("TCombobox", sequence)

    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    scale = _widget_scale(root)
    body_linespace = _font_linespace(root, body)
    button_linespace = _font_linespace(root, button)
    # O clam soma o espaço da borda e do foco ao padding do conteúdo.
    field_padding = max(0, (round(FIELD_HEIGHT * scale) - body_linespace - 4) // 2)
    button_padding = max(0, (round(BUTTON_HEIGHT * scale) - button_linespace - 6) // 2)

    style.configure(".", font=body, foreground=COLORS["text"], background=COLORS["background"])
    style.configure("TButton", font=button, padding=(SPACING["md"], button_padding),
                    borderwidth=BORDER_WIDTH, relief="flat")
    for name, role in [
        ("TButton", "secondary"), ("Navigation.TButton", "secondary"),
        *((f"{role}.Action.TButton", role) for role in BUTTON_STYLES),
    ]:
        colors = BUTTON_STYLES[role]
        style.configure(name, background=colors["fg_color"], foreground=colors["text_color"],
                        bordercolor=COLORS["border"], lightcolor=colors["fg_color"],
                        darkcolor=colors["fg_color"], focuscolor=colors["text_color"])
        style.map(name, background=[("disabled", COLORS["neutral_bg"]), ("active", colors["hover_color"])],
                  foreground=[("disabled", COLORS["neutral"])],
                  bordercolor=[("focus", COLORS["primary"])])
    style.configure("Menu.primary.Action.TButton", anchor="w")
    style.configure("Prescription.TButton", anchor="w", justify="left", font=body,
                    padding=(SPACING["sm"], button_padding), foreground=COLORS["text"],
                    background=COLORS["surface"])
    style.map("Prescription.TButton", background=[("active", COLORS["primary_light"])])
    style.configure("Dispensada.Prescription.TButton", background=COLORS["success_bg"])
    style.configure("Parcial.Prescription.TButton", background=COLORS["warning_bg"])

    for name in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(name, font=body, padding=(SPACING["sm"], field_padding), fieldbackground=COLORS["surface"],
                        foreground=COLORS["text"], bordercolor=COLORS["border"],
                        lightcolor=COLORS["surface"], darkcolor=COLORS["surface"],
                        insertcolor=COLORS["text"], arrowcolor=COLORS["text"],
                        selectbackground=COLORS["primary"], selectforeground=COLORS["surface"])
        style.map(name, bordercolor=[("focus", COLORS["primary"])],
                  fieldbackground=[("disabled", COLORS["neutral_bg"]), ("readonly", COLORS["surface"])],
                  foreground=[("disabled", COLORS["neutral"])])
    # Form.TEntry herda o estilo e os estados de TEntry pelo nome.
    style.configure("TCombobox", background=COLORS["background"])
    style.map("TCombobox",
              selectbackground=[("disabled", COLORS["neutral_bg"]), ("readonly", COLORS["surface"])],
              selectforeground=[("disabled", COLORS["neutral"]), ("readonly", COLORS["text"])])
    style.configure("TCheckbutton", indicatorcolor=COLORS["surface"])
    style.map("TCheckbutton", indicatorcolor=[("selected", COLORS["primary"])],
              foreground=[("disabled", COLORS["neutral"])])

    style.configure("Treeview", rowheight=round(TABLE_ROW_HEIGHT * scale), background=COLORS["surface"],
                    fieldbackground=COLORS["surface"], foreground=COLORS["text"], bordercolor=COLORS["border"])
    style.configure("Treeview.Heading", font=tk_font(root, "body_bold"),
                    background=COLORS["primary_light"], foreground=COLORS["text"])
    style.map("Treeview", background=[("selected", COLORS["primary"])],
              foreground=[("selected", COLORS["surface"])])
    for orientation in ("Vertical", "Horizontal"):
        name = f"{orientation}.TScrollbar"
        style.configure(name, gripcount=0, background=COLORS["neutral"], troughcolor=COLORS["background"],
                        bordercolor=COLORS["border"], lightcolor=COLORS["neutral"],
                        darkcolor=COLORS["neutral"], arrowcolor=COLORS["surface"])
        style.map(name, background=[("active", COLORS["primary"])])


def make_card(parent, padx=SPACING["md"], pady=SPACING["md"]):
    return tk.Frame(parent, bg=COLORS["surface"], padx=padx, pady=pady,
                    highlightbackground=COLORS["border"], highlightthickness=BORDER_WIDTH)


def plain_label(parent, **options):
    return tk.Label(parent, **({"bg": parent.cget("bg"), "fg": COLORS["text"]} | options))


def feedback_colors(kind):
    """Retorna o fundo e a cor do texto de um estado semântico."""
    if kind == "error":
        kind = "danger"
    if kind in ("warning", "danger", "success", "neutral"):
        return COLORS[f"{kind}_bg"], COLORS[kind]
    return COLORS["primary_light"], COLORS["primary"]


def wrap_label(label, *, inset=0, maximum=None):
    """Ajusta a quebra de linhas à largura disponível no controle."""
    def resize(event):
        scale = ctk.ScalingTracker.get_widget_scaling(label)
        width = max(1, int(event.width / scale) - 2 * inset)
        width = min(maximum, width) if maximum is not None else width
        if label.cget("wraplength") != width:
            label.configure(wraplength=width)

    tk.Frame.bind(label, "<Configure>", resize, add="+")


class AlertBanner(ctk.CTkLabel):
    def __init__(self, parent, text, kind="info", wraplength=1000):
        bg, fg = feedback_colors(kind)
        inset = SPACING["sm"]
        super().__init__(parent, text=text, fg_color=bg, text_color=fg, justify="left",
                         anchor="w", corner_radius=CORNER_RADIUS, wraplength=wraplength, padx=inset, pady=inset)
        wrap_label(self, inset=inset, maximum=wraplength)

    def set_message(self, text, kind="info"):
        bg, fg = feedback_colors(kind)
        self.configure(text=text, fg_color=bg, text_color=fg)


def info_banner(parent, text, kind="info", wraplength=1000):
    return AlertBanner(parent, text, kind, wraplength)
