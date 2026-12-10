from sqlite3 import Error as DatabaseError
import tkinter as tk
from tkinter import ttk, messagebox

import customtkinter as ctk

from golgibot.dados.conexao import DEMO_MODE
from golgibot.dados.demonstracao import prepare_usability_test_data
from golgibot.dados.usuarios import add_user, check_user
from golgibot.ui.componentes import (
    Page, action_button, can_manage, form_entry, frame_base, page_transition,
    reveal_widget, scrollable_content, session_page, track_changes,
)
from golgibot.ui.dashboard import build_dashboard
from golgibot.ui.icones import load_icon
from golgibot.ui.tema import COLORS, ICON_SIZE, SPACING, ctk_font, make_card, wrap_label
from golgibot.ui.widgets import AlertBanner, Card, ConfirmationDialog, FormField, PageHeader, PrimaryButton, SecondaryButton


@session_page(section="overview")
def menu_tipo(root, nusp, full_access):
    wrapper, _footer = frame_base(root, "Visão geral", horizontal=False)
    return build_dashboard(wrapper, root._app_shell, full_access)


def fazer_login(root, nusp, senha):
    try:
        authenticated = check_user(nusp, senha)
    except DatabaseError:
        return "Não foi possível verificar o acesso agora. Tente novamente."
    if not authenticated:
        return "Número USP ou senha incorretos."
    from golgibot.ui.navegacao import iniciar_sessao
    iniciar_sessao(root, nusp)
    return None


@page_transition(section="users", require_full_access=True, primary_route=True)
def mostrar_cadastro_usuario(root, nusp):
    wrapper, footer = frame_base(root, "Gerenciar usuários")
    content = make_card(wrapper)
    content.pack(fill="x")
    intro = ctk.CTkLabel(content, text="Disponível para farmacêuticos / acesso total.",
                         text_color=COLORS["muted"], justify="left")
    intro.pack(fill="x", pady=(0, SPACING["sm"]))
    wrap_label(intro)
    campos = {}
    for label, key, show in [("Nome completo:", "nome", None), ("NUSP:", "nusp", None), ("Senha:", "senha", "*")]:
        ctk.CTkLabel(content, text=label).pack()
        entry = form_entry(content, show=show or "", width=260)
        entry.pack(pady=4)
        campos[key] = entry
    ctk.CTkLabel(content, text="Tipo de usuário:").pack()
    tipo_combo = ttk.Combobox(content, values=["1 - Farmacêutico / acesso total", "2 - Operacional"],
                              state="readonly", width=26)
    tipo_combo.current(1)
    tipo_combo.pack(pady=4)
    campos["usertype"] = tipo_combo
    saved = track_changes(footer, *(campos[name].get for name in ("nome", "nusp", "senha", "usertype")))
    footer.master.initial_focus = campos["nome"]

    def salvar():
        if not can_manage(root, nusp):
            return
        try:
            add_user(campos["nome"].get().strip(), campos["nusp"].get().strip(),
                     campos["senha"].get().strip(), int(tipo_combo.get().split(" - ", 1)[0]))
            saved()
            messagebox.showinfo("Sucesso", "Usuário criado com sucesso!", parent=root)
            menu_tipo(root, nusp)
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível criar o usuário.\n{erro}", parent=root)

    action_button(content, text="Salvar usuário", role="primary", command=salvar).pack(pady=SPACING["sm"])


def mostrar_login(root):
    shell = getattr(root, "_app_shell", None)
    if shell is not None:
        return shell.logout()
    return _mostrar_login(root)


def _institutional_panel(parent):
    panel = tk.Frame(parent, bg=COLORS["sidebar"])
    panel.grid_propagate(False)
    panel.rowconfigure(0, weight=1)
    panel.columnconfigure(0, weight=1)
    content = ctk.CTkFrame(panel, fg_color="transparent")
    content.grid(row=0, column=0, sticky="ew", padx=SPACING["xl"], pady=SPACING["lg"])
    for text, role, color in (
        ("GolgiBot", "card_title", "primary_light"),
        ("Sistema automatizado de dispensação", "page_title", "surface"),
        ("Hospital Universitário da Universidade de São Paulo", "body", "primary_light"),
    ):
        label = ctk.CTkLabel(content, text=text, font=ctk_font(content, role),
                             text_color=COLORS[color], anchor="w", justify="left")
        label.pack(fill="x", pady=(0, SPACING["sm"]))
        wrap_label(label)

    equipment = Card(content, fg_color=COLORS["sidebar_active"], border_color=COLORS["sidebar_active"])
    equipment.pack(fill="x", pady=(SPACING["lg"], 0))
    image = load_icon(equipment, "equipment", size=ICON_SIZE * 3, color=COLORS["primary_light"])
    ctk.CTkLabel(equipment.body, text="", image=image).pack(pady=SPACING["md"])
    return panel


