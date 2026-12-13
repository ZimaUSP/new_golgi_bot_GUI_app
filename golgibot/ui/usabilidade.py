from datetime import datetime
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from golgibot.dados.usuarios import has_full_access
from golgibot.dados.conexao import DEMO_MODE
from golgibot.dados.demonstracao import prepare_usability_test_data
from golgibot.dados.usabilidade import list_usability_test_results, save_usability_test_result
from golgibot.exportacao import export_usability_test_results_csv, export_usability_test_results_pdf
from golgibot.ui.componentes import action_button, add_fixed_footer, form_entry, frame_base, layout_buttons, page_transition, pack_table
from golgibot.ui.tema import COLORS, PAGE_MARGIN, SPACING, configure_window, ctk_font, info_banner, make_card, wrap_label


def mostrar_dados_teste_preparados(resumo, *, parent=None):
    janela = ctk.CTkToplevel(parent)
    if parent is not None:
        janela.transient(parent)
    janela.bind("<Escape>", lambda _event: janela.destroy())
    janela.title("Dados preparados para teste de usabilidade")
    configure_window(janela, preferred=(980, 720), minimum=(320, 220))

    heading = ctk.CTkLabel(janela, text="Dados fictícios preparados para o teste",
                           font=ctk_font(janela, "section_title"), justify="left", anchor="w")
    heading.pack(fill="x", padx=PAGE_MARGIN, pady=(SPACING["md"], SPACING["xs"]))
    wrap_label(heading)
    info_banner(janela, "Use estes dados como referência durante a sessão de usabilidade.").pack(
        fill="x", padx=PAGE_MARGIN, pady=(0, SPACING["sm"])
    )

    txt = ctk.CTkTextbox(janela, wrap="word", font=ctk_font(janela, "body"), height=1, width=1)

    lines = []
    lines.append("RESUMO DA BASE CRIADA")
    lines.append(f"Medicamentos cadastrados: {resumo.get('medicines')}")
    lines.append(f"Unidades de estoque: {resumo.get('stock_units')}")
    lines.append(f"Prescrições no banco: {resumo.get('prescriptions')}")
    lines.append(f"Itens de prescrição: {resumo.get('items')}")
    lines.append(f"Prefixo de rodada: {resumo.get('barcodes_prefix')}")
    lines.append("")
    lines.append("DADOS ESTÁVEIS PARA AS TAREFAS DO FORMULÁRIO")
    for task in resumo.get("task_data", []):
        lines.append(f"{task.get('tarefa')}: {task.get('descricao')}")
        for item in task.get("dados", []):
            lines.append(f"  - {item}")
        lines.append("")
    lines.append("AMOSTRA DE CÓDIGOS DE BARRAS CRIADOS")
    for code in resumo.get("barcodes", [])[:40]:
        lines.append(f"- {code}")
    txt.insert("1.0", "\n".join(lines))
    txt.configure(state="disabled")

    btns = tk.Frame(janela, bg=COLORS["bg"])
    btns.pack(side="bottom", fill="x", padx=PAGE_MARGIN, pady=(SPACING["xs"], SPACING["md"]))
    action_button(btns, text="Fechar", command=janela.destroy).pack(side="left")
    txt.pack(fill="both", expand=True, padx=PAGE_MARGIN, pady=SPACING["sm"])


