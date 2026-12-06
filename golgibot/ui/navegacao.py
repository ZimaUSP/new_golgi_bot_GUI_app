"""Estrutura compartilhada da sessão autenticada do GolgiBot."""

from contextlib import contextmanager
from dataclasses import dataclass
import tkinter as tk
from tkinter import messagebox
from typing import Callable

from golgibot.dados.usuarios import has_full_access
from golgibot.ui.componentes import ActionButton, scrollable_content
from golgibot.ui.icones import load_icon
from golgibot.ui.tema import COLORS, PAGE_MARGIN, SPACING, ctk_font, plain_label, tk_font


@dataclass(frozen=True)
class Route:
    key: str
    title: str
    icon: str
    open: Callable
    admin: bool = False


def _routes(full_access):
    from golgibot.ui.dispensacao import mostrar_prescricoes
    from golgibot.ui.equipamento import mostrar_configuracoes_equipamento
    from golgibot.ui.estoque import cadastrar_medicamento, gerenciar_estoque, mostrar_estoque
    from golgibot.ui.relatorios import mostrar_relatorios
    from golgibot.ui.usuarios import menu_tipo, mostrar_cadastro_usuario

    operations = (
        Route("overview", "Visão geral", "overview", menu_tipo),
        Route("prescriptions", "Prescrições e dispensação", "clipboard", mostrar_prescricoes),
        Route("restock", "Repor estoque", "restock", gerenciar_estoque),
        Route("stock", "Consultar estoque", "archive", mostrar_estoque),
        Route("medicine", "Cadastrar medicamento", "medicine", cadastrar_medicamento, admin=True),
        Route("reports", "Relatórios" if full_access else "Meus relatórios", "chart", mostrar_relatorios),
    )
    groups = [("Operações", tuple(route for route in operations if full_access or not route.admin))]
    if full_access:
        groups.append(("Administração", (
            Route("users", "Gerenciar usuários", "users", mostrar_cadastro_usuario, admin=True),
            Route("equipment", "Configurações do equipamento", "equipment", mostrar_configuracoes_equipamento, admin=True),
        )))
    return groups