def _demo_controls(parent, root, show_message):
    notice = AlertBanner(parent, "Modo de demonstração\n"
                        "Farmacêutico 123 / 123 · Operacional 456 / 123", kind="warning")
    notice.pack(fill="x", pady=(SPACING["md"], SPACING["sm"]))

    def prepare():
        from golgibot.ui.usabilidade import mostrar_dados_teste_preparados

        if not ConfirmationDialog.ask(
            root, "Preparar dados fictícios",
            "Deseja criar ou atualizar os dados de usabilidade no banco de demonstração?",
        ):
            return
        try:
            summary = prepare_usability_test_data()
        except (DatabaseError, RuntimeError):
            show_message("Não foi possível preparar os dados de demonstração.", "danger")
            return
        mostrar_dados_teste_preparados(summary)
        show_message("Dados fictícios preparados para o teste de usabilidade.", "success")

    SecondaryButton(parent, "Preparar dados fictícios", prepare).pack(fill="x")


@page_transition
def _mostrar_login(root):
    outer = Page(root, ends_session=True)
    institutional = _institutional_panel(outer)
    auth = tk.Frame(outer, bg=COLORS["background"])
    auth.pack(side="right", fill="both", expand=True)
    auth.grid_propagate(False)

    def resize_layout(event):
        scale = ctk.ScalingTracker.get_widget_scaling(root)
        wide = event.width >= 780 * scale and event.height >= 400 * scale
        if wide:
            institutional.configure(width=round(event.width * 0.42))
            if not institutional.winfo_manager():
                institutional.pack(side="left", fill="y", before=auth)
        elif not wide and institutional.winfo_manager():
            institutional.pack_forget()

    outer.bind("<Configure>", resize_layout)

    content = scrollable_content(auth, centered=True, padx=SPACING["lg"])
    content.columnconfigure(0, weight=1)
    card = Card(content)
    card.grid(row=0, column=0, sticky="ew")

    def fit_form(event):
        scale = ctk.ScalingTracker.get_widget_scaling(root)
        inset = max(0, (event.width - 2 * SPACING["lg"] - round(408 * scale)) // 2)
        card.grid_configure(padx=inset)

    content.bind("<Configure>", fit_form, add="+")
    form = card.body
    PageHeader(form, "Bem-vindo", "Acesso restrito a usuários autorizados.").pack(
        fill="x", pady=(0, SPACING["md"]))
    username = FormField(form, "Número USP")
    username.pack(fill="x", pady=(0, SPACING["sm"]))
    password = FormField(form, "Senha", show="*")
    password.pack(fill="x")

    def toggle_password():
        hidden = bool(password.entry.cget("show"))
        password.entry.configure(show="" if hidden else "*")
        toggle.configure(text="Ocultar senha" if hidden else "Mostrar senha")

    toggle = SecondaryButton(form, "Mostrar senha", toggle_password)
    toggle.pack(anchor="e", pady=(SPACING["xs"], SPACING["md"]))
    feedback = AlertBanner(form, "", kind="danger")

    def show_message(text, kind):
        feedback.set_message(text, kind)
        feedback.pack(fill="x", before=toggle, pady=(SPACING["xs"], 0))
        feedback.update_idletasks()
        reveal_widget(feedback)

    def enter(_event=None):
        nusp, senha = username.get().strip(), password.get().strip()
        feedback.pack_forget()
        username.set_error(None if nusp else "Informe seu Número USP.")
        password.set_error(None if senha else "Informe sua senha.")
        if not nusp or not senha:
            (username if not nusp else password).entry.focus_set()
        else:
            error = fazer_login(root, nusp, senha)
            if error is not None:
                if not password.entry.cget("show"):
                    toggle_password()
                password.entry.focus_set()
                show_message(error, "danger")
        return "break"

    submit = PrimaryButton(form, "Entrar no sistema", enter)
    submit.pack(fill="x")
    for field in (username, password):
        field.entry.bind("<Return>", enter, add="+")
    if DEMO_MODE:
        _demo_controls(form, root, show_message)
    outer.initial_focus = username.entry
