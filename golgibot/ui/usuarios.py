import tkinter as tk
from tkinter import ttk, messagebox

from golgibot.dados.demonstracao import prepare_usability_test_data
from golgibot.dados.usuarios import add_user, check_user, has_full_access
from golgibot.ui.componentes import add_fixed_footer, frame_base, limpar_tela, scrollable_content
from golgibot.ui.tema import COLORS, info_banner, make_card


def menu_tipo(root, nusp):
    if has_full_access(nusp):
        menu_farmaceutico(root, nusp)
    else:
        menu_operacional(root, nusp)


def _menu_common(root, nusp, titulo, botoes):
    wrapper = frame_base(root, titulo, nusp)
    perfil = "Farmacêutico / acesso total" if has_full_access(nusp) else "Operacional"
    banner = info_banner(wrapper, f"Perfil ativo: {perfil}. Escolha uma tarefa principal para continuar.")
    banner.pack(fill="x", pady=(0, 8))

    grid = tk.Frame(wrapper, bg=COLORS["bg"])
    grid.pack(anchor="w", fill="x")
    descricoes = {
        "Prescrições / dispensação": "Abrir prescrições por turno, validar códigos de barras e gerar relatório impresso.",
        "Cadastro de tipos de medicamentos": "Cadastrar o tipo, posição física e estoque mínimo.",
        "Gerenciamento de estoque / reestocagem": "Inserir novas unidades físicas por código de barras e validade.",
        "Consultar estoque": "Ver a matriz visual, quantidades e alertas de reposição.",
        "Relatórios e rastreabilidade": "Filtrar transações por paciente, medicamento ou usuário.",
        "Meus relatórios e rastreabilidade": "Consultar suas próprias movimentações registradas.",
        "Gerenciamento de usuários": "Cadastrar usuários e permissões do protótipo.",
    }
    task_colors = {
        "Prescrições / dispensação": ("#DCECF3", "#256A8A"),
        "Cadastro de tipos de medicamentos": ("#EEF2F6", "#40515E"),
        "Gerenciamento de estoque / reestocagem": ("#DDEFE5", "#2F7D51"),
        "Consultar estoque": ("#E7F4EA", "#2F7D51"),
        "Relatórios e rastreabilidade": ("#E8E2F3", "#5B4B8A"),
        "Meus relatórios e rastreabilidade": ("#E8E2F3", "#5B4B8A"),
        "Gerenciamento de usuários": ("#FFF3CD", "#8A5A00"),
    }
    cards = []
    for texto, comando in botoes:
        bg_soft, fg_main = task_colors.get(texto, (COLORS["surface"], COLORS["text"]))
        card = tk.Frame(grid, bg=bg_soft, padx=12, pady=8, highlightbackground=COLORS["border"], highlightthickness=1)
        button = tk.Button(card, text=texto, fg=fg_main, bg=bg_soft, activebackground=COLORS["surface_2"],
                           anchor="w", justify="left", command=comando)
        button.pack(fill="x")
        description = descricoes.get(texto)
        if description:
            tk.Label(card, text=description, fg=COLORS["text"], bg=bg_soft, justify="left", anchor="w").pack(
                fill="x", padx=14, pady=(0, 4)
            )
        cards.append(card)

    def resize_menu(event):
        columns = 2 if event.width >= 680 else 1
        card_text_width = max(1, event.width // columns - 66)
        banner.configure(wraplength=max(1, event.width - 24))
        grid.columnconfigure(0, weight=1, uniform="menu")
        grid.columnconfigure(1, weight=1 if columns == 2 else 0, uniform="menu" if columns == 2 else "")
        for index, card in enumerate(cards):
            row, column = divmod(index, columns)
            card.grid(row=row, column=column, sticky="nsew", padx=4, pady=4)
            for widget in card.winfo_children():
                widget.configure(wraplength=card_text_width)

    grid.bind("<Configure>", resize_menu)
    add_fixed_footer(wrapper, [("Sair", lambda: mostrar_login(root))])


def menu_farmaceutico(root, nusp):
    from golgibot.ui.dispensacao import mostrar_prescricoes
    from golgibot.ui.equipamento import mostrar_calibracao, mostrar_portas
    from golgibot.ui.estoque import cadastrar_medicamento, gerenciar_estoque, mostrar_estoque
    from golgibot.ui.relatorios import mostrar_relatorios

    _menu_common(root, nusp, "Menu - Farmacêutico", [
        ("Prescrições / dispensação", lambda: mostrar_prescricoes(root, nusp)),
        ("Cadastro de tipos de medicamentos", lambda: cadastrar_medicamento(root, nusp)),
        ("Gerenciamento de estoque / reestocagem", lambda: gerenciar_estoque(root, nusp)),
        ("Consultar estoque", lambda: mostrar_estoque(root, nusp)),
        ("Relatórios e rastreabilidade", lambda: mostrar_relatorios(root, nusp)),
        ("Gerenciamento de usuários", lambda: abrir_cadastro_usuario(root, nusp)),
        ("Seleção de porta serial", lambda: mostrar_portas(root, nusp)),
        ("Calibração de coordenadas", lambda: mostrar_calibracao(root, nusp)),
    ])


def menu_operacional(root, nusp):
    from golgibot.ui.dispensacao import mostrar_prescricoes
    from golgibot.ui.estoque import gerenciar_estoque, mostrar_estoque
    from golgibot.ui.relatorios import mostrar_relatorios

    _menu_common(root, nusp, "Menu - Operacional", [
        ("Prescrições / dispensação", lambda: mostrar_prescricoes(root, nusp)),
        ("Gerenciamento de estoque / reestocagem", lambda: gerenciar_estoque(root, nusp)),
        ("Consultar estoque", lambda: mostrar_estoque(root, nusp)),
        ("Meus relatórios e rastreabilidade", lambda: mostrar_relatorios(root, nusp)),
    ])


def fazer_login(root, entrada_nusp, entrada_senha):
    nusp = entrada_nusp.get().strip()
    senha = entrada_senha.get().strip()
    if not nusp or not senha:
        messagebox.showerror("Erro", "Preencha NUSP e senha.")
        return
    if check_user(nusp, senha):
        menu_tipo(root, nusp)
    else:
        messagebox.showerror("Erro", "NUSP ou senha incorretos.")


def salvar_usuario(entrada_nome, entrada_nusp, entrada_senha, entrada_usertype, janela_cadastro):
    try:
        add_user(entrada_nome.get().strip(), entrada_nusp.get().strip(), entrada_senha.get().strip(), int(str(entrada_usertype.get()).split(" - ")[0]))
        messagebox.showinfo("Sucesso", "Usuário criado com sucesso!")
        janela_cadastro.destroy()
    except Exception as erro:
        messagebox.showerror("Erro", f"Não foi possível criar o usuário.\n{erro}")


def abrir_cadastro_usuario(root=None, nusp=None):
    janela = tk.Toplevel()
    janela.title("Cadastrar novo usuário")
    janela.geometry("430x360")
    tk.Label(janela, text="Cadastro de novo usuário", font=("Arial", 16, "bold")).pack(pady=16)
    tk.Label(janela, text="Disponível apenas para farmacêuticos / acesso total.", fg="#555").pack(pady=(0, 8))
    campos = {}
    for label, key, show in [("Nome completo:", "nome", None), ("NUSP:", "nusp", None), ("Senha:", "senha", "*")]:
        tk.Label(janela, text=label).pack()
        entry = tk.Entry(janela, show=show) if show else tk.Entry(janela)
        entry.pack(pady=4)
        campos[key] = entry
    tk.Label(janela, text="Tipo de usuário:").pack()
    tipo_combo = ttk.Combobox(janela, values=["1 - Farmacêutico / acesso total", "2 - Operacional"], state="readonly", width=32)
    tipo_combo.current(1)
    tipo_combo.pack(pady=4)
    campos["usertype"] = tipo_combo
    tk.Label(janela, text="Farmacêutico: pode cadastrar tipos e usuários. Operacional: todas as outras funções.", fg="#555", wraplength=360).pack(pady=4)
    tk.Button(janela, text="Salvar usuário", command=lambda: salvar_usuario(campos["nome"], campos["nusp"], campos["senha"], campos["usertype"], janela)).pack(pady=14)


def mostrar_login(root):
    from golgibot.ui.usabilidade import mostrar_dados_teste_preparados

    limpar_tela(root)
    outer = tk.Frame(root, bg=COLORS["bg"])
    outer.pack(fill="both", expand=True)
    content = scrollable_content(outer)
    container = make_card(content, padx=18, pady=18)
    container.pack()
    tk.Label(container, text="GolgiBot", font=("Arial", 32, "bold"), fg=COLORS["primary"], bg=COLORS["surface"]).pack(pady=(0, 6))
    tk.Label(container, text="Protótipo de apoio à dispensação de medicamentos", fg=COLORS["muted"], bg=COLORS["surface"], font=("Arial", 14), wraplength=360).pack(pady=(0, 20))
    tk.Label(container, text="NUSP", bg=COLORS["surface"], fg=COLORS["text"], font=("Arial", 13, "bold")).pack(anchor="w")
    entrada_usuario = tk.Entry(container, width=34)
    entrada_usuario.pack(pady=(4, 12), ipady=5)
    tk.Label(container, text="Senha", bg=COLORS["surface"], fg=COLORS["text"], font=("Arial", 13, "bold")).pack(anchor="w")
    entrada_senha = tk.Entry(container, show="*", width=34)
    entrada_senha.pack(pady=(4, 12), ipady=5)
    tk.Button(container, text="Entrar", width=25, command=lambda: fazer_login(root, entrada_usuario, entrada_senha)).pack(pady=12)
    tk.Label(container, text="Demos: 123/123 farmacêutico | 456/123 operacional", fg=COLORS["muted"], bg=COLORS["surface"], font=("Arial", 11)).pack(pady=(14, 8))

    def preparar_dados_login():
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

    tk.Button(
        container,
        text="Preparar dados fictícios para teste",
        width=32,
        command=preparar_dados_login
    ).pack(pady=(8, 0))
    tk.Label(
        container,
        text="Use este botão apenas antes da sessão de teste; ele não faz parte do fluxo operacional real.",
        fg=COLORS["muted"], bg=COLORS["surface"], font=("Arial", 10), wraplength=360, justify="center"
    ).pack(pady=(6, 0))