@page_transition(section="usability")
def mostrar_modo_teste(root, nusp):
    if not DEMO_MODE:
        return
    from golgibot.ui.usuarios import menu_tipo

    wrapper, footer = frame_base(root, "Modo teste de usabilidade", nusp)
    info_banner(
        wrapper,
        "Use esta tela como apoio do observador. O participante deve executar as tarefas no app principal; aqui você prepara os dados e registra tempo, erros, ajuda e percepção da interface.",
    ).pack(fill="x", pady=(0, SPACING["md"]))

    tarefas = [
        {
            "code": "T1",
            "title": "Encontrar prescrições do ciclo de 24h",
            "script": "Peça ao usuário para entrar no GolgiBot, abrir Prescrições / dispensação e encontrar as prescrições do ciclo diário. Observe se ele entende os botões Manhã, Tarde, Noite e Todos.",
            "dados": "Use as prescrições de teste criadas pelo botão Preparar dados de teste.",
        },
        {
            "code": "T2",
            "title": "Dispensar prescrição da manhã com mais de uma unidade",
            "script": "Peça ao usuário para abrir Dispensar manhã e dispensar a prescrição do Paciente Teste Manhã. Deve haver pelo menos um medicamento com quantidade 2, gerando dois campos de código de barras.",
            "dados": "Códigos de barras de teste começam com TEST-. Use códigos do medicamento correspondente exibidos após preparar os dados.",
        },
        {
            "code": "T3",
            "title": "Identificar erro de código de barras",
            "script": "Peça ao usuário para tentar usar um código de barras de outro medicamento ou um código inexistente. Verifique se a mensagem é clara e se o usuário sabe corrigir.",
            "dados": "Exemplo de código inexistente: CODIGO-ERRADO-001.",
        },
        {
            "code": "T4",
            "title": "Consultar estoque visual",
            "script": "Peça ao usuário para abrir Consultar estoque, interpretar a matriz, identificar quantidade em uma posição e clicar no quadrado para ver os detalhes.",
            "dados": "Verifique se ele entende as cores, quantidades e posição física sem explicação longa.",
        },
        {
            "code": "T5",
            "title": "Repor uma unidade no estoque",
            "script": "Peça ao usuário para repor uma unidade em um medicamento já cadastrado, preenchendo código de barras e validade futura. Depois peça para tentar uma validade vencida.",
            "dados": "Código sugerido: TESTE-REPOSICAO-[iniciais do participante]. Validade futura: 31/12/2027. Validade vencida para teste: 01/01/2020.",
        },
        {
            "code": "T6",
            "title": "Estornar medicamento dispensado",
            "script": "Após uma dispensação, peça ao usuário para estornar uma unidade e, se quiser, registrar uma observação. Observe se ele entende que a unidade volta ao estoque.",
            "dados": "Observação sugerida: Prescrição cancelada durante o turno.",
        },
        {
            "code": "T7",
            "title": "Gerar relatório PDF",
            "script": "Peça ao usuário para abrir Relatórios e rastreabilidade, aplicar um filtro por paciente ou usuário e gerar o PDF. Para operacional, confirme que só aparece PDF.",
            "dados": "Filtro sugerido: Paciente Teste. O farmacêutico pode filtrar por todos os usuários; o operacional deve ver apenas seus próprios eventos.",
        },
        {
            "code": "T8",
            "title": "Imprimir relatório de dispensação",
            "script": "Na tela de uma prescrição, peça para gerar o relatório impresso da dispensação com local de assinatura do funcionário que administrará os medicamentos.",
            "dados": "Verifique se paciente, usuário, medicamento e campo de assinatura estão claros.",
        },
    ]

    top = make_card(wrapper)
    top.pack(fill="x", pady=(0, SPACING["md"]))
    ctk.CTkLabel(top, text="Preparação dos dados", font=ctk_font(wrapper, "section_title"), text_color=COLORS["text"]).pack(anchor="w")
    ctk.CTkLabel(top, text="Como o app de prescrição não será testado com a farmácia, este botão cria prescrições e códigos de barras fictícios diretamente no banco local.", wraplength=SPACING["xxl"] * 7, justify="left", text_color=COLORS["muted"]).pack(anchor="w", pady=(4, 8))
    dados_var = tk.StringVar(value="Dados de teste ainda não preparados nesta sessão.")

    def preparar_dados():
        try:
            res = prepare_usability_test_data(observer_nusp=nusp)
            codigos = ", ".join(res.get("barcodes", [])[:10])
            if len(res.get("barcodes", [])) > 10:
                codigos += " ..."
            dados_var.set(
                f"Dados criados. Prefixo: {res['barcodes_prefix']} | Prescrições IDs: {res['prescriptions']} | Códigos: {codigos}"
            )
            messagebox.showinfo("Dados preparados", "Prescrições e códigos de barras de teste foram criados. Abra Prescrições / dispensação para executar as tarefas.")
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível preparar dados de teste.\n{erro}")

    action_button(top, text="Preparar dados de teste", command=preparar_dados).pack(anchor="w", pady=(2, 8))
    ctk.CTkLabel(top, textvariable=dados_var, wraplength=SPACING["xxl"] * 7, justify="left", text_color=COLORS["muted"]).pack(anchor="w")

    painel = tk.Frame(wrapper, bg=COLORS["bg"])
    painel.pack(fill="both", expand=True)

    esquerda = make_card(painel)
    esquerda.pack(fill="x", pady=4)
    direita = make_card(painel)
    direita.pack(fill="x", pady=4)
    direita.columnconfigure(1, weight=1)

    ctk.CTkLabel(esquerda, text="Roteiro de tarefas", font=ctk_font(wrapper, "section_title"), text_color=COLORS["text"]).pack(anchor="w", pady=(0, 6))
    lista = tk.Listbox(esquerda, height=8, width=1, exportselection=False)
    lista.pack(fill="x", pady=(0, 8))
    for t in tarefas:
        lista.insert(tk.END, f"{t['code']} - {t['title']}")
    tarefa_texto = ctk.CTkTextbox(esquerda, height=264, width=1, wrap="word")
    tarefa_texto.pack(fill="both", expand=True)

    def mostrar_tarefa(event=None):
        idxs = lista.curselection()
        if not idxs:
            return
        t = tarefas[idxs[0]]
        tarefa_texto.delete("1.0", tk.END)
        tarefa_texto.insert(tk.END, f"{t['code']} - {t['title']}\n\nO que pedir ao usuário:\n{t['script']}\n\nDados para o teste:\n{t['dados']}\n\nDurante a tarefa, não ensine o caminho imediatamente. Observe onde a pessoa procura, onde hesita e se as mensagens ajudam a corrigir erros.")

    lista.bind("<<ListboxSelect>>", mostrar_tarefa)
    lista.selection_set(0)
    mostrar_tarefa()

    ctk.CTkLabel(direita, text="Registro da tarefa", font=ctk_font(wrapper, "section_title"), text_color=COLORS["text"]).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

    ctk.CTkLabel(direita, text="Código do participante:").grid(row=1, column=0, sticky="w", pady=3)
    participante_entry = form_entry(direita, width=144)
    participante_entry.insert(0, "P01")
    participante_entry.grid(row=1, column=1, sticky="w", pady=3)

    ctk.CTkLabel(direita, text="Perfil:").grid(row=2, column=0, sticky="w", pady=3)
    perfil_combo = ttk.Combobox(direita, values=["Farmacêutico", "Operacional", "Outro"], state="readonly", width=18)
    perfil_combo.current(1)
    perfil_combo.grid(row=2, column=1, sticky="w", pady=3)

    status_var = tk.StringVar(value="Nenhuma tarefa em andamento.")
    ctk.CTkLabel(direita, textvariable=status_var, wraplength=SPACING["xxl"] * 7, justify="left", text_color=COLORS["primary"]).grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 8))

    task_state = {"start": None, "clicks": 0, "active": False}
    page = footer.master
    page.has_unsaved = lambda: task_state["active"]
    page.leave_message = "Há uma tarefa de usabilidade em andamento. Deseja descartá-la e sair?"

    def contar_clique(event=None):
        if task_state.get("active"):
            task_state["clicks"] += 1

    click_binding = root.bind("<Button-1>", contar_clique, add="+")
    def stop_counting(_event):
        # Em Python 3.11, unbind(sequence, id) remove também os demais callbacks da sequência.
        script = root.bind("<Button-1>")
        prefix = f'if {{"[{click_binding} '
        kept = "\n".join(line for line in script.splitlines() if not line.startswith(prefix))
        root.tk.call("bind", root._w, "<Button-1>", kept)
        root.deletecommand(click_binding)

    page.bind("<Destroy>", stop_counting, add="+")

    def iniciar_tarefa():
        if not lista.curselection():
            messagebox.showwarning("Selecione uma tarefa", "Selecione uma tarefa antes de iniciar.")
            return
        if not participante_entry.get().strip():
            messagebox.showwarning("Participante", "Informe um código anônimo para o participante, por exemplo P01.")
            return
        task_state["start"] = datetime.now()
        task_state["clicks"] = 0
        task_state["active"] = True
        status_var.set(f"Tarefa iniciada às {task_state['start'].strftime('%H:%M:%S')}. Peça ao usuário para executar no app e registre o resultado ao final.")

    def finalizar_tarefa():
        if not task_state.get("start"):
            messagebox.showwarning("Tarefa", "Inicie uma tarefa antes de salvar.")
            return
        idx = lista.curselection()[0]
        t = tarefas[idx]
        end = datetime.now()
        dur = round((end - task_state["start"]).total_seconds(), 1)
        try:
            save_usability_test_result(
                participant_code=participante_entry.get().strip(),
                participant_profile=perfil_combo.get(),
                task_code=t["code"],
                task_title=t["title"],
                start_time=task_state["start"].strftime("%Y-%m-%d %H:%M:%S"),
                end_time=end.strftime("%Y-%m-%d %H:%M:%S"),
                duration_seconds=dur,
                outcome=resultado_combo.get(),
                help_count=int(ajuda_spin.get()),
                error_count=int(erros_spin.get()),
                click_count=int(task_state.get("clicks", 0)),
                ease_score=int(facilidade_spin.get()),
                safety_score=int(seguranca_spin.get()),
                visual_comfort_score=int(conforto_spin.get()),
                confidence_score=int(confianca_spin.get()),
                notes=notas_text.get("1.0", tk.END).strip(),
                observer_nusp=nusp,
            )
            status_var.set(f"Resultado salvo: {t['code']} | duração {dur}s | cliques {task_state.get('clicks',0)}.")
            task_state["active"] = False
            task_state["start"] = None
            notas_text.delete("1.0", tk.END)
            carregar_resultados()
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível salvar o resultado.\n{erro}")

    controls = tk.Frame(direita, bg=COLORS["surface"])
    controls.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(0, 8))
    layout_buttons(controls, [
        action_button(controls, text="Iniciar tarefa", command=iniciar_tarefa),
        action_button(controls, text="Salvar resultado da tarefa", command=finalizar_tarefa, role="primary"),
    ])

    ctk.CTkLabel(direita, text="Resultado:").grid(row=5, column=0, sticky="w", pady=3)
    resultado_combo = ttk.Combobox(direita, values=["Concluiu sem ajuda", "Concluiu com ajuda", "Não concluiu", "Erro crítico / risco"], state="readonly", width=16)
    resultado_combo.current(0)
    resultado_combo.grid(row=5, column=1, sticky="w", pady=3)

    ctk.CTkLabel(direita, text="Pedidos de ajuda:").grid(row=6, column=0, sticky="w", pady=3)
    ajuda_spin = ttk.Spinbox(direita, from_=0, to=20, width=5)
    ajuda_spin.set(0)
    ajuda_spin.grid(row=6, column=1, sticky="w", pady=3)

    ctk.CTkLabel(direita, text="Erros/hesitações:").grid(row=7, column=0, sticky="w", pady=3)
    erros_spin = ttk.Spinbox(direita, from_=0, to=20, width=5)
    erros_spin.set(0)
    erros_spin.grid(row=7, column=1, sticky="w", pady=3)

    def spin(row, col, label):
        ctk.CTkLabel(direita, text=label).grid(row=row, column=col, sticky="w", padx=(0 if col==0 else 16, 4), pady=3)
        sp = ttk.Spinbox(direita, from_=1, to=5, width=5)
        sp.set(4)
        sp.grid(row=row, column=col+1, sticky="w", pady=3)
        return sp

    facilidade_spin = spin(8, 0, "Facilidade (1-5):")
    seguranca_spin = spin(9, 0, "Segurança percebida (1-5):")
    conforto_spin = spin(10, 0, "Conforto visual (1-5):")
    confianca_spin = spin(11, 0, "Confiança para uso (1-5):")

    ctk.CTkLabel(direita, text="Notas do observador / falas do usuário:").grid(row=12, column=0, columnspan=2, sticky="w", pady=(8, 3))
    notas_text = ctk.CTkTextbox(direita, height=144, width=1, wrap="word")
    notas_text.grid(row=13, column=0, columnspan=2, sticky="ew", pady=(0, 8))

    ctk.CTkLabel(direita, text="Perguntas rápidas ao final de cada tarefa: O que você esperava que acontecesse? A mensagem estava clara? A letra/cor cansou? Você se sentiria seguro fazendo isso em plantão?", wraplength=SPACING["xxl"] * 7, justify="left", text_color=COLORS["muted"]).grid(row=14, column=0, columnspan=2, sticky="w")

    resultados_frame = make_card(wrapper)
    resultados_frame.pack(fill="both", expand=True, pady=(12, 6))
    ctk.CTkLabel(resultados_frame, text="Resultados já registrados", font=ctk_font(wrapper, "section_title"), text_color=COLORS["text"]).pack(anchor="w", pady=(0, 6))
    cols = ("part", "perfil", "tarefa", "dur", "res", "ajuda", "erros", "cliques", "fac", "seg", "conf")
    tree = ttk.Treeview(resultados_frame, columns=cols, show="headings", height=8)
    for col, head, width in [
        ("part", "Participante", 110), ("perfil", "Perfil", 120), ("tarefa", "Tarefa", 80), ("dur", "Duração", 90),
        ("res", "Resultado", 160), ("ajuda", "Ajuda", 70), ("erros", "Erros", 70), ("cliques", "Cliques", 70),
        ("fac", "Facil.", 70), ("seg", "Seg.", 70), ("conf", "Conf.", 70),
    ]:
        tree.heading(col, text=head); tree.column(col, width=width)
    pack_table(tree)

    def carregar_resultados():
        for iid in tree.get_children():
            tree.delete(iid)
        for r in list_usability_test_results()[:30]:
            tree.insert("", "end", values=(r.get("participant_code"), r.get("participant_profile"), r.get("task_code"), r.get("duration_seconds"), r.get("outcome"), r.get("help_count"), r.get("error_count"), r.get("click_count"), r.get("ease_score"), r.get("safety_score"), r.get("confidence_score")))

    export_frame = tk.Frame(resultados_frame, bg=COLORS["surface"])
    export_frame.pack(fill="x", pady=8)

    def exportar_resultado(tipo):
        try:
            ext = ".pdf" if tipo == "pdf" else ".csv"
            filepath = filedialog.asksaveasfilename(defaultextension=ext, filetypes=[(tipo.upper(), f"*{ext}")])
            if not filepath:
                return
            saved = export_usability_test_results_pdf(filepath) if tipo == "pdf" else export_usability_test_results_csv(filepath)
            messagebox.showinfo("Exportado", f"Resultados salvos em:\n{saved}")
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível exportar.\n{erro}")

    actions = [action_button(export_frame, text="Exportar resultados em PDF", command=lambda: exportar_resultado("pdf"))]
    if has_full_access(nusp):
        actions.append(action_button(export_frame, text="Exportar resultados em CSV", command=lambda: exportar_resultado("csv")))
    layout_buttons(export_frame, actions)
    add_fixed_footer(footer, [("Voltar ao menu", lambda: menu_tipo(root, nusp))])
    carregar_resultados()
