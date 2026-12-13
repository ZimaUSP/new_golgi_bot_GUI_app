from pathlib import Path
from sqlite3 import Error as DatabaseError
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image

from golgibot.dados.conexao import DEMO_MODE
from golgibot.dados.demonstracao import prepare_usability_test_data
from golgibot.dados.usuarios import add_user, check_user
from golgibot.ui.componentes import (
    ActionButton, Page, can_manage, frame_base, layout_buttons, page_transition,
    reveal_widget, scrollable_content, session_page, track_changes,
)
from golgibot.ui.dashboard import build_dashboard
from golgibot.ui.icones import load_icon
from golgibot.ui.tema import BORDER_WIDTH, COLORS, ICON_SIZE, SPACING, ctk_font, wrap_label
from golgibot.ui.widgets import AlertBanner, Card, ConfirmationDialog, FormField, PageHeader, PrimaryButton, SecondaryButton, SectionHeader, SelectField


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
    wrapper, footer = frame_base(root, "Gerenciar usuários", horizontal=False)
    card = Card(wrapper)
    card.pack(fill="x")
    SectionHeader(card.body, "Cadastro de usuário").pack(fill="x")
    name = FormField(card.body, "Nome completo", width=1)
    number = FormField(card.body, "Número USP", width=1)
    password = FormField(card.body, "Senha", show="*", width=1)
    profile = SelectField(card.body, "Tipo de usuário", ("1 - Farmacêutico / acesso total", "2 - Operacional"))
    profile.combo.current(1)
    for field in (name, number, password, profile):
        field.pack(fill="x", pady=(SPACING["sm"], 0))
    saved = track_changes(footer, name.get, number.get, password.get, profile.get)
    footer.master.initial_focus = name.entry

    def salvar():
        if not can_manage(root, nusp):
            return
        try:
            add_user(name.get().strip(), number.get().strip(), password.get().strip(),
                     int(profile.get().split(" - ", 1)[0]))
            saved()
            messagebox.showinfo("Sucesso", "Usuário criado com sucesso!", parent=root)
            menu_tipo(root, nusp)
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível criar o usuário.\n{erro}", parent=root)

    footer.grid(row=2, column=0, sticky="ew")
    layout_buttons(footer, [PrimaryButton(footer, "Salvar usuário", salvar)])


def mostrar_login(root):
    shell = getattr(root, "_app_shell", None)
    if shell is not None:
        return shell.logout()
    return _mostrar_login(root)


