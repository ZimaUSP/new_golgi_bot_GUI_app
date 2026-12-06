import tkinter as tk
from tkinter import ttk, messagebox

import customtkinter as ctk

from golgibot.dados.demonstracao import prepare_usability_test_data
from golgibot.dados.usuarios import add_user, check_user
from golgibot.ui.componentes import (
    Page, action_button, can_manage, form_entry, frame_base, light_button, page_transition,
    scrollable_content, session_page, track_changes,
)
from golgibot.ui.tema import COLORS, SPACING, ctk_font, make_card, wrap_label


@session_page(section="overview")
def menu_tipo(root, nusp, full_access):
    wrapper, _footer = frame_base(root, "Visão geral")
    shell = root._app_shell
    for group, routes in shell.groups:
        destinations = [route for route in routes if route.key != "overview" and (full_access or not route.admin)]
        if not destinations:
            continue
        card = make_card(wrapper)
        card.pack(fill="x", pady=(0, SPACING["sm"]))
        ctk.CTkLabel(card, text=group, font=ctk_font(card, "card_title")).pack(anchor="w")
        for route in destinations:
            light_button(card, route.title, lambda route=route: shell.open(route)).pack(
                fill="x", pady=(SPACING["xs"], 0))


def fazer_login(root, entrada_nusp, entrada_senha):
    nusp = entrada_nusp.get().strip()
    senha = entrada_senha.get().strip()
    if not nusp or not senha:
        messagebox.showerror("Erro", "Preencha NUSP e senha.")
        return
    if check_user(nusp, senha):
        from golgibot.ui.navegacao import iniciar_sessao
        iniciar_sessao(root, nusp)
    else:
        messagebox.showerror("Erro", "NUSP ou senha incorretos.")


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


@page_transition
def _mostrar_login(root):
    outer = Page(root, ends_session=True)
    content = scrollable_content(outer, centered=True)
    container = ctk.CTkFrame(content)
    container.pack(pady=8)
    form = ctk.CTkFrame(container, fg_color="transparent", border_width=0)
    form.pack(fill="x", padx=18, pady=16)
    ctk.CTkLabel(form, text="GolgiBot", text_color=COLORS["primary"],
                 font=ctk_font(form, "page_title")).pack(anchor="w")
    ctk.CTkLabel(form, text="Acesse com seu NUSP", text_color=COLORS["muted"],
                 font=ctk_font(form)).pack(anchor="w", pady=(0, 8))
    ctk.CTkLabel(form, text="NUSP").pack(anchor="w")
    entrada_usuario = form_entry(form, width=300)
    entrada_usuario.pack(fill="x", pady=(0, 6))
    ctk.CTkLabel(form, text="Senha").pack(anchor="w")
    entrada_senha = form_entry(form, show="*", width=300)
    entrada_senha.pack(fill="x", pady=(0, 10))
    def entrar():
        fazer_login(root, entrada_usuario, entrada_senha)

    login_button = action_button(form, text="Entrar", command=entrar, role="primary")
    login_button.pack(fill="x")
    entrada_usuario.bind("<Return>", lambda event: entrada_senha.focus_set())
    entrada_senha.bind("<Return>", lambda event: entrar())
    ctk.CTkLabel(form, text="Demonstração: 123/123 farmacêutico · 456/123 operacional",
                 text_color=COLORS["muted"], font=ctk_font(form, "small"), wraplength=300,
                 justify="left").pack(anchor="w", pady=(8, 0))

    def preparar_dados_login():
        from golgibot.ui.usabilidade import mostrar_dados_teste_preparados

        try:
            if not messagebox.askyesno(
                "Preparar dados de teste",
                "Esta ação cria/atualiza medicamentos, estoque e prescrições fictícias para o teste de usabilidade.\n\nDeseja continuar?"
            ):
                return
            resumo = prepare_usability_test_data()
            mostrar_dados_teste_preparados(resumo)
            messagebox.showinfo(
                "Dados de teste preparados",
                "Dados fictícios criados para teste.\n\n"
                f"Medicamentos: {resumo.get('medicines')}\n"
                f"Unidades de estoque: {resumo.get('stock_units')}\n"
                f"Prescrições: {resumo.get('prescriptions')}\n"
                f"Itens de prescrição: {resumo.get('items')}\n\n"
                "Uma janela com os dados das tarefas foi aberta para consulta."
            )
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível preparar os dados de teste.\n{erro}")

    prepare_button = action_button(form, text="Preparar dados fictícios para teste",
                                   command=preparar_dados_login)
    prepare_button.pack(fill="x", pady=(6, 0))
    ctk.CTkLabel(form, text="Use antes da sessão de teste de usabilidade.",
                 text_color=COLORS["muted"], font=ctk_font(form, "small")).pack(anchor="w")
    outer.initial_focus = entrada_usuario