class AppShell(tk.Frame):
    def __init__(self, root, nusp):
        super().__init__(root, bg=COLORS["background"])
        self.root = root
        self.nusp = nusp
        self.full_access = has_full_access(nusp)
        self.current_page = None
        self.active_section = None
        self._transitioning = False
        self._compact = None
        self._buttons = {}
        self._navigation_labels = []

        self.columnconfigure(1, weight=1)
        self.rowconfigure(1, weight=1)
        self.sidebar = tk.Frame(self, bg=COLORS["sidebar"])
        self.sidebar.grid(row=0, column=0, rowspan=3, sticky="nsew")
        self.sidebar.grid_propagate(False)

        header = tk.Frame(self, bg=COLORS["surface"])
        header.grid(row=0, column=1, sticky="ew")
        header.columnconfigure(0, weight=1)
        self._heading = plain_label(header, font=tk_font(header, "section_title"), justify="left", anchor="w")
        self._heading.grid(row=0, column=0, sticky="ew", padx=PAGE_MARGIN, pady=(SPACING["sm"], 0))
        self._heading.bind("<Configure>", lambda event: self._heading.configure(wraplength=event.width))
        role = "Farmacêutico" if self.full_access else "Operacional"
        plain_label(header, text=f"NUSP {nusp}  ·  {role}", fg=COLORS["text_secondary"],
                    font=tk_font(header, "small"), anchor="w").grid(
            row=1, column=0, sticky="ew", padx=PAGE_MARGIN, pady=(0, SPACING["sm"]))

        self.content = tk.Frame(self, bg=COLORS["background"])
        self.content.grid(row=1, column=1, sticky="nsew")
        self._hint = tk.StringVar(master=self, value="")
        plain_label(self, textvariable=self._hint, font=tk_font(self, "small"),
                    fg=COLORS["text_secondary"], anchor="w", padx=PAGE_MARGIN).grid(
            row=2, column=1, sticky="ew")

        self._brand = plain_label(self.sidebar, text="GolgiBot", fg=COLORS["surface"],
                                  font=tk_font(self.sidebar, "section_title"), anchor="w")
        self._brand.grid(row=0, column=0, sticky="ew", padx=SPACING["sm"], pady=SPACING["sm"])
        navigation = scrollable_content(self.sidebar, background=COLORS["sidebar"],
                                        padx=SPACING["xs"], pady=SPACING["xs"])
        self.groups = _routes(self.full_access)
        for group, routes in self.groups:
            label = plain_label(navigation, text=group, fg=COLORS["primary_light"],
                                font=tk_font(navigation, "small"), anchor="w")
            label.pack(fill="x", padx=SPACING["xs"], pady=SPACING["xs"])
            self._navigation_labels.append((label, group))
            for route in routes:
                button = self._make_button(navigation, route.title, route.icon, lambda route=route: self.open(route))
                button.pack(fill="x", pady=(0, SPACING["xs"]))
                self._buttons[route.key] = (button, route.title)

        exit_button = self._make_button(self.sidebar, "Sair", "logout", self.logout)
        exit_button.grid(row=2, column=0, sticky="ew", padx=SPACING["xs"], pady=SPACING["sm"])
        self._buttons["logout"] = (exit_button, "Sair")
        self._resize(root.winfo_width())
        self.bind("<Configure>", lambda event: self._resize(event.width))

    def _make_button(self, parent, text, icon, command):
        button = ActionButton(parent, text, command, width=1, anchor="w",
                              image=load_icon(parent, icon, color=COLORS["surface"]),
                              fg_color=COLORS["sidebar"], hover_color=COLORS["sidebar_active"],
                              text_color=COLORS["surface"], border_width=0, font=ctk_font(parent, "small"))
        tk.Frame.configure(button, highlightbackground=COLORS["sidebar"], highlightcolor=COLORS["surface"])
        for event in ("<FocusIn>", "<Enter>"):
            tk.Frame.bind(button, event, lambda _event: self._hint.set(text), add="+")
        for event in ("<FocusOut>", "<Leave>"):
            tk.Frame.bind(button, event, lambda _event: self._hint.set(""), add="+")
        return button

    def _resize(self, width):
        # A navegação compacta preserva espaço para os formulários existentes.
        scale = self.winfo_fpixels("1i") / 96
        compact = width < round(740 * scale)
        if compact == self._compact:
            return
        self._compact = compact
        self.sidebar.configure(width=round((68 if compact else 248) * scale))
        self._brand.configure(text="GB" if compact else "GolgiBot")
        for label, group in self._navigation_labels:
            label.configure(text="" if compact else group)
        for button, text in self._buttons.values():
            button.configure(text="" if compact else text, anchor="center" if compact else "w")

    def open(self, route):
        if route.admin and not self.full_access:
            return
        if self.active_section == route.key and self.current_page is not None:
            # Um clique no destino já aberto não reinicia o formulário.
            if getattr(self.current_page, "primary_route", False):
                return
        route.open(self.root, self.nusp)

    def show(self, page, section):
        if section != self.active_section:
            if self.active_section in self._buttons:
                self._buttons[self.active_section][0].configure(fg_color=COLORS["sidebar"])
            if section in self._buttons:
                self._buttons[section][0].configure(fg_color=COLORS["sidebar_active"])
            self.active_section = section
        self.current_page = page
        if isinstance(page.title, tk.Variable):
            self._heading.configure(textvariable=page.title)
        else:
            self._heading.configure(textvariable="", text=page.title)

    @contextmanager
    def transition(self):
        if self._transitioning or self.tk.call("grab", "current", self._w):
            yield False
            return
        self._transitioning = True
        try:
            page = self.current_page
            if page is not None and page.has_unsaved is not None and page.has_unsaved():
                confirmed = messagebox.askyesno(
                    "Confirmar saída da página",
                    page.leave_message or "Há alterações não salvas. Deseja sair e descartar essas alterações?",
                    parent=self.root, default=messagebox.NO,
                )
                if not confirmed:
                    yield False
                    return
            yield True
        finally:
            self._transitioning = False

    def logout(self):
        from golgibot.ui.usuarios import mostrar_login

        with self.transition() as allowed:
            if allowed:
                self.root._app_shell = None
                self.destroy()
                mostrar_login(self.root)

    def close_app(self):
        with self.transition() as allowed:
            if allowed:
                self.root.destroy()


def iniciar_sessao(root, nusp):
    from golgibot.ui.componentes import Page

    previous = tuple(root.winfo_children())
    shell = AppShell(root, nusp)
    root._app_shell = shell
    try:
        root.rowconfigure(0, weight=1)
        root.columnconfigure(0, weight=1)
        shell.grid(row=0, column=0, sticky="nsew")
        shell.open(shell.groups[0][1][0])
    except Exception:
        root._app_shell = None
        shell.destroy()
        raise
    for child in previous:
        if isinstance(child, (Page, tk.Toplevel)):
            child.destroy()
    shell._buttons["overview"][0].focus_set()


def close_window(root):
    shell = getattr(root, "_app_shell", None)
    if shell is None:
        root.destroy()
    else:
        shell.close_app()