def _institutional_panel(parent):
    panel = tk.Frame(parent, bg=COLORS["sidebar"])
    panel.grid_propagate(False)
    panel.rowconfigure(1, weight=1)
    panel.columnconfigure(0, weight=1)

    brand = tk.Frame(panel, bg=COLORS["sidebar"])
    brand.grid(row=0, column=0, sticky="ew", padx=SPACING["xl"], pady=(SPACING["xl"], 0))
    robot = load_icon(brand, "robot", size=ICON_SIZE * 2, color=COLORS["primary_light"])
    ctk.CTkLabel(brand, text="GolgiBot", image=robot, compound="left",
                 font=ctk_font(brand, "page_title"), text_color=COLORS["surface"]).pack(side="left")

    with Image.open(Path(__file__).resolve().parents[1] / "assets" / "login-dispenser-diagram.png") as file:
        illustration = file.copy()
    image = ctk.CTkImage(light_image=illustration, size=(1, 1))
    hero = ctk.CTkLabel(panel, text="", image=image, width=1, height=1)
    hero.grid(row=1, column=0, padx=SPACING["xl"], pady=SPACING["md"])

    details = tk.Frame(panel, bg=COLORS["sidebar"])
    details.grid(row=2, column=0, sticky="ew", padx=SPACING["xl"], pady=(0, SPACING["xl"]))
    for text, role, color, separated in (
        ("Sistema automatizado de dispensação", "page_title", "surface", False),
        ("Tecnologia para a gestão e rastreabilidade de medicamentos.", "body", "primary_light", False),
        ("Hospital Universitário da Universidade de São Paulo", "body", "primary_light", True),
    ):
        if separated:
            tk.Frame(details, height=BORDER_WIDTH, bg=COLORS["sidebar_divider"]).pack(
                fill="x", pady=(SPACING["xs"], SPACING["sm"]))
        label = ctk.CTkLabel(details, text=text, font=ctk_font(details, role),
                             text_color=COLORS[color], anchor="w", justify="left")
        label.pack(fill="x", pady=(0, SPACING["sm"]))
        wrap_label(label)

    def fit_illustration(_event):
        scale = ctk.ScalingTracker.get_widget_scaling(panel.winfo_toplevel())
        aspect = illustration.width / illustration.height
        padding = 2 * (SPACING["xl"] + SPACING["md"])
        free_height = panel.winfo_height() - brand.winfo_reqheight() - details.winfo_reqheight() - padding
        width = max(1, int(min((panel.winfo_width() - 2 * SPACING["xl"]) / scale,
                               free_height * aspect / scale, SPACING["xxl"] * 12)))
        size = (width, max(1, int(width / aspect)))
        if size != image.cget("size"):
            # Limpa as versões anteriores durante o redimensionamento da janela.
            image.configure(light_image=illustration, size=size)

    for region in (panel, details):
        region.bind("<Configure>", fit_illustration, add="+")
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
        mostrar_dados_teste_preparados(summary, parent=root)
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
            institutional.configure(width=round(event.width * 0.44))
            if not institutional.winfo_manager():
                institutional.pack(side="left", fill="y", before=auth)
        elif not wide and institutional.winfo_manager():
            institutional.pack_forget()

    outer.bind("<Configure>", resize_layout)

    content = scrollable_content(auth, centered=True, padx=SPACING["lg"])
    content.columnconfigure(0, weight=1)
    form = tk.Frame(content, bg=COLORS["background"])
    form.grid(row=0, column=0, sticky="ew")

    def fit_form(event):
        scale = ctk.ScalingTracker.get_widget_scaling(root)
        available = event.width - 2 * SPACING["lg"]
        target = min(round(760 * scale), max(round(580 * scale), round(available * 0.82)))
        inset = max(0, (available - target) // 2)
        if int(form.grid_info()["padx"]) != inset:
            form.grid_configure(padx=inset)

    content.bind("<Configure>", fit_form, add="+")
    PageHeader(form, "Bem-vindo", "Acesse sua conta para continuar.").pack(
        fill="x", pady=(0, SPACING["lg"]))
    field_height = SPACING["xxl"] + SPACING["sm"]
    username = FormField(form, "Número USP", placeholder_text="Digite seu NUSP", height=field_height, width=1)
    username.pack(fill="x", pady=(0, SPACING["md"]))
    password = FormField(form, "Senha", placeholder_text="Digite sua senha", show="*", height=field_height, width=1)
    password.pack(fill="x")

    for field, icon in ((username, "login-user"), (password, "login-lock")):
        row = field.entry.master
        ctk.CTkLabel(row, text="", image=load_icon(row, icon, color=COLORS["text_secondary"]),
                     width=ICON_SIZE).pack(side="left", padx=(0, SPACING["sm"]))

    password_hidden = True

    def toggle_password():
        nonlocal password_hidden
        password_hidden = not password_hidden
        password.entry.configure(show="*" if password_hidden else "")
        toggle.configure(text="")

    row = password.entry.master
    toggle = ActionButton(row, "", toggle_password, width=1, height=field_height - 2 * BORDER_WIDTH,
                          image=load_icon(row, "login-eye", color=COLORS["text_secondary"]),
                          fg_color=COLORS["surface"], hover_color=COLORS["primary_light"])
    toggle.pack(side="right", before=password.entry, padx=(SPACING["xs"], 0))
    feedback = AlertBanner(form, "", kind="danger")

    def show_message(text, kind):
        feedback.set_message(text, kind)
        feedback.pack(fill="x", before=submit, pady=(SPACING["sm"], 0))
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
                if not password_hidden:
                    toggle_password()
                password.entry.focus_set()
                show_message(error, "danger")
        return "break"

    submit = PrimaryButton(form, "Entrar no sistema", enter, height=field_height - 2 * BORDER_WIDTH)
    submit.pack(fill="x", pady=(SPACING["md"], 0))
    tk.Frame(form, height=BORDER_WIDTH, bg=COLORS["border"]).pack(fill="x", pady=SPACING["lg"])
    ctk.CTkLabel(form, text="Acesso restrito a usuários autorizados", compound="left",
                 image=load_icon(form, "login-shield", color=COLORS["text_secondary"]),
                 text_color=COLORS["text_secondary"], font=ctk_font(form, "body")).pack(fill="x")
    for field in (username, password):
        field.entry.bind("<Return>", enter, add="+")
    if DEMO_MODE:
        _demo_controls(form, root, show_message)
    outer.initial_focus = username.entry
