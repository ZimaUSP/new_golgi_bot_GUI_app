import os
import tempfile
import webbrowser
from pathlib import Path 
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime, timedelta
import serial.tools.list_ports

from database import (
    create_tables,
    seed_demo_data,
    add_user,
    check_user,
    check_usertype,
    has_full_access,
    list_users,
    add_medicine_type,
    update_medicine_type,
    deactivate_medicine_type,
    list_medicines,
    list_occupied_positions,
    get_stock_summary_by_position,
    list_stock_units_for_medicine,
    add_stock_unit,
    parse_qrcode_payload,
    list_stock_units,
    get_stock_unit_by_qrcode,
    get_prescriptions,
    get_prescription_items,
    save_dispensation,
    export_events_csv,
    export_events_html,
    export_events_pdf,
    get_events,
    normalize_expiration_date,
    get_item_dispensed_count,
    shift_label,
    list_active_dispensations_for_prescription,
    reverse_dispensation,
    export_dispensation_report_pdf,
    prepare_usability_test_data,
    save_usability_test_result,
    list_usability_test_results,
    export_usability_test_results_csv,
    export_usability_test_results_pdf,
    get_setting, set_setting, migrate_legacy_port,
    get_coordinates, set_coordinates, list_coordinates, populate_default_coordinates,
)

APP_TITLE = "Golgi - Protótipo de Dispensação HU-USP"

from ui_theme import COLORS, apply_theme, make_card, info_banner, section_title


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
        perfil = "Farmacêutico" if usuario_tem_acesso_total(nusp) else "Operacional"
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


def _open_file_for_printing(filepath):
    """Abre o relatório gerado sem pedir local de salvamento.

    Em ambiente Windows/Linux/macOS, a ação mais segura para o protótipo é abrir o
    arquivo no visualizador padrão. A partir dele, o usuário pode imprimir pelo
    atalho Ctrl+P ou pelo menu de impressão.
    """
    try:
        webbrowser.open(Path(filepath).resolve().as_uri())
    except Exception:
        try:
            if os.name == "nt":
                os.startfile(filepath)  # noqa: F821
            else:
                webbrowser.open(filepath)
        except Exception as exc:
            messagebox.showwarning("Relatório gerado", f"Relatório criado em:\n{filepath}\n\nNão foi possível abrir automaticamente: {exc}")




def usuario_tem_acesso_total(nusp):
    return has_full_access(nusp)


def usuario_operacional(nusp):
    return not usuario_tem_acesso_total(nusp)

def menu_tipo(root, nusp):
    if usuario_tem_acesso_total(nusp):
        menu_farmaceutico(root, nusp)
    else:
        menu_operacional(root, nusp)


def _menu_common(root, nusp, titulo, botoes):
    wrapper = frame_base(root, titulo, nusp)
    perfil = "Farmacêutico / acesso total" if usuario_tem_acesso_total(nusp) else "Operacional"
    info_banner(wrapper, f"Perfil ativo: {perfil}. Escolha uma tarefa principal para continuar.").pack(fill="x", anchor="w", pady=(0, 14))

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
    for i, (texto, comando) in enumerate(botoes):
        bg_soft, fg_main = task_colors.get(texto, (COLORS["surface"], COLORS["text"]))
        card = tk.Frame(grid, bg=bg_soft, padx=18, pady=15, highlightbackground=COLORS["border"], highlightthickness=1)
        card.grid(row=i//2, column=i%2, sticky="nsew", padx=8, pady=8)
        tk.Label(card, text=texto, font=("Arial", 16, "bold"), fg=fg_main, bg=bg_soft).pack(anchor="w")
        tk.Label(card, text=descricoes.get(texto, ""), fg=COLORS["text"], bg=bg_soft, wraplength=440, justify="left").pack(anchor="w", pady=(4, 10))
        tk.Button(card, text=f"Abrir {texto}", width=34, command=comando).pack(anchor="w")
    grid.columnconfigure(0, weight=1)
    grid.columnconfigure(1, weight=1)
    tk.Button(wrapper, text="Sair", width=20, command=lambda: mostrar_login(root)).pack(anchor="w", pady=(18, 4))


def menu_farmaceutico(root, nusp):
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


def _get_esp_port():
    return get_setting("esp_port", "") or ""

def _enviar_coordenadas_lote(items):
    """
    Envia coordenadas para a ESP32, UMA mensagem por UNIDADE física a dispensar.
    Ex.: Dipirona x2 -> envia 'coord:X,Z' duas vezes para a posição da Dipirona.
         Omeprazol x1 -> envia 'coord:X,Z' uma vez.
    Se 3 medicamentos diferentes têm a mesma posição, a posição é repetida 3 vezes.
    Retorna (ok: bool, erros: list[str], enviados: list[str]).
    """
    from arduino_communication import ArduinoCommunication

    port = _get_esp_port()
    if not port:
        return False, ["porta ESP não configurada"], []

    # Monta a lista de envios: um por unidade pendente
    envios = []
    for item in items:
        label = item.get("position_label")
        if not label:
            return False, [f"{item.get('name')}: medicamento sem posição cadastrada"], []

        coords = get_coordinates(label)
        if not coords:
            return False, [f"{item.get('name')} ({label}): coordenadas não cadastradas"], []

        qty = int(item.get("quantity") or 1)
        already = get_item_dispensed_count(item["id"])
        remaining = max(qty - already, 0)

        # Uma entrada por unidade pendente (repetidas inclusas)
        for i in range(remaining):
            envios.append((label, item.get("name"), coords[0], coords[1], already + i + 1, qty))

    if not envios:
        return True, [], []   # nada a enviar

    comm = ArduinoCommunication()
    if not comm.connect(port):
        return False, [f"não foi possível conectar em {port}"], []

    enviados = []
    for label, nome, x, z, num, total in envios:
        try:
            payload = f"coord:{x:.1f},{z:.1f}\n"
            comm.send_message(payload.encode("utf-8"))
            enviados.append(f"{nome} — unidade {num}/{total} ({label}) → {payload}")
        except Exception as e:
            return False, [f"{nome} unidade {num}/{total} ({label}): {e}"], enviados
    return True, [], enviados

def mostrar_calibracao(root, nusp):
    wrapper = frame_base(root, "Calibração de coordenadas do braço", nusp)
    info_banner(
        wrapper,
        "Ajuste os valores de X e Z (em cm) para cada posição. Os valores atuais foram gerados como provisórios (10 cm por linha/coluna).",
    ).pack(fill="x", pady=(0, 10))

    rows = list_coordinates()
    if not rows:
        tk.Label(wrapper, text="Nenhuma coordenada cadastrada ainda. Cadastre medicamentos para popular posições.").pack(anchor="w", pady=8)
        add_fixed_footer(wrapper, [("Repopular com default (100 cm)", lambda: (populate_default_coordinates(100.0), mostrar_calibracao(root, nusp))), ("Voltar ao menu", lambda: menu_tipo(root, nusp))])
        return

    cols = ("label", "x", "z", "upd")
    tree = ttk.Treeview(wrapper, columns=cols, show="headings", height=15)
    for c, h, w in [("label", "Posição", 100), ("x", "X (cm)", 100), ("z", "Z (cm)", 100), ("upd", "Atualizado em", 200)]:
        tree.heading(c, text=h); tree.column(c, width=w)
    tree.pack(fill="both", expand=True, pady=8)
    for r in rows:
        tree.insert("", "end", values=(r["position_label"], f"{r['x']:.1f}", f"{r['z']:.1f}", r["updated_at"]))

    form = tk.Frame(wrapper)
    form.pack(anchor="w", pady=8)
    tk.Label(form, text="Posição:").grid(row=0, column=0, sticky="w")
    pos_entry = tk.Entry(form, width=12); pos_entry.grid(row=0, column=1, padx=6)
    tk.Label(form, text="X (cm):").grid(row=0, column=2, sticky="w")
    x_entry = tk.Entry(form, width=10); x_entry.grid(row=0, column=3, padx=6)
    tk.Label(form, text="Z (cm):").grid(row=0, column=4, sticky="w")
    z_entry = tk.Entry(form, width=10); z_entry.grid(row=0, column=5, padx=6)

    def salvar():
        try:
            set_coordinates(pos_entry.get().strip(), float(x_entry.get()), float(z_entry.get()))
            messagebox.showinfo("Salvo", "Coordenada atualizada.")
            mostrar_calibracao(root, nusp)
        except Exception as erro:
            messagebox.showerror("Erro", str(erro))

    tk.Button(form, text="Salvar/atualizar", command=salvar).grid(row=0, column=6, padx=8)
    add_fixed_footer(wrapper, [("Repopular default (10 cm)", lambda: (populate_default_coordinates(100.0), mostrar_calibracao(root, nusp))), ("Voltar ao menu", lambda: menu_tipo(root, nusp))])

def mostrar_login(root):
    limpar_tela(root)
    outer = tk.Frame(root, bg=COLORS["bg"])
    outer.pack(fill="both", expand=True)
    container = make_card(outer, padx=34, pady=30)
    container.place(relx=0.5, rely=0.5, anchor="center")
    tk.Label(container, text="GolgiBot", font=("Arial", 32, "bold"), fg=COLORS["primary"], bg=COLORS["surface"]).pack(pady=(0, 6))
    tk.Label(container, text="Protótipo de apoio à dispensação de medicamentos", fg=COLORS["muted"], bg=COLORS["surface"], font=("Arial", 14)).pack(pady=(0, 20))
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

def mostrar_portas(root, nusp):
    wrapper = frame_base(root, "Seleção de porta serial", nusp)
    info_banner(
        wrapper,
        "Portas USB detectadas. A porta selecionada será usada para enviar as coordenadas ao robô durante a dispensação.",
    ).pack(fill="x", pady=(0, 10))

    current = _get_esp_port()
    ports = list(serial.tools.list_ports.comports())

    if not ports:
        tk.Label(wrapper, text="Nenhuma porta serial detectada no momento.", fg=COLORS["danger"]).pack(anchor="w", pady=10)
        add_fixed_footer(wrapper, [("Voltar ao menu", lambda: menu_tipo(root, nusp))])
        return

    for p in ports:
        row = tk.Frame(wrapper, bg=COLORS["surface"], padx=12, pady=8, highlightbackground=COLORS["border"], highlightthickness=1)
        row.pack(anchor="w", fill="x", pady=4)

        if p.device == current:
            tk.Label(row, text=f"● {p.device} — {p.description}  (atual)", fg=COLORS["success"], bg=COLORS["surface"], font=("Arial", 12, "bold")).pack(side="left")
        else:
            tk.Label(row, text=f"○ {p.device} — {p.description}", bg=COLORS["surface"]).pack(side="left")

            def selecionar(dev=p.device):
                set_setting("esp_port", dev)
                messagebox.showinfo("Porta atualizada", f"Porta definida para {dev}.")
                mostrar_portas(root, nusp)

            tk.Button(row, text="Selecionar", command=selecionar).pack(side="right")

    tk.Label(wrapper, text=f"Porta em uso: {current or '(nenhuma)'}", fg=COLORS["muted"], bg=COLORS["bg"]).pack(anchor="w", pady=(12, 4))
    add_fixed_footer(wrapper, [("Voltar ao menu", lambda: menu_tipo(root, nusp))])

def mostrar_dados_teste_preparados(resumo):
    janela = tk.Toplevel()
    janela.title("Dados preparados para teste de usabilidade")
    janela.geometry("980x720")
    janela.configure(bg=COLORS["bg"])

    tk.Label(janela, text="Dados fictícios preparados para o teste", font=("Arial", 18, "bold"),
             bg=COLORS["bg"], fg=COLORS["text"]).pack(anchor="w", padx=18, pady=(14, 4))
    tk.Label(janela, text="Use esta tela como cola da pesquisadora durante a sessão. Não é parte do fluxo operacional do GolgiBot.",
             bg=COLORS["bg"], fg=COLORS["muted"], wraplength=900, justify="left").pack(anchor="w", padx=18, pady=(0, 10))

    txt = tk.Text(janela, wrap="word", font=("Consolas", 10), height=32)
    txt.pack(fill="both", expand=True, padx=18, pady=8)

    lines = []
    lines.append("RESUMO DA BASE CRIADA")
    lines.append("-" * 70)
    lines.append(f"Medicamentos cadastrados: {resumo.get('medicines')}")
    lines.append(f"Unidades de estoque: {resumo.get('stock_units')}")
    lines.append(f"Prescrições no banco: {resumo.get('prescriptions')}")
    lines.append(f"Itens de prescrição: {resumo.get('items')}")
    lines.append(f"Prefixo de rodada: {resumo.get('barcodes_prefix')}")
    lines.append("")
    lines.append("DADOS ESTÁVEIS PARA AS TAREFAS DO FORMULÁRIO")
    lines.append("-" * 70)
    for task in resumo.get("task_data", []):
        lines.append(f"{task.get('tarefa')}: {task.get('descricao')}")
        for item in task.get("dados", []):
            lines.append(f"  - {item}")
        lines.append("")
    lines.append("AMOSTRA DE CÓDIGOS DE BARRAS CRIADOS")
    lines.append("-" * 70)
    for code in resumo.get("barcodes", [])[:40]:
        lines.append(f"- {code}")
    txt.insert("1.0", "\n".join(lines))
    txt.configure(state="disabled")

    btns = tk.Frame(janela, bg=COLORS["bg"])
    btns.pack(fill="x", padx=18, pady=(4, 12))
    tk.Button(btns, text="Fechar", width=18, command=janela.destroy).pack(side="left")


# ---------------- Medicamentos ----------------
def cadastrar_medicamento(root, nusp):
    wrapper = frame_base(root, "Cadastro de tipos de medicamentos", nusp)
    tk.Label(wrapper, text="Aqui são cadastrados os TIPOS de medicamentos. Validade, lote e Código de barras ficam no estoque/unidade.", fg="#555").pack(anchor="w", pady=(0, 10))

    form = tk.Frame(wrapper)
    form.pack(anchor="w")
    entries = {}
    fields = [
        ("Nome do medicamento", "name"),
        ("Concentração", "concentration"),
        ("Forma farmacêutica", "pharmaceutical_form"),
        ("Via", "route"),
        ("Dose padrão / observação", "default_dose"),
        ("Estoque mínimo para alerta", "min_stock_quantity"),
    ]
    for i, (label, key) in enumerate(fields):
        tk.Label(form, text=label + ":").grid(row=i, column=0, sticky="w", pady=3)
        entry = tk.Entry(form, width=42)
        entry.grid(row=i, column=1, sticky="w", pady=3, padx=6)
        entries[key] = entry

    occupied_rows = list_occupied_positions()
    occupied = {
        (int(m["position_row"]), int(m["position_col"])): m
        for m in occupied_rows
        if m.get("position_row") is not None and m.get("position_col") is not None
    }

    first_free = None
    for rr in range(1, 11):
        for cc in range(1, 21):
            if (rr, cc) not in occupied:
                first_free = (rr, cc)
                break
        if first_free:
            break

    if not first_free:
        tk.Label(wrapper, text="Todas as posições da matriz já estão ocupadas. Não é possível cadastrar novo tipo sem liberar uma posição.", fg=COLORS["danger"]).pack(anchor="w", pady=8)
        tk.Button(wrapper, text="Voltar ao menu", command=lambda: menu_tipo(root, nusp)).pack(anchor="w", pady=6)
        return

    def _col_label(c):
        label = ""
        while c:
            c, rem = divmod(c - 1, 26)
            label = chr(65 + rem) + label
        return label

    def _pos_label(r, c):
        return f"{r}-{_col_label(c)}"

    position_var = tk.StringVar(value=f"{first_free[0]},{first_free[1]}")
    position_display_var = tk.StringVar(value=f"Posição selecionada: {_pos_label(first_free[0], first_free[1])}")
    tk.Label(wrapper, text="Posição no equipamento (linhas numeradas e colunas com letras):", font=("Arial", 10, "bold")).pack(anchor="w", pady=(12, 4))
    tk.Label(wrapper, text="Livre = selecionável | Ocupada = X. Uma posição só pode ter um tipo de medicamento. Exemplo de posição: 3-C.", fg="#666").pack(anchor="w")
    tk.Label(wrapper, textvariable=position_display_var, fg="#333").pack(anchor="w")
    matrix_frame = tk.Frame(wrapper)
    matrix_frame.pack(anchor="w", pady=6)
    selected_button = {"button": None}

    tk.Label(matrix_frame, text="", width=4).grid(row=0, column=0)
    for c in range(1, 21):
        tk.Label(matrix_frame, text=_col_label(c), width=3, font=("Arial", 9, "bold")).grid(row=0, column=c, padx=1, pady=(0, 3))

    def selecionar_posicao(r, c, btn):
        if (r, c) in occupied:
            med = occupied[(r, c)]
            messagebox.showwarning("Posição ocupada", f"A posição {med.get('position_label')} já está ocupada por {med.get('name')} {med.get('concentration') or ''}.")
            return
        if selected_button["button"]:
            selected_button["button"].config(relief="raised", bg="SystemButtonFace")
        btn.config(relief="sunken", bg="#bfe3ff")
        selected_button["button"] = btn
        position_var.set(f"{r},{c}")
        position_display_var.set(f"Posição selecionada: {_pos_label(r, c)}")

    for r in range(1, 11):
        tk.Label(matrix_frame, text=str(r), width=4, font=("Arial", 9, "bold")).grid(row=r, column=0, padx=(0, 3), pady=1)
        for c in range(1, 21):
            if (r, c) in occupied:
                med = occupied[(r, c)]
                tip = f"{med.get('position_label')}: {med.get('name')} {med.get('concentration') or ''}"
                btn = tk.Button(matrix_frame, text="X", width=2, height=1, state="disabled", bg="#d9d9d9", disabledforeground="#555")
                btn.grid(row=r, column=c, padx=1, pady=1)
            else:
                btn = tk.Button(matrix_frame, text="", width=2, height=1)
                btn.config(command=lambda r=r, c=c, btn=btn: selecionar_posicao(r, c, btn))
                btn.grid(row=r, column=c, padx=1, pady=1)
                if (r, c) == first_free:
                    selecionar_posicao(r, c, btn)

    if occupied_rows:
        resumo = "; ".join([f"{m.get('position_label')}: {m.get('name')} {m.get('concentration') or ''}".strip() for m in occupied_rows[:8]])
        if len(occupied_rows) > 8:
            resumo += f"; +{len(occupied_rows)-8} posição(ões)"
        tk.Label(wrapper, text=f"Posições ocupadas: {resumo}", fg="#555", wraplength=950, justify="left").pack(anchor="w", pady=(0, 6))

    def salvar():
        try:
            name = entries["name"].get().strip()
            if not name:
                messagebox.showerror("Erro", "Informe o nome do medicamento.")
                return
            r, c = [int(x) for x in position_var.get().split(",")]
            add_medicine_type(
                name,
                entries["concentration"].get().strip(),
                entries["pharmaceutical_form"].get().strip(),
                entries["route"].get().strip(),
                entries["default_dose"].get().strip(),
                r,
                c,
                entries["min_stock_quantity"].get().strip() or 0,
            )
            messagebox.showinfo("Sucesso", "Tipo de medicamento cadastrado. Ele já aparecerá na lista do app de prescrição.")
            cadastrar_medicamento(root, nusp)
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível cadastrar.\n{erro}")

    tk.Button(wrapper, text="Salvar tipo de medicamento", command=salvar).pack(anchor="w", pady=10)
    tk.Button(wrapper, text="Voltar ao menu", command=lambda: menu_tipo(root, nusp)).pack(anchor="w", pady=6)


# ---------------- Estoque ----------------
def _medicine_combo_values():
    meds = list_medicines()
    values = []
    lookup = {}
    for m in meds:
        label = f"{m['id']} - {m['name']} {m.get('concentration') or ''} ({m.get('position_label') or 'sem posição'})"
        values.append(label)
        lookup[label] = m
    return values, lookup


def gerenciar_estoque(root, nusp, preselected_medicine_id=None):
    wrapper = frame_base(root, "Gerenciamento de estoque / reestocagem", nusp)
    tk.Label(wrapper, text="Aqui são cadastradas as unidades físicas. A validade impede entrada de medicamentos vencidos; os demais dados ficam embutidos no Código de barras real do HU.", fg="#555").pack(anchor="w", pady=(0, 10))

    values, lookup = _medicine_combo_values()
    if not values:
        tk.Label(wrapper, text="Nenhum tipo de medicamento cadastrado. Cadastre um medicamento primeiro.").pack(anchor="w")
        tk.Button(wrapper, text="Cadastrar medicamento", command=lambda: cadastrar_medicamento(root, nusp)).pack(anchor="w", pady=8)
        return

    form = tk.Frame(wrapper)
    form.pack(anchor="w")
    tk.Label(form, text="Tipo de medicamento:").grid(row=0, column=0, sticky="w", pady=3)
    combo = ttk.Combobox(form, values=values, width=52, state="readonly")
    combo.grid(row=0, column=1, pady=3, padx=6)
    selected_index = 0
    if preselected_medicine_id is not None:
        for idx, label in enumerate(values):
            if int(lookup[label]["id"]) == int(preselected_medicine_id):
                selected_index = idx
                break
    combo.current(selected_index)

    entries = {}
    for i, (label, key) in enumerate([("Código de barras único", "qrcode"), ("Validade", "expiration")], start=1):
        tk.Label(form, text=label + ":").grid(row=i, column=0, sticky="w", pady=3)
        entry = tk.Entry(form, width=54)
        entry.grid(row=i, column=1, sticky="w", pady=3, padx=6)
        entries[key] = entry

    tk.Label(wrapper, text="Formato da validade: AAAA-MM-DD, por exemplo 2027-12-31. Também aceito DD/MM/AAAA.", fg="#666").pack(anchor="w", pady=(8, 2))
    tk.Label(wrapper, text="Atalho de teste: o campo Código de barras pode conter CODIGO|VALIDADE ou CODIGO|LOTE|VALIDADE|FABRICANTE|REGISTRO. A tela usará apenas código de barras e validade.", fg="#666").pack(anchor="w", pady=(0, 2))

    def ler_qr():
        parsed = parse_qrcode_payload(entries["qrcode"].get())
        entries["qrcode"].delete(0, tk.END)
        entries["qrcode"].insert(0, parsed["qrcode"])
        if parsed.get("expiration") and not entries["expiration"].get().strip():
            entries["expiration"].insert(0, parsed["expiration"])
        messagebox.showinfo("Código de barras simulado", "código de barras e validade extraídos do texto simulado.")

    def salvar():
        try:
            med = lookup[combo.get()]
            qrcode = entries["qrcode"].get().strip()
            if not qrcode:
                messagebox.showerror("Erro", "Informe o Código de barras único da unidade.")
                return
            expiration = normalize_expiration_date(entries["expiration"].get().strip())
            add_stock_unit(
                med["id"],
                qrcode,
                "",
                expiration,
                "",
                "",
                nusp,
            )
            messagebox.showinfo("Sucesso", "Unidade cadastrada/reestocada com sucesso.")
            gerenciar_estoque(root, nusp)
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível reestocar.\n{erro}")

    btns = tk.Frame(wrapper)
    btns.pack(anchor="w", pady=10)
    tk.Button(btns, text="Ler Código de barras simulado", command=ler_qr).pack(side="left", padx=(0, 8))
    tk.Button(btns, text="Salvar unidade no estoque", command=salvar).pack(side="left")
    tk.Button(wrapper, text="Consultar estoque", command=lambda: mostrar_estoque(root, nusp)).pack(anchor="w", pady=4)
    tk.Button(wrapper, text="Voltar ao menu", command=lambda: menu_tipo(root, nusp)).pack(anchor="w", pady=6)


def mostrar_estoque(root, nusp):
    wrapper = frame_base(root, "Consulta visual de estoque", nusp)
    can_restock = True
    can_manage = usuario_tem_acesso_total(nusp)

    tk.Label(wrapper, text=(
        "Cada quadrado representa uma posição física do equipamento. O número indica a quantidade em estoque. "
        "Quadrados vazios ainda não possuem medicamento cadastrado. Use a busca lateral para localizar rapidamente um medicamento."
    ), fg="#555", wraplength=1000, justify="left").pack(anchor="w", pady=(0, 8))

    summary_rows = get_stock_summary_by_position()
    by_pos = {
        (int(m["position_row"]), int(m["position_col"])): m
        for m in summary_rows
        if m.get("position_row") is not None and m.get("position_col") is not None
    }

    legend = tk.Frame(wrapper, bg=COLORS["bg"])
    legend.pack(anchor="w", pady=(0, 6))
    tk.Label(legend, text="Legenda: ", bg=COLORS["bg"]).pack(side="left")
    tk.Label(legend, text=" abaixo do mínimo ", bg=COLORS["danger_soft"]).pack(side="left", padx=4)
    tk.Label(legend, text=" ok ", bg=COLORS["success_soft"]).pack(side="left", padx=4)
    tk.Label(legend, text=" cadastrado, sem estoque ", bg=COLORS["warning_soft"]).pack(side="left", padx=4)
    tk.Label(legend, text=" sem cadastro ", bg=COLORS["neutral_btn"]).pack(side="left", padx=4)

    main_area = tk.Frame(wrapper, bg=COLORS["bg"])
    main_area.pack(anchor="w", fill="both", expand=True, pady=6)

    matrix_frame = tk.Frame(main_area, bg=COLORS["bg"])
    matrix_frame.pack(side="left", anchor="nw", padx=(0, 18))

    search_card = make_card(main_area)
    search_card.pack(side="left", anchor="n", fill="y", padx=(8, 0), pady=0)
    tk.Label(search_card, text="Buscar medicamento", font=("Arial", 16, "bold"), fg=COLORS["text"], bg=COLORS["surface"]).pack(anchor="w")
    tk.Label(search_card, text="Digite parte do nome ou concentração. Clique no resultado para abrir o gerenciamento da posição.", fg=COLORS["muted"], bg=COLORS["surface"], wraplength=300, justify="left").pack(anchor="w", pady=(2, 8))
    busca_var = tk.StringVar()
    busca_entry = tk.Entry(search_card, textvariable=busca_var, width=34, font=("Arial", 12))
    busca_entry.pack(anchor="w", fill="x", pady=(0, 8))
    result_list = tk.Listbox(search_card, width=42, height=18, font=("Arial", 11))
    result_list.pack(anchor="w", fill="both", expand=True)
    result_lookup = {}

    def medicine_display(m):
        nome = f"{m.get('name')} {m.get('concentration') or ''}".strip()
        pos = m.get("position_label") or "sem posição"
        qty = int(m.get("stock_qty") or 0)
        min_q = int(m.get("min_stock_quantity") or 0)
        alerta = " - abaixo do mínimo" if min_q > 0 and qty < min_q else ""
        return f"{nome} | {pos} | estoque: {qty}{alerta}"

    def atualizar_busca(*_):
        termo = busca_var.get().strip().lower()
        result_list.delete(0, tk.END)
        result_lookup.clear()
        candidatos = []
        for m in summary_rows:
            nome = f"{m.get('name') or ''} {m.get('concentration') or ''} {m.get('position_label') or ''}".lower()
            if not termo or termo in nome:
                candidatos.append(m)
        for idx, m in enumerate(candidatos[:80]):
            result_lookup[idx] = m
            result_list.insert(tk.END, medicine_display(m))

    def abrir_resultado(_event=None):
        sel = result_list.curselection()
        if not sel:
            return
        med = result_lookup.get(sel[0])
        if med:
            mostrar_detalhe_posicao(root, nusp, med, can_restock, can_manage)

    busca_var.trace_add("write", atualizar_busca)
    result_list.bind("<Double-Button-1>", abrir_resultado)
    result_list.bind("<Return>", abrir_resultado)
    tk.Button(search_card, text="Abrir medicamento selecionado", command=abrir_resultado).pack(anchor="w", pady=8)

    def _col_label(c):
        label = ""
        c = int(c)
        while c > 0:
            c, rem = divmod(c - 1, 26)
            label = chr(65 + rem) + label
        return label

    def _pos_label(row, col):
        return f"{row}-{_col_label(col)}"

    def open_position(row, col):
        data = by_pos.get((row, col))
        if not data:
            messagebox.showinfo("Posição sem cadastro", f"A posição {_pos_label(row, col)} ainda não possui tipo de medicamento cadastrado.")
            return
        mostrar_detalhe_posicao(root, nusp, data, can_restock, can_manage)

    tk.Label(matrix_frame, text="", width=4, bg=COLORS["bg"]).grid(row=0, column=0)
    for c in range(1, 21):
        tk.Label(matrix_frame, text=_col_label(c), width=4, font=("Arial", 10, "bold"), bg=COLORS["bg"], fg=COLORS["text"]).grid(row=0, column=c, padx=1, pady=(0, 3))
    for r in range(1, 11):
        tk.Label(matrix_frame, text=str(r), width=4, font=("Arial", 10, "bold"), bg=COLORS["bg"], fg=COLORS["text"]).grid(row=r, column=0, padx=(0, 3), pady=1)
        for c in range(1, 21):
            data = by_pos.get((r, c))
            if not data:
                text = ""
                bg = COLORS["neutral_btn"]
            else:
                qty = int(data.get("stock_qty") or 0)
                min_q = int(data.get("min_stock_quantity") or 0)
                text = str(qty)
                if qty == 0:
                    bg = COLORS["warning_soft"]
                elif min_q > 0 and qty < min_q:
                    bg = COLORS["danger_soft"]
                else:
                    bg = COLORS["success_soft"]
            btn = tk.Button(matrix_frame, text=text, width=4, height=2, bg=bg, command=lambda r=r, c=c: open_position(r, c))
            btn.grid(row=r, column=c, padx=1, pady=1)

    atualizar_busca()
    tk.Label(wrapper, text="Clique em uma posição ocupada ou use a busca lateral para ver código de barras, validade, status e opções de reposição/edição.", fg="#666", bg=COLORS["bg"]).pack(anchor="w", pady=(6, 2))
    tk.Button(wrapper, text="Voltar ao menu", command=lambda: menu_tipo(root, nusp)).pack(anchor="w", pady=8)

def mostrar_detalhe_posicao(root, nusp, medicine_summary, can_restock=True, can_manage=False):
    wrapper = frame_base(root, f"Estoque da posição {medicine_summary.get('position_label')}", nusp)
    med_title = f"{medicine_summary.get('name')} {medicine_summary.get('concentration') or ''}".strip()
    stock_qty = int(medicine_summary.get("stock_qty") or 0)
    min_q = int(medicine_summary.get("min_stock_quantity") or 0)
    tk.Label(wrapper, text=(
        f"Medicamento: {med_title}\n"
        f"Forma/via: {medicine_summary.get('pharmaceutical_form') or '-'} / {medicine_summary.get('route') or '-'}\n"
        f"Estoque atual: {stock_qty} unidade(s) | Estoque mínimo: {min_q} unidade(s)"
    ), font=("Arial", 11, "bold"), justify="left").pack(anchor="w", pady=6)

    if min_q > 0 and stock_qty < min_q:
        tk.Label(wrapper, text="Atenção: estoque abaixo do mínimo definido para esta posição.", fg=COLORS["danger"]).pack(anchor="w", pady=(0, 6))

    columns = ("qr", "validade", "status", "entrada", "usuario")
    tree = ttk.Treeview(wrapper, columns=columns, show="headings", height=13)
    headers = [("qr", "Código de barras"), ("validade", "Validade"), ("status", "Status"), ("entrada", "Entrada"), ("usuario", "Reposto por")]
    for col, header in headers:
        tree.heading(col, text=header)
        tree.column(col, width=170)
    tree.pack(fill="both", expand=True, pady=6)
    for unit in list_stock_units_for_medicine(medicine_summary["medicine_id"]):
        tree.insert("", "end", values=(unit.get("qrcode") or "", unit.get("expiration") or "", unit.get("status") or "", unit.get("created_at") or "", unit.get("created_by_nusp") or ""))

    buttons = tk.Frame(wrapper)
    buttons.pack(anchor="w", pady=8)
    if can_restock:
        tk.Button(buttons, text="Repor este medicamento", command=lambda: gerenciar_estoque(root, nusp, preselected_medicine_id=medicine_summary["medicine_id"])).pack(side="left", padx=(0, 6))
    if can_manage:
        tk.Button(buttons, text="Editar cadastro do tipo", command=lambda: editar_medicamento(root, nusp, medicine_summary["medicine_id"])).pack(side="left", padx=6)
        tk.Button(buttons, text="Apagar/desativar tipo", command=lambda: apagar_medicamento(root, nusp, medicine_summary["medicine_id"])).pack(side="left", padx=6)
    tk.Button(buttons, text="Voltar ao estoque visual", command=lambda: mostrar_estoque(root, nusp)).pack(side="left", padx=6)


def editar_medicamento(root, nusp, medicine_id):
    meds = [m for m in list_medicines(active_only=True) if int(m["id"]) == int(medicine_id)]
    if not meds:
        messagebox.showerror("Erro", "Medicamento não encontrado.")
        mostrar_estoque(root, nusp)
        return
    med = meds[0]
    wrapper = frame_base(root, "Editar cadastro do tipo de medicamento", nusp)
    tk.Label(wrapper, text="Edite dados do tipo e o estoque mínimo. A posição só pode ser alterada para uma posição livre.", fg="#555").pack(anchor="w", pady=(0, 10))

    form = tk.Frame(wrapper)
    form.pack(anchor="w")
    entries = {}
    fields = [
        ("Nome do medicamento", "name"),
        ("Concentração", "concentration"),
        ("Forma farmacêutica", "pharmaceutical_form"),
        ("Via", "route"),
        ("Dose padrão / observação", "default_dose"),
        ("Estoque mínimo para alerta", "min_stock_quantity"),
    ]
    for i, (label, key) in enumerate(fields):
        tk.Label(form, text=label + ":").grid(row=i, column=0, sticky="w", pady=3)
        entry = tk.Entry(form, width=42)
        entry.insert(0, str(med.get(key) or ""))
        entry.grid(row=i, column=1, sticky="w", pady=3, padx=6)
        entries[key] = entry

    occupied_rows = list_occupied_positions()
    occupied = {
        (int(m["position_row"]), int(m["position_col"])): m
        for m in occupied_rows
        if m.get("position_row") is not None and m.get("position_col") is not None and int(m.get("id")) != int(medicine_id)
    }
    def _col_label(c):
        label = ""
        while c:
            c, rem = divmod(c - 1, 26)
            label = chr(65 + rem) + label
        return label

    def _pos_label(r, c):
        return f"{r}-{_col_label(c)}"

    cur_r = int(med.get("position_row") or 1)
    cur_c = int(med.get("position_col") or 1)
    position_var = tk.StringVar(value=f"{cur_r},{cur_c}")
    position_display_var = tk.StringVar(value=f"Posição selecionada: {_pos_label(cur_r, cur_c)}")
    tk.Label(wrapper, text="Posição no equipamento (linhas numeradas e colunas com letras):", font=("Arial", 10, "bold")).pack(anchor="w", pady=(12, 4))
    tk.Label(wrapper, text="Livre = selecionável | Ocupada = X. Exemplo de posição: 3-C.", fg="#666").pack(anchor="w")
    tk.Label(wrapper, textvariable=position_display_var, fg="#333").pack(anchor="w")
    matrix_frame = tk.Frame(wrapper)
    matrix_frame.pack(anchor="w", pady=6)
    selected_button = {"button": None}

    tk.Label(matrix_frame, text="", width=4).grid(row=0, column=0)
    for c in range(1, 21):
        tk.Label(matrix_frame, text=_col_label(c), width=3, font=("Arial", 9, "bold")).grid(row=0, column=c, padx=1, pady=(0, 3))

    def selecionar_posicao(r, c, btn):
        if (r, c) in occupied:
            other = occupied[(r, c)]
            messagebox.showwarning("Posição ocupada", f"Esta posição já está ocupada por {other.get('name')} {other.get('concentration') or ''}.")
            return
        if selected_button["button"]:
            selected_button["button"].config(relief="raised", bg="SystemButtonFace")
        btn.config(relief="sunken", bg="#bfe3ff")
        selected_button["button"] = btn
        position_var.set(f"{r},{c}")
        position_display_var.set(f"Posição selecionada: {_pos_label(r, c)}")

    for r in range(1, 11):
        tk.Label(matrix_frame, text=str(r), width=4, font=("Arial", 9, "bold")).grid(row=r, column=0, padx=(0, 3), pady=1)
        for c in range(1, 21):
            if (r, c) in occupied:
                btn = tk.Button(matrix_frame, text="X", width=2, height=1, state="disabled", bg="#d9d9d9", disabledforeground="#555")
            else:
                btn = tk.Button(matrix_frame, text="●" if (r, c) == (cur_r, cur_c) else "", width=2, height=1)
                btn.config(command=lambda r=r, c=c, btn=btn: selecionar_posicao(r, c, btn))
            btn.grid(row=r, column=c, padx=1, pady=1)
            if (r, c) == (cur_r, cur_c):
                selecionar_posicao(r, c, btn)

    def salvar_edicao():
        try:
            if not entries["name"].get().strip():
                messagebox.showerror("Erro", "Informe o nome do medicamento.")
                return
            r, c = [int(x) for x in position_var.get().split(",")]
            update_medicine_type(
                medicine_id,
                entries["name"].get().strip(),
                entries["concentration"].get().strip(),
                entries["pharmaceutical_form"].get().strip(),
                entries["route"].get().strip(),
                entries["default_dose"].get().strip(),
                r,
                c,
                entries["min_stock_quantity"].get().strip() or 0,
            )
            messagebox.showinfo("Sucesso", "Cadastro atualizado.")
            mostrar_estoque(root, nusp)
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível editar.\n{erro}")

    tk.Button(wrapper, text="Salvar alterações", command=salvar_edicao).pack(anchor="w", pady=10)
    tk.Button(wrapper, text="Voltar ao estoque", command=lambda: mostrar_estoque(root, nusp)).pack(anchor="w", pady=6)


def apagar_medicamento(root, nusp, medicine_id):
    if not messagebox.askyesno("Confirmar", "Deseja apagar/desativar este tipo de medicamento? A ação libera a posição apenas se não houver unidades em estoque."):
        return
    try:
        deactivate_medicine_type(medicine_id)
        messagebox.showinfo("Sucesso", "Medicamento desativado e posição liberada.")
        mostrar_estoque(root, nusp)
    except Exception as erro:
        messagebox.showerror("Erro", f"Não foi possível apagar/desativar.\n{erro}")



# ---------------- Dispensação ----------------
def _prescricao_datetime(p):
    """Converte data + horário programado em datetime para filtrar próximas 24h."""
    data = p.get("date_stamp") or datetime.now().date().isoformat()
    hora = p.get("programmed_time") or p.get("time_stamp") or "00:00"
    try:
        return datetime.strptime(f"{data} {hora}", "%Y-%m-%d %H:%M")
    except Exception:
        return datetime.now()


def _janela_operacional_24h():
    """
    Janela de dispensação usada pela farmácia: um ciclo operacional de 24h
    começa às 04:00 e termina às 04:00 do dia seguinte.

    Na validação, a farmácia explicou que costuma preparar a dispensação do dia
    em um mesmo momento. Por isso, não podemos filtrar só de ``agora`` até
    ``agora + 24h``: uma prescrição de 08:00 deve continuar aparecendo às 14:00
    se ainda estiver pendente.
    """
    agora = datetime.now()
    inicio = agora.replace(hour=4, minute=0, second=0, microsecond=0)
    if agora.hour < 4:
        inicio -= timedelta(days=1)
    fim = inicio + timedelta(hours=24)
    return inicio, fim


def buscar_dispensacoes_pendentes(shift=None, proximas_24h=True):
    # Para permitir estorno, a tela mostra prescrições pendentes, parciais e
    # dispensadas dentro de uma janela móvel de 24h antes e 24h depois do momento
    # atual. Prescrições fora desse intervalo deixam de aparecer para reduzir ruído.
    rows_all = list(get_prescriptions())
    rows = list(rows_all)

    if proximas_24h:
        agora = datetime.now()
        inicio = agora - timedelta(hours=24)
        fim = agora + timedelta(hours=24)
        filtradas = []
        for p in rows_all:
            dt = _prescricao_datetime(p)
            if inicio <= dt <= fim:
                filtradas.append(p)
        rows = filtradas

        # Proteção para demonstração: se alguma prescrição foi criada com data/horário
        # fora da janela por erro de teste, ainda mostramos as prescrições existentes.
        if not rows and rows_all:
            rows = rows_all

    if shift:
        rows = [p for p in rows if str(p.get("shift") or "").upper() == shift]
    rows.sort(key=_prescricao_datetime)
    return rows


def _filtrar_ordenar_prescricoes(rows, paciente=None, medico=None, clinica=None, horario=None, ordenar_por="Horário"):
    def contains(value, term):
        if not term:
            return True
        return term.lower() in str(value or "").lower()

    paciente = (paciente or "").strip()
    medico = (medico or "").strip()
    clinica = (clinica or "").strip()
    horario = (horario or "").strip()

    filtradas = [
        p for p in rows
        if contains(p.get("patient_name"), paciente)
        and contains(p.get("doctor"), medico)
        and contains(p.get("sector"), clinica)
        and contains(p.get("programmed_time"), horario)
    ]

    if ordenar_por == "Paciente":
        filtradas.sort(key=lambda p: (str(p.get("patient_name") or ""), _prescricao_datetime(p)))
    elif ordenar_por == "Médico":
        filtradas.sort(key=lambda p: (str(p.get("doctor") or ""), _prescricao_datetime(p)))
    elif ordenar_por == "Clínica":
        filtradas.sort(key=lambda p: (str(p.get("sector") or ""), _prescricao_datetime(p)))
    elif ordenar_por == "Status":
        filtradas.sort(key=lambda p: (str(p.get("status") or ""), _prescricao_datetime(p)))
    else:
        filtradas.sort(key=_prescricao_datetime)
    return filtradas

def mostrar_prescricoes(root, nusp, filtro_turno=None):
    titulo = "Prescrições - janela de 24h" if not filtro_turno else f"Prescrições - {shift_label(filtro_turno)}"
    wrapper = frame_base(root, titulo, nusp)
    tk.Label(wrapper, text=(
        "A tela mostra prescrições dentro de uma janela móvel de 24h antes e 24h depois do horário atual. "
        "Isso permite consultar prescrições recém-dispensadas para estorno, sem manter prescrições antigas na tela. "
        "Use os filtros para localizar paciente, médico, clínica ou horário específico."
    ), fg="#555", wraplength=1100, justify="left").pack(anchor="w", pady=(0, 10))

    turno_frame = tk.Frame(wrapper)
    turno_frame.pack(anchor="w", pady=(0, 8))
    for txt, sh in [("Dispensar manhã", "MANHA"), ("Dispensar tarde", "TARDE"), ("Dispensar noite", "NOITE"), ("Dispensar todos", None)]:
        tk.Button(turno_frame, text=txt, height=2, width=18, command=lambda sh=sh: mostrar_prescricoes(root, nusp, sh)).pack(side="left", padx=4)

    filtro_card = make_card(wrapper, padx=14, pady=12)
    filtro_card.pack(anchor="w", fill="x", pady=(0, 10))
    tk.Label(filtro_card, text="Filtros das prescrições", font=("Arial", 14, "bold"), bg=COLORS["surface"], fg=COLORS["text"]).grid(row=0, column=0, columnspan=8, sticky="w", pady=(0, 6))

    paciente_var = tk.StringVar()
    medico_var = tk.StringVar()
    clinica_var = tk.StringVar()
    horario_var = tk.StringVar()
    ordenar_var = tk.StringVar(value="Horário")

    campos = [("Paciente", paciente_var, 0, 0, 24), ("Médico", medico_var, 0, 2, 24), ("Clínica", clinica_var, 1, 0, 24), ("Horário", horario_var, 1, 2, 12)]
    for label, var, row, col, width in campos:
        tk.Label(filtro_card, text=f"{label}:", bg=COLORS["surface"]).grid(row=row+1, column=col, sticky="w", padx=(0, 4), pady=3)
        tk.Entry(filtro_card, textvariable=var, width=width).grid(row=row+1, column=col+1, sticky="w", padx=(0, 12), pady=3)

    tk.Label(filtro_card, text="Ordenar por:", bg=COLORS["surface"]).grid(row=3, column=0, sticky="w", padx=(0, 4), pady=3)
    ordenar_combo = ttk.Combobox(filtro_card, textvariable=ordenar_var, values=["Horário", "Paciente", "Médico", "Clínica", "Status"], state="readonly", width=18)
    ordenar_combo.grid(row=3, column=1, sticky="w", padx=(0, 12), pady=3)

    list_frame = tk.Frame(wrapper, bg=COLORS["bg"])
    list_frame.pack(anchor="w", fill="both", expand=True)
    total_var = tk.StringVar(value="")

    base_rows = buscar_dispensacoes_pendentes(filtro_turno)

    def render_lista():
        for child in list_frame.winfo_children():
            child.destroy()
        rows = _filtrar_ordenar_prescricoes(
            base_rows,
            paciente=paciente_var.get(),
            medico=medico_var.get(),
            clinica=clinica_var.get(),
            horario=horario_var.get(),
            ordenar_por=ordenar_var.get(),
        )
        total_var.set(f"{len(rows)} prescrição(ões) encontrada(s) na janela de 24h")
        if not rows:
            tk.Label(list_frame, text="Nenhuma prescrição encontrada para este filtro.", bg=COLORS["bg"]).pack(anchor="w")
            return
        for prescricao in rows:
            rec = f" | contínua {prescricao.get('recurrence_interval_hours')}h" if prescricao.get('recurrence_interval_hours') else ""
            texto = (
                f"Paciente: {prescricao.get('patient_name') or 'não informado'} | Clínica: {prescricao.get('sector')} | Leito: {prescricao.get('bed') or '-'}\n"
                f"Médico: {prescricao.get('doctor')} | Horário: {prescricao.get('programmed_time') or '-'} | Turno: {shift_label(prescricao.get('shift'))} | Status: {prescricao.get('status')}{rec}"
            )
            bg = COLORS["neutral_btn"] if str(prescricao.get("status") or "").upper() == "DISPENSADA" else COLORS["surface"]
            tk.Button(list_frame, text=texto, justify="left", anchor="w", width=112, height=2, bg=bg,
                      command=lambda p=prescricao: mostrar_dispensacao(root, nusp, p)).pack(anchor="w", pady=4)

    btn_filtros = tk.Frame(filtro_card, bg=COLORS["surface"])
    btn_filtros.grid(row=3, column=2, columnspan=4, sticky="w", pady=3)
    tk.Button(btn_filtros, text="Aplicar filtros", command=render_lista).pack(side="left", padx=(0, 6))
    def limpar_filtros():
        paciente_var.set(""); medico_var.set(""); clinica_var.set(""); horario_var.set(""); ordenar_var.set("Horário"); render_lista()
    tk.Button(btn_filtros, text="Limpar filtros", command=limpar_filtros).pack(side="left", padx=6)
    tk.Label(btn_filtros, textvariable=total_var, bg=COLORS["surface"], fg=COLORS["muted"]).pack(side="left", padx=10)

    ordenar_combo.bind("<<ComboboxSelected>>", lambda _e: render_lista())
    render_lista()

    add_fixed_footer(wrapper, [("Voltar ao menu", lambda: menu_tipo(root, nusp))])

def mostrar_dispensacao(root, nusp, prescricao):
    wrapper = frame_base(root, "Dispensação - abertura da prescrição", nusp)
    tk.Label(wrapper, text=(
        f"Paciente: {prescricao.get('patient_name') or 'não informado'} | Registro: {prescricao.get('patient_record') or '-'} | Leito: {prescricao.get('bed') or '-'}\n"
        f"Médico prescritor: {prescricao.get('doctor')} | Clínica: {prescricao.get('sector')} | Horário de ministração: {prescricao.get('programmed_time') or '-'} | Turno: {shift_label(prescricao.get('shift'))}"
    ), font=("Arial", 11, "bold"), justify="left").pack(anchor="w", pady=6)

    tk.Label(wrapper, text="Itens da prescrição:", font=("Arial", 12, "bold")).pack(anchor="w", pady=(10, 4))
    items = get_prescription_items(prescricao["id"])
    list_frame = tk.Frame(wrapper)
    list_frame.pack(fill="both", expand=False)

    for item in items:
        dispensed_count = get_item_dispensed_count(item["id"])
        quantity = int(item.get("quantity") or 1)
        label = (
            f"{item['name']} {item.get('concentration') or ''} | qtd: {quantity} | dispensado: {dispensed_count}/{quantity} | "
            f"dose: {item.get('dose_text') or '-'} | posição: {item.get('position_label') or '-'} | status: {item.get('status')}"
        )
        row = tk.Frame(list_frame, pady=2)
        row.pack(fill="x", anchor="w")
        tk.Label(row, text=label, width=105, anchor="w").pack(side="left")
        if dispensed_count < quantity:
            tk.Button(row, text="Dispensar item", command=lambda it=item: dispensar_item(root, nusp, prescricao, it)).pack(side="left", padx=6)
        else:
            tk.Label(row, text="✓", fg=COLORS["success"]).pack(side="left", padx=6)

    action_frame = tk.Frame(wrapper)
    action_frame.pack(anchor="w", pady=12)
    tk.Button(action_frame, text="Gerar relatório impresso desta dispensação", height=2, command=lambda: gerar_relatorio_dispensacao(root, nusp, prescricao)).pack(side="left", padx=(0, 8))
    tk.Button(action_frame, text="Estornar medicamento dispensado", height=2, command=lambda: mostrar_estorno(root, nusp, prescricao)).pack(side="left", padx=8)
    tk.Button(wrapper, text="Voltar para prescrições", height=2, command=lambda: mostrar_prescricoes(root, nusp)).pack(anchor="w", pady=8)


def gerar_relatorio_dispensacao(root, nusp, prescricao):
    janela = tk.Toplevel(root)
    janela.title("Escolher formato do PDF")
    janela.geometry("520x260")
    janela.configure(bg=COLORS["bg"])
    janela.transient(root)
    janela.grab_set()

    tk.Label(janela, text="Qual modelo de relatório deseja gerar?",
             font=("Arial", 15, "bold"), bg=COLORS["bg"], fg=COLORS["text"]).pack(pady=(20, 6))
    tk.Label(janela, text="Os dois modelos abrem no visualizador padrão; use Ctrl+P para imprimir.",
             fg=COLORS["muted"], bg=COLORS["bg"]).pack(pady=(0, 14))

    def gerar_dummy():
        janela.destroy()
        _gerar_pdf_dispensacao_dummy(root, nusp, prescricao)

    def gerar_recibo():
        janela.destroy()
        _gerar_recibo_hu(root, nusp, prescricao)

    tk.Button(janela, text="Relatório de dispensação (padrão Golgi)", width=46, command=gerar_dummy).pack(pady=6)
    tk.Button(janela, text="Recibo institucional HU", width=46, command=gerar_recibo).pack(pady=6)
    tk.Button(janela, text="Cancelar", width=46, command=janela.destroy).pack(pady=(14, 0))


def _gerar_pdf_dispensacao_dummy(root, nusp, prescricao):
    try:
        filepath = os.path.join(
            tempfile.gettempdir(),
            f"golgi_relatorio_dispensacao_{prescricao['id']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
        )
        saved = export_dispensation_report_pdf(filepath, prescricao["id"], nusp)
        _open_file_for_printing(saved)
        messagebox.showinfo("Relatório gerado", "O relatório de dispensação foi aberto no visualizador padrão.")
    except Exception as erro:
        messagebox.showerror("Erro", f"Não foi possível gerar o relatório.\n{erro}")


def _gerar_recibo_hu(root, nusp, prescricao):
    try:
        from receipt import ReciboHU
    except ImportError:
        messagebox.showwarning(
            "Recibo institucional indisponível",
            "O pacote fpdf2 não está instalado neste ambiente.\n\n"
            "Instale com: pip install fpdf2\n"
            "Enquanto isso, use o modelo padrão do Golgi.",
        )
        return

    items = get_prescription_items(prescricao["id"])
    dados = {
        "num_baixa": str(prescricao["id"]),
        "solicitante": prescricao.get("doctor") or "Não informado",
        "operador": nusp,
        "tipo_baixa": prescricao.get("sector") or "Dispensação",
        "itens": [
            {
                "sgm": str(it.get("id") or ""),
                "item": f"{it.get('name')} {it.get('concentration') or ''}".strip(),
                "paciente": prescricao.get("patient_name") or "",
                "unidade": prescricao.get("sector") or "",
                "produto": it.get("pharmaceutical_form") or "",
                "um": it.get("route") or "",
                "qtd": str(it.get("quantity") or 1),
            }
            for it in items
        ],
    }

    try:
        recibo = ReciboHU(dados)
        filepath = os.path.join(
            tempfile.gettempdir(),
            f"golgi_recibo_hu_{prescricao['id']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
        )
        recibo.gerar_pdf(caminho=filepath)
        _open_file_for_printing(filepath)
        messagebox.showinfo("Recibo gerado", "O recibo institucional do HU foi aberto no visualizador padrão.")
    except Exception as erro:
        messagebox.showerror("Erro", f"Não foi possível gerar o recibo HU.\n{erro}")


def mostrar_estorno(root, nusp, prescricao):
    wrapper = frame_base(root, "Estorno de medicamentos dispensados", nusp)
    tk.Label(wrapper, text="Use quando a prescrição for cancelada ou houver necessidade de devolver uma unidade ao estoque. Observação é opcional, mas recomendada.", fg="#555", wraplength=980).pack(anchor="w", pady=(0, 10))
    rows = list_active_dispensations_for_prescription(prescricao["id"])
    if not rows:
        tk.Label(wrapper, text="Ainda não há unidades ativas dispensadas nesta prescrição.").pack(anchor="w", pady=8)
        tk.Button(wrapper, text="Voltar para prescrição", command=lambda: mostrar_dispensacao(root, nusp, prescricao)).pack(anchor="w", pady=8)
        return
    selected = tk.StringVar(value=str(rows[0]["id"]))
    for d in rows:
        text = f"ID {d['id']} | {d.get('medicine_name')} {d.get('concentration') or ''} | código de barras: {d.get('qrcode') or d.get('medicine_qrcode')} | dispensado em {d.get('time_stamp')}"
        tk.Radiobutton(wrapper, text=text, variable=selected, value=str(d["id"]), anchor="w", justify="left").pack(anchor="w", pady=3)
    tk.Label(wrapper, text="Observação do estorno (opcional):").pack(anchor="w", pady=(12, 2))
    obs = tk.Text(wrapper, width=95, height=4)
    obs.pack(anchor="w")
    def confirmar():
        try:
            reverse_dispensation(int(selected.get()), nusp, obs.get("1.0", "end").strip())
            messagebox.showinfo("Estorno registrado", "A unidade voltou ao estoque e o evento ficou registrado para rastreabilidade.")
            mostrar_dispensacao(root, nusp, prescricao)
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível estornar.\n{erro}")
    tk.Button(wrapper, text="Confirmar estorno", height=2, command=confirmar).pack(anchor="w", pady=10)
    tk.Button(wrapper, text="Voltar para prescrição", command=lambda: mostrar_dispensacao(root, nusp, prescricao)).pack(anchor="w", pady=4)


def dispensar_item(root, nusp, prescricao, item):
    wrapper = frame_base(root, "Validação por código de barras simulado", nusp)
    quantity = int(item.get("quantity") or 1)
    already = get_item_dispensed_count(item["id"])
    remaining = max(quantity - already, 0)

    tk.Label(wrapper, text=(
        f"Medicamento prescrito: {item['name']} {item.get('concentration') or ''}\n"
        f"Quantidade prescrita: {quantity} | Já dispensado: {already} | Pendente nesta etapa: {remaining}\n"
        f"Paciente: {prescricao.get('patient_name') or '-'} | Médico: {prescricao.get('doctor')} | Clínica: {prescricao.get('sector')}\n"
        f"Local sugerido no equipamento: {item.get('position_label') or '-'}"
    ), justify="left", font=("Arial", 11, "bold")).pack(anchor="w", pady=6)

    if remaining <= 0:
        tk.Label(wrapper, text="Este item já foi totalmente dispensado.", fg=COLORS["success"]).pack(anchor="w", pady=8)
        tk.Button(wrapper, text="Voltar para prescrição", command=lambda: mostrar_dispensacao(root, nusp, prescricao)).pack(anchor="w", pady=6)
        return

    tk.Label(wrapper, text="Digite/cole um código de barras para cada unidade física retirada do estoque:").pack(anchor="w", pady=(10, 2))
    qr_entries = []
    entries_frame = tk.Frame(wrapper)
    entries_frame.pack(anchor="w", pady=4)
    for i in range(remaining):
        tk.Label(entries_frame, text=f"Unidade {already + i + 1} de {quantity}:").grid(row=i, column=0, sticky="w", pady=3)
        entry = tk.Entry(entries_frame, width=55)
        entry.grid(row=i, column=1, sticky="w", pady=3, padx=6)
        qr_entries.append(entry)

    tk.Label(wrapper, text="A quantidade de campos acompanha a quantidade ainda pendente da prescrição. Cada código de barras deve ser único e estar em estoque.", fg="#666").pack(anchor="w", pady=2)

    def salvar():
        qrs = [e.get().strip() for e in qr_entries]
        if any(not qr for qr in qrs):
            messagebox.showerror("Erro", "Preencha todos os códigos de barras pendentes para dispensar a quantidade prescrita.")
            return
        if len(set(qrs)) != len(qrs):
            messagebox.showerror("Erro", "Há códigos repetidos. Cada unidade física deve ter código de barras único.")
            return
        try:
            for qr in qrs:
                save_dispensation(nusp, prescricao["id"], item["id"], qr)
            messagebox.showinfo("Sucesso", f"{len(qrs)} unidade(s) dispensada(s) e registradas para rastreabilidade.")
            mostrar_dispensacao(root, nusp, prescricao)
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível dispensar.\n{erro}")

    tk.Button(wrapper, text="Validar códigos e registrar dispensação", command=salvar).pack(anchor="w", pady=12)
    tk.Button(wrapper, text="Voltar para prescrição", command=lambda: mostrar_dispensacao(root, nusp, prescricao)).pack(anchor="w", pady=6)


# ---------------- Relatórios ----------------
def mostrar_relatorios(root, nusp):
    wrapper = frame_base(root, "Relatórios e rastreabilidade", nusp)
    acesso_total = usuario_tem_acesso_total(nusp)
    if acesso_total:
        texto = "Farmacêuticos podem gerar relatórios filtrando por paciente, tipo de medicamento e usuário."
    else:
        texto = "Usuários operacionais podem gerar relatórios apenas das próprias transações."
    tk.Label(wrapper, text=texto, fg="#555").pack(anchor="w", pady=(0, 8))

    filtros = tk.Frame(wrapper)
    filtros.pack(anchor="w", fill="x", pady=(0, 8))

    tk.Label(filtros, text="Paciente contém:").grid(row=0, column=0, sticky="w", padx=(0, 4), pady=3)
    paciente_entry = tk.Entry(filtros, width=28)
    paciente_entry.grid(row=0, column=1, sticky="w", padx=(0, 12), pady=3)

    tk.Label(filtros, text="Clínica contém:").grid(row=0, column=2, sticky="w", padx=(0, 4), pady=3)
    clinica_entry = tk.Entry(filtros, width=24)
    clinica_entry.grid(row=0, column=3, sticky="w", padx=(0, 12), pady=3)

    tk.Label(filtros, text="Data inicial:").grid(row=1, column=0, sticky="w", padx=(0, 4), pady=3)
    data_ini_entry = tk.Entry(filtros, width=14)
    data_ini_entry.insert(0, "AAAA-MM-DD")
    data_ini_entry.grid(row=1, column=1, sticky="w", padx=(0, 12), pady=3)

    tk.Label(filtros, text="Data final:").grid(row=1, column=2, sticky="w", padx=(0, 4), pady=3)
    data_fim_entry = tk.Entry(filtros, width=14)
    data_fim_entry.insert(0, "AAAA-MM-DD")
    data_fim_entry.grid(row=1, column=3, sticky="w", padx=(0, 12), pady=3)

    meds = list_medicines()
    med_values = ["Todos"]
    med_lookup = {"Todos": None}
    for med in meds:
        label = f"{med['id']} - {med['name']} {med.get('concentration') or ''}"
        med_values.append(label)
        med_lookup[label] = med["id"]
    tk.Label(filtros, text="Medicamento:").grid(row=2, column=0, sticky="w", padx=(0, 4), pady=3)
    med_combo = ttk.Combobox(filtros, values=med_values, state="readonly", width=34)
    med_combo.current(0)
    med_combo.grid(row=2, column=1, sticky="w", padx=(0, 12), pady=3)

    usuarios = list_users()
    user_values = ["Todos"] if acesso_total else [f"{nusp} - meu usuário"]
    user_lookup = {"Todos": None, f"{nusp} - meu usuário": nusp}
    if acesso_total:
        for u in usuarios:
            label = f"{u['nusp']} - {u['name']}"
            user_values.append(label)
            user_lookup[label] = u["nusp"]
    tk.Label(filtros, text="Usuário:").grid(row=2, column=2, sticky="w", padx=(0, 4), pady=3)
    user_combo = ttk.Combobox(filtros, values=user_values, state="readonly", width=34)
    user_combo.current(0)
    user_combo.grid(row=2, column=3, sticky="w", padx=(0, 12), pady=3)
    if not acesso_total:
        user_combo.configure(state="disabled")

    columns = ("hora", "evento", "usuario", "paciente", "medico", "setor", "med", "codigo", "det")
    tree = ttk.Treeview(wrapper, columns=columns, show="headings", height=12)
    for col, header, width in [
        ("hora", "Horário", 130), ("evento", "Evento", 120), ("usuario", "Usuário", 75),
        ("paciente", "Paciente", 130), ("medico", "Médico", 130), ("setor", "Clínica", 100),
        ("med", "Medicamento", 130), ("codigo", "Código de barras", 130), ("det", "Detalhes", 260),
    ]:
        tree.heading(col, text=header)
        tree.column(col, width=width)
    tree.pack(fill="both", expand=True, pady=6)

    estado_filtros = {"paciente": None, "medicine_id": None, "usuario": None}

    def _limpar_placeholder_data(valor):
        valor = (valor or "").strip()
        return None if valor in ("", "AAAA-MM-DD") else valor

    def obter_filtros():
        paciente = paciente_entry.get().strip() or None
        clinica = clinica_entry.get().strip() or None
        data_inicio = _limpar_placeholder_data(data_ini_entry.get())
        data_fim = _limpar_placeholder_data(data_fim_entry.get())
        medicine_id = med_lookup.get(med_combo.get())
        usuario = user_lookup.get(user_combo.get()) if acesso_total else nusp
        return paciente, medicine_id, usuario, clinica, data_inicio, data_fim

    def carregar_tabela():
        for iid in tree.get_children():
            tree.delete(iid)
        paciente, medicine_id, usuario, clinica, data_inicio, data_fim = obter_filtros()
        estado_filtros["paciente"] = paciente
        estado_filtros["medicine_id"] = medicine_id
        estado_filtros["usuario"] = usuario
        estado_filtros["clinica"] = clinica
        estado_filtros["data_inicio"] = data_inicio
        estado_filtros["data_fim"] = data_fim
        eventos = get_events(patient_filter=paciente, medicine_id=medicine_id, nusp_filter=usuario, current_user=nusp, can_view_all=acesso_total, clinic_filter=clinica, start_date=data_inicio, end_date=data_fim)
        for ev in eventos:
            tree.insert("", "end", values=(
                ev.get("created_at"), ev.get("event_type"), ev.get("nusp"), ev.get("patient_name") or "",
                ev.get("doctor") or "", ev.get("sector") or "", ev.get("medicine_name") or "",
                ev.get("qrcode") or "", ev.get("details") or ""
            ))
        total_var.set(f"{len(eventos)} evento(s) encontrado(s)")

    def limpar_filtros():
        paciente_entry.delete(0, tk.END)
        clinica_entry.delete(0, tk.END)
        data_ini_entry.delete(0, tk.END)
        data_ini_entry.insert(0, "AAAA-MM-DD")
        data_fim_entry.delete(0, tk.END)
        data_fim_entry.insert(0, "AAAA-MM-DD")
        med_combo.current(0)
        if acesso_total:
            user_combo.current(0)
        carregar_tabela()

    btn_filtros = tk.Frame(wrapper)
    btn_filtros.pack(anchor="w", pady=(0, 6))
    tk.Button(btn_filtros, text="Aplicar filtros", command=carregar_tabela).pack(side="left", padx=(0, 6))
    tk.Button(btn_filtros, text="Limpar filtros", command=limpar_filtros).pack(side="left", padx=6)
    total_var = tk.StringVar(value="")
    tk.Label(btn_filtros, textvariable=total_var, fg="#555").pack(side="left", padx=12)

    def exportar(tipo):
        try:
            paciente, medicine_id, usuario, clinica, data_inicio, data_fim = obter_filtros()
            ext = {"pdf": ".pdf", "csv": ".csv", "html": ".html"}[tipo]
            kwargs = dict(patient_filter=paciente, medicine_id=medicine_id, nusp_filter=usuario, current_user=nusp, can_view_all=acesso_total, clinic_filter=clinica, start_date=data_inicio, end_date=data_fim)
            if tipo == "pdf":
                filepath = os.path.join(tempfile.gettempdir(), f"golgi_relatorio_filtrado_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf")
                saved = export_events_pdf(filepath, **kwargs)
                _open_file_for_printing(saved)
                messagebox.showinfo("Relatório aberto", "O relatório PDF foi gerado e aberto no visualizador padrão para impressão.")
            else:
                filepath = filedialog.asksaveasfilename(defaultextension=ext, filetypes=[(tipo.upper(), f"*{ext}")])
                if not filepath:
                    return
                if tipo == "csv":
                    saved = export_events_csv(filepath, **kwargs)
                else:
                    saved = export_events_html(filepath, **kwargs)
                messagebox.showinfo("Relatório gerado", f"Arquivo salvo em:\n{saved}")
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível gerar relatório.\n{erro}")

    btns = tk.Frame(wrapper)
    btns.pack(anchor="w", pady=8)
    tk.Button(btns, text="Gerar PDF filtrado", command=lambda: exportar("pdf")).pack(side="left", padx=(0, 6))
    if acesso_total:
        tk.Button(btns, text="Gerar CSV filtrado", command=lambda: exportar("csv")).pack(side="left", padx=6)
        tk.Button(btns, text="Gerar HTML filtrado", command=lambda: exportar("html")).pack(side="left", padx=6)
    else:
        tk.Label(btns, text="Usuários operacionais exportam apenas PDF.", fg=COLORS["muted"], bg=COLORS["bg"]).pack(side="left", padx=10)
    tk.Button(wrapper, text="Voltar ao menu", command=lambda: menu_tipo(root, nusp)).pack(anchor="w", pady=6)
    carregar_tabela()



# ---------------- Modo teste de usabilidade ----------------
def mostrar_modo_teste(root, nusp):
    wrapper = frame_base(root, "Modo teste de usabilidade", nusp)
    info_banner(
        wrapper,
        "Use esta tela como apoio do observador. O participante deve executar as tarefas no app principal; aqui você prepara os dados e registra tempo, erros, ajuda e percepção da interface.",
    ).pack(fill="x", pady=(0, 12))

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
    top.pack(fill="x", pady=(0, 12))
    tk.Label(top, text="Preparação dos dados", font=("Arial", 16, "bold"), fg=COLORS["text"], bg=COLORS["surface"]).pack(anchor="w")
    tk.Label(top, text="Como o app de prescrição não será testado com a farmácia, este botão cria prescrições e códigos de barras fictícios diretamente no banco local.", fg=COLORS["muted"], bg=COLORS["surface"], wraplength=1100, justify="left").pack(anchor="w", pady=(4, 8))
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

    tk.Button(top, text="Preparar dados de teste", command=preparar_dados).pack(anchor="w", pady=(2, 8))
    tk.Label(top, textvariable=dados_var, fg=COLORS["muted"], bg=COLORS["surface"], wraplength=1150, justify="left").pack(anchor="w")

    painel = tk.Frame(wrapper, bg=COLORS["bg"])
    painel.pack(fill="both", expand=True)

    esquerda = make_card(painel)
    esquerda.pack(side="left", fill="both", expand=True, padx=(0, 8), pady=4)
    direita = make_card(painel)
    direita.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=4)

    tk.Label(esquerda, text="Roteiro de tarefas", font=("Arial", 16, "bold"), fg=COLORS["text"], bg=COLORS["surface"]).pack(anchor="w", pady=(0, 6))
    lista = tk.Listbox(esquerda, height=10, width=58)
    lista.pack(fill="x", pady=(0, 8))
    for t in tarefas:
        lista.insert(tk.END, f"{t['code']} - {t['title']}")
    tarefa_texto = tk.Text(esquerda, height=11, width=70, wrap="word")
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

    tk.Label(direita, text="Registro da tarefa", font=("Arial", 16, "bold"), fg=COLORS["text"], bg=COLORS["surface"]).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))

    tk.Label(direita, text="Código do participante:", bg=COLORS["surface"]).grid(row=1, column=0, sticky="w", pady=3)
    participante_entry = tk.Entry(direita, width=18)
    participante_entry.insert(0, "P01")
    participante_entry.grid(row=1, column=1, sticky="w", pady=3)

    tk.Label(direita, text="Perfil:", bg=COLORS["surface"]).grid(row=1, column=2, sticky="w", padx=(16, 4), pady=3)
    perfil_combo = ttk.Combobox(direita, values=["Farmacêutico", "Operacional", "Outro"], state="readonly", width=18)
    perfil_combo.current(1)
    perfil_combo.grid(row=1, column=3, sticky="w", pady=3)

    status_var = tk.StringVar(value="Nenhuma tarefa em andamento.")
    tk.Label(direita, textvariable=status_var, fg=COLORS["primary"], bg=COLORS["surface"], wraplength=600, justify="left").grid(row=2, column=0, columnspan=4, sticky="w", pady=(8, 8))

    task_state = {"start": None, "clicks": 0, "active": False}

    def contar_clique(event=None):
        if task_state.get("active"):
            task_state["clicks"] += 1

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
        root.bind_all("<Button-1>", contar_clique, add="+")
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
    controls.grid(row=3, column=0, columnspan=4, sticky="w", pady=(0, 8))
    tk.Button(controls, text="Iniciar tarefa", command=iniciar_tarefa).pack(side="left", padx=(0, 8))
    tk.Button(controls, text="Salvar resultado da tarefa", command=finalizar_tarefa).pack(side="left", padx=8)

    tk.Label(direita, text="Resultado:", bg=COLORS["surface"]).grid(row=4, column=0, sticky="w", pady=3)
    resultado_combo = ttk.Combobox(direita, values=["Concluiu sem ajuda", "Concluiu com ajuda", "Não concluiu", "Erro crítico / risco"], state="readonly", width=22)
    resultado_combo.current(0)
    resultado_combo.grid(row=4, column=1, sticky="w", pady=3)

    tk.Label(direita, text="Pedidos de ajuda:", bg=COLORS["surface"]).grid(row=4, column=2, sticky="w", padx=(16, 4), pady=3)
    ajuda_spin = tk.Spinbox(direita, from_=0, to=20, width=5)
    ajuda_spin.grid(row=4, column=3, sticky="w", pady=3)

    tk.Label(direita, text="Erros/hesitações:", bg=COLORS["surface"]).grid(row=5, column=0, sticky="w", pady=3)
    erros_spin = tk.Spinbox(direita, from_=0, to=20, width=5)
    erros_spin.grid(row=5, column=1, sticky="w", pady=3)

    def spin(row, col, label):
        tk.Label(direita, text=label, bg=COLORS["surface"]).grid(row=row, column=col, sticky="w", padx=(0 if col==0 else 16, 4), pady=3)
        sp = tk.Spinbox(direita, from_=1, to=5, width=5)
        sp.delete(0, tk.END); sp.insert(0, "4")
        sp.grid(row=row, column=col+1, sticky="w", pady=3)
        return sp

    facilidade_spin = spin(6, 0, "Facilidade (1-5):")
    seguranca_spin = spin(6, 2, "Segurança percebida (1-5):")
    conforto_spin = spin(7, 0, "Conforto visual (1-5):")
    confianca_spin = spin(7, 2, "Confiança para uso (1-5):")

    tk.Label(direita, text="Notas do observador / falas do usuário:", bg=COLORS["surface"]).grid(row=8, column=0, columnspan=4, sticky="w", pady=(8, 3))
    notas_text = tk.Text(direita, height=6, width=70, wrap="word")
    notas_text.grid(row=9, column=0, columnspan=4, sticky="ew", pady=(0, 8))

    tk.Label(direita, text="Perguntas rápidas ao final de cada tarefa: O que você esperava que acontecesse? A mensagem estava clara? A letra/cor cansou? Você se sentiria seguro fazendo isso em plantão?", bg=COLORS["surface"], fg=COLORS["muted"], wraplength=650, justify="left").grid(row=10, column=0, columnspan=4, sticky="w")

    resultados_frame = make_card(wrapper)
    resultados_frame.pack(fill="both", expand=True, pady=(12, 6))
    tk.Label(resultados_frame, text="Resultados já registrados", font=("Arial", 16, "bold"), fg=COLORS["text"], bg=COLORS["surface"]).pack(anchor="w", pady=(0, 6))
    cols = ("part", "perfil", "tarefa", "dur", "res", "ajuda", "erros", "cliques", "fac", "seg", "conf")
    tree = ttk.Treeview(resultados_frame, columns=cols, show="headings", height=8)
    for col, head, width in [
        ("part", "Participante", 110), ("perfil", "Perfil", 120), ("tarefa", "Tarefa", 80), ("dur", "Duração", 90),
        ("res", "Resultado", 160), ("ajuda", "Ajuda", 70), ("erros", "Erros", 70), ("cliques", "Cliques", 70),
        ("fac", "Facil.", 70), ("seg", "Seg.", 70), ("conf", "Conf.", 70),
    ]:
        tree.heading(col, text=head); tree.column(col, width=width)
    tree.pack(fill="both", expand=True)

    def carregar_resultados():
        for iid in tree.get_children():
            tree.delete(iid)
        for r in list_usability_test_results()[:30]:
            tree.insert("", "end", values=(r.get("participant_code"), r.get("participant_profile"), r.get("task_code"), r.get("duration_seconds"), r.get("outcome"), r.get("help_count"), r.get("error_count"), r.get("click_count"), r.get("ease_score"), r.get("safety_score"), r.get("confidence_score")))

    export_frame = tk.Frame(resultados_frame, bg=COLORS["surface"])
    export_frame.pack(anchor="w", pady=8)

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

    tk.Button(export_frame, text="Exportar resultados em PDF", command=lambda: exportar_resultado("pdf")).pack(side="left", padx=(0, 8))
    if usuario_tem_acesso_total(nusp):
        tk.Button(export_frame, text="Exportar resultados em CSV", command=lambda: exportar_resultado("csv")).pack(side="left", padx=8)
    tk.Button(export_frame, text="Voltar ao menu", command=lambda: menu_tipo(root, nusp)).pack(side="left", padx=8)
    carregar_resultados()



# ---------------- Ajustes pós-teste com técnicos da farmácia — v17 ----------------
CLINIC_OPTIONS = ["Clínica Médica", "Clínica Cirúrgica", "Pediatria", "Pronto-Socorro", "UTI"]
STATUS_OPTIONS = ["Todos", "PENDENTE", "PARCIAL", "DISPENSADA"]


def _format_date_entry(event, entry):
    """Máscara simples dd/mm/aaaa: o usuário digita números e as barras aparecem."""
    raw = ''.join(ch for ch in entry.get() if ch.isdigit())[:8]
    parts = []
    if len(raw) >= 2:
        parts.append(raw[:2])
        if len(raw) >= 4:
            parts.append(raw[2:4])
            parts.append(raw[4:])
        else:
            parts.append(raw[2:])
    else:
        parts.append(raw)
    formatted = '/'.join([p for p in parts if p])
    if entry.get() != formatted:
        pos = len(formatted)
        entry.delete(0, tk.END)
        entry.insert(0, formatted)
        entry.icursor(pos)


def _trace_auto_filter(vars_, callback):
    for v in vars_:
        try:
            v.trace_add("write", lambda *_: callback())
        except Exception:
            pass


def _get_prescription_status(p):
    return str(p.get("status") or "PENDENTE").upper()


def _filtrar_ordenar_prescricoes_v17(rows, matricula=None, medico=None, clinica=None, status=None, ordenar_por="Turno"):
    def contains(value, term):
        if not term:
            return True
        return term.lower() in str(value or "").lower()
    matricula = (matricula or "").strip()
    medico = (medico or "").strip()
    clinica = (clinica or "").strip()
    status = (status or "Todos").strip().upper()
    filtradas = []
    for p in rows:
        if not contains(p.get("patient_record"), matricula):
            continue
        if not contains(p.get("doctor"), medico):
            continue
        if clinica and clinica != "Todas" and str(p.get("sector") or "") != clinica:
            continue
        if status and status != "TODOS" and _get_prescription_status(p) != status:
            continue
        filtradas.append(p)
    if ordenar_por == "Matrícula":
        filtradas.sort(key=lambda p: (str(p.get("patient_record") or ""), _prescricao_datetime(p)))
    elif ordenar_por == "Clínica":
        filtradas.sort(key=lambda p: (str(p.get("sector") or ""), str(p.get("shift") or ""), _prescricao_datetime(p)))
    elif ordenar_por == "Status":
        filtradas.sort(key=lambda p: (_get_prescription_status(p), _prescricao_datetime(p)))
    else:
        order = {"MANHA": 0, "TARDE": 1, "NOITE": 2}
        filtradas.sort(key=lambda p: (order.get(str(p.get("shift") or ""), 9), _prescricao_datetime(p)))
    return filtradas


def mostrar_prescricoes(root, nusp, filtro_turno=None):
    titulo = "Prescrições - 24h antes/depois" if not filtro_turno else f"Prescrições - {shift_label(filtro_turno)}"
    wrapper = frame_base(root, titulo, nusp)
    info_banner(wrapper, "Use os filtros para localizar prescrições por matrícula, clínica e status. Os filtros atualizam a lista automaticamente.").pack(fill="x", pady=(0, 10))

    turno_frame = tk.Frame(wrapper, bg=COLORS["bg"])
    turno_frame.pack(anchor="w", pady=(0, 8))
    for txt, sh in [("Manhã", "MANHA"), ("Tarde", "TARDE"), ("Noite", "NOITE"), ("Todos os turnos", None)]:
        tk.Button(turno_frame, text=txt, height=2, width=18, command=lambda sh=sh: mostrar_prescricoes(root, nusp, sh)).pack(side="left", padx=4)

    filtro_card = make_card(wrapper, padx=14, pady=12)
    filtro_card.pack(anchor="w", fill="x", pady=(0, 10))
    tk.Label(filtro_card, text="Filtros automáticos", font=("Arial", 14, "bold"), bg=COLORS["surface"], fg=COLORS["text"]).grid(row=0, column=0, columnspan=8, sticky="w", pady=(0, 6))

    matricula_var = tk.StringVar()
    medico_var = tk.StringVar()
    clinica_var = tk.StringVar(value="Todas")
    status_var = tk.StringVar(value="Todos")
    ordenar_var = tk.StringVar(value="Turno")

    tk.Label(filtro_card, text="Matrícula:", bg=COLORS["surface"]).grid(row=1, column=0, sticky="w", padx=(0, 4), pady=3)
    tk.Entry(filtro_card, textvariable=matricula_var, width=22).grid(row=1, column=1, sticky="w", padx=(0, 12), pady=3)
    tk.Label(filtro_card, text="Médico:", bg=COLORS["surface"]).grid(row=1, column=2, sticky="w", padx=(0, 4), pady=3)
    tk.Entry(filtro_card, textvariable=medico_var, width=24).grid(row=1, column=3, sticky="w", padx=(0, 12), pady=3)
    tk.Label(filtro_card, text="Clínica:", bg=COLORS["surface"]).grid(row=2, column=0, sticky="w", padx=(0, 4), pady=3)
    clinica_combo = ttk.Combobox(filtro_card, textvariable=clinica_var, values=["Todas"] + CLINIC_OPTIONS, state="readonly", width=24)
    clinica_combo.grid(row=2, column=1, sticky="w", padx=(0, 12), pady=3)
    tk.Label(filtro_card, text="Status:", bg=COLORS["surface"]).grid(row=2, column=2, sticky="w", padx=(0, 4), pady=3)
    status_combo = ttk.Combobox(filtro_card, textvariable=status_var, values=STATUS_OPTIONS, state="readonly", width=18)
    status_combo.grid(row=2, column=3, sticky="w", padx=(0, 12), pady=3)
    tk.Label(filtro_card, text="Ordenar por:", bg=COLORS["surface"]).grid(row=3, column=0, sticky="w", padx=(0, 4), pady=3)
    ordenar_combo = ttk.Combobox(filtro_card, textvariable=ordenar_var, values=["Turno", "Matrícula", "Clínica", "Status"], state="readonly", width=18)
    ordenar_combo.grid(row=3, column=1, sticky="w", padx=(0, 12), pady=3)
    total_var = tk.StringVar(value="")
    tk.Label(filtro_card, textvariable=total_var, bg=COLORS["surface"], fg=COLORS["muted"]).grid(row=3, column=2, columnspan=3, sticky="w", padx=8)

    list_frame = tk.Frame(wrapper, bg=COLORS["bg"])
    list_frame.pack(anchor="w", fill="both", expand=True)
    base_rows = buscar_dispensacoes_pendentes(filtro_turno)

    def render_lista():
        for child in list_frame.winfo_children():
            child.destroy()
        rows = _filtrar_ordenar_prescricoes_v17(base_rows, matricula_var.get(), medico_var.get(), clinica_var.get(), status_var.get(), ordenar_var.get())
        total_var.set(f"{len(rows)} prescrição(ões) encontrada(s)")
        if not rows:
            tk.Label(list_frame, text="Nenhuma prescrição encontrada para os filtros atuais.", bg=COLORS["bg"]).pack(anchor="w")
            return
        for prescricao in rows:
            status = _get_prescription_status(prescricao)
            rec = " | contínua" if prescricao.get('recurrence_interval_hours') else ""
            texto = (
                f"Matrícula: {prescricao.get('patient_record') or '-'} | Clínica: {prescricao.get('sector') or '-'} | "
                f"Turno: {shift_label(prescricao.get('shift'))} | Status: {status}{rec}"
            )
            if status == "DISPENSADA":
                bg = COLORS["success_soft"]
            elif status == "PARCIAL":
                bg = COLORS["warning_soft"]
            else:
                bg = COLORS["surface"]
            tk.Button(list_frame, text=texto, justify="left", anchor="w", width=105, height=2, bg=bg,
                      command=lambda p=prescricao: mostrar_dispensacao(root, nusp, p)).pack(anchor="w", pady=4)

    def limpar_filtros():
        matricula_var.set(""); medico_var.set(""); clinica_var.set("Todas"); status_var.set("Todos"); ordenar_var.set("Turno"); render_lista()
    tk.Button(filtro_card, text="Limpar filtros", command=limpar_filtros).grid(row=3, column=4, sticky="w", padx=6)
    _trace_auto_filter([matricula_var, medico_var, clinica_var, status_var, ordenar_var], render_lista)
    render_lista()
    add_fixed_footer(wrapper, [("Voltar ao menu", lambda: menu_tipo(root, nusp))])


def mostrar_dispensacao(root, nusp, prescricao):
    wrapper = frame_base(root, "Dispensação - prescrição", nusp)
    tk.Label(wrapper, text=(
        f"Matrícula: {prescricao.get('patient_record') or '-'} | Paciente: {prescricao.get('patient_name') or '-'} | Clínica: {prescricao.get('sector') or '-'}\n"
        f"Turno: {shift_label(prescricao.get('shift'))} | Status: {prescricao.get('status') or 'PENDENTE'}"
    ), font=("Arial", 12, "bold"), justify="left").pack(anchor="w", pady=6)
    tk.Label(wrapper, text="Selecione os itens que deseja dispensar ou use Dispensar todos.", fg=COLORS["muted"]).pack(anchor="w", pady=(0, 8))

    items = get_prescription_items(prescricao["id"])
    selected_vars = {}
    list_frame = make_card(wrapper, padx=12, pady=10)
    list_frame.pack(fill="x", expand=False, pady=(0, 10))
    for item in items:
        dispensed_count = get_item_dispensed_count(item["id"])
        quantity = int(item.get("quantity") or 1)
        remaining = max(quantity - dispensed_count, 0)
        var = tk.BooleanVar(value=remaining > 0)
        selected_vars[item["id"]] = (var, item)
        row = tk.Frame(list_frame, bg=COLORS["surface"], pady=3)
        row.pack(fill="x", anchor="w")
        cb = tk.Checkbutton(row, variable=var, bg=COLORS["surface"], state=("normal" if remaining > 0 else "disabled"))
        cb.pack(side="left")
        label = f"{item['name']} {item.get('concentration') or ''} | qtd: {quantity} | dispensado: {dispensed_count}/{quantity} | posição: {item.get('position_label') or '-'} | status: {item.get('status')}"
        tk.Label(row, text=label, width=105, anchor="w", bg=COLORS["surface"]).pack(side="left")

    action_frame = tk.Frame(wrapper, bg=COLORS["bg"])
    action_frame.pack(anchor="w", pady=10)
    def selected_items(all_items=False):
        result=[]
        for _iid,(var,it) in selected_vars.items():
            if all_items or var.get():
                if max(int(it.get("quantity") or 1) - get_item_dispensed_count(it["id"]), 0) > 0:
                    result.append(it)
        return result
    tk.Button(action_frame, text="Dispensar todos", height=2, command=lambda: dispensar_itens_lote(root, nusp, prescricao, selected_items(True))).pack(side="left", padx=(0, 8))
    tk.Button(action_frame, text="Dispensar apenas selecionados", height=2, command=lambda: dispensar_itens_lote(root, nusp, prescricao, selected_items(False))).pack(side="left", padx=8)
    tk.Button(action_frame, text="Gerar relatório impresso", height=2, command=lambda: gerar_relatorio_dispensacao(root, nusp, prescricao)).pack(side="left", padx=8)
    tk.Button(action_frame, text="Estornar medicamento", height=2, command=lambda: mostrar_estorno(root, nusp, prescricao)).pack(side="left", padx=8)
    add_fixed_footer(wrapper, [("Voltar para prescrições", lambda: mostrar_prescricoes(root, nusp)), ("Voltar ao menu", lambda: menu_tipo(root, nusp))])


def dispensar_itens_lote(root, nusp, prescricao, items):
    if not items:
        messagebox.showwarning("Nenhum item", "Selecione ao menos um item pendente para dispensar.")
        return

    ok, erros, enviados = _enviar_coordenadas_lote(items)
    if not ok:
        erro_txt = "\n".join(erros[:6])
        continuar = messagebox.askyesno(
            "Falha ao enviar ao robô",
            f"Não foi possível enviar as coordenadas à ESP32:\n\n{erro_txt}\n\n"
            "Deseja continuar mesmo assim (apenas baixa no banco, sem movimentar o robô)?",
        )
        if not continuar:
            return
    wrapper = frame_base(root, "Bipagem consolidada da dispensação", nusp)
    info_banner(wrapper, "Bipe todos os medicamentos listados. A baixa só será registrada ao clicar em Confirmar baixa.").pack(fill="x", pady=(0, 10))
    tk.Label(wrapper, text=f"Matrícula: {prescricao.get('patient_record') or '-'} | Clínica: {prescricao.get('sector') or '-'} | Turno: {shift_label(prescricao.get('shift'))}", font=("Arial", 12, "bold")).pack(anchor="w", pady=6)
    entries=[]
    frame=make_card(wrapper, padx=12, pady=10)
    frame.pack(anchor="w", fill="x")
    rowi=0
    for item in items:
        quantity=int(item.get("quantity") or 1); already=get_item_dispensed_count(item["id"]); remaining=max(quantity-already,0)
        for j in range(remaining):
            tk.Label(frame, text=f"{item['name']} {item.get('concentration') or ''} — unidade {already+j+1}/{quantity}", bg=COLORS["surface"], width=55, anchor="w").grid(row=rowi, column=0, sticky="w", pady=3)
            e=tk.Entry(frame, width=45)
            e.grid(row=rowi, column=1, sticky="w", pady=3, padx=6)
            entries.append((item,e))
            rowi+=1
    status_var=tk.StringVar(value="")
    tk.Label(wrapper, textvariable=status_var, fg=COLORS["danger"], wraplength=1000, justify="left").pack(anchor="w", pady=8)

    def validar_codigos():
        seen=set(); errors=[]
        for item,e in entries:
            qr=e.get().strip()
            if not qr:
                errors.append("Há campos de código de barras em branco."); continue
            if qr in seen:
                errors.append(f"Código repetido: {qr}"); continue
            seen.add(qr)
            su=get_stock_unit_by_qrcode(qr)
            if not su:
                errors.append(f"{qr}: código não encontrado no estoque."); continue
            if int(su.get("medicine_id")) != int(item.get("medicine_id")):
                errors.append(f"{qr}: pertence a {su.get('medicine_name')}, mas era esperado {item.get('name')}."); continue
            if su.get("status") != "EM_ESTOQUE":
                errors.append(f"{qr}: status atual {su.get('status')}; não pode ser dispensado."); continue
            exp=su.get("expiration")
            if exp:
                try:
                    if datetime.strptime(str(exp), "%Y-%m-%d").date() < datetime.now().date():
                        errors.append(f"{qr}: unidade vencida em {exp}.")
                except Exception:
                    errors.append(f"{qr}: validade inválida ({exp}).")
        return errors

    def confirmar():
        errors = validar_codigos()
        if errors:
            status_var.set("Não foi possível confirmar. Verifique na máquina e use 'Dispensar novamente'.\n" + "\n".join(errors[:8]))
            return

        envio_errors = []
        for item, e in entries:
            label = item.get("position_label")
            if not label:
                envio_errors.append(f"{item.get('name')}: medicamento sem posição cadastrada")
                continue
            ok, motivo = _enviar_coordenadas(label)
            if not ok:
                envio_errors.append(f"{item.get('name')} ({label}): {motivo}")
        if envio_errors:
            status_var.set("Não foi possível enviar as coordenadas ao robô:\n" + "\n".join(envio_errors[:6]))
            return

        try:
            for item, e in entries:
                save_dispensation(nusp, prescricao["id"], item["id"], e.get().strip())
            messagebox.showinfo("Baixa registrada", f"{len(entries)} unidade(s) dispensada(s) com rastreabilidade.")
            mostrar_dispensacao(root, nusp, prescricao)
        except Exception as erro:
            status_var.set(f"Erro ao salvar: {erro}\nVerifique o equipamento e clique em Dispensar novamente.")

    def limpar_para_tentar():
        for _item,e in entries:
            e.delete(0, tk.END)
        status_var.set("Campos limpos. Verifique fisicamente o estoque antes de bipar novamente.")
        entries[0][1].focus_set()

    btns=tk.Frame(wrapper, bg=COLORS["bg"]); btns.pack(anchor="w", pady=12)
    tk.Button(btns, text="Confirmar baixa", command=confirmar).pack(side="left", padx=(0,8))
    tk.Button(btns, text="Dispensar novamente", command=limpar_para_tentar).pack(side="left", padx=8)
    tk.Button(btns, text="Pausar para emergência", command=lambda: mostrar_prescricoes(root, nusp)).pack(side="left", padx=8)
    add_fixed_footer(wrapper, [("Voltar para prescrição", lambda: mostrar_dispensacao(root, nusp, prescricao)), ("Voltar ao menu", lambda: menu_tipo(root, nusp))])


def gerenciar_estoque(root, nusp, preselected_medicine_id=None):
    wrapper = frame_base(root, "Gerenciamento de estoque / reestocagem", nusp)
    info_banner(wrapper, "Bipe várias unidades e salve todas de uma vez. Erros de validade, duplicidade ou código inválido aparecem antes de salvar.").pack(fill="x", pady=(0, 10))
    values, lookup = _medicine_combo_values()
    if not values:
        tk.Label(wrapper, text="Nenhum tipo de medicamento cadastrado.").pack(anchor="w")
        add_fixed_footer(wrapper, [("Voltar ao menu", lambda: menu_tipo(root, nusp))])
        return
    form = tk.Frame(wrapper, bg=COLORS["bg"]); form.pack(anchor="w")
    tk.Label(form, text="Tipo de medicamento:").grid(row=0, column=0, sticky="w", pady=3)
    combo = ttk.Combobox(form, values=values, width=58, state="readonly")
    combo.grid(row=0, column=1, pady=3, padx=6)
    selected_index=0
    if preselected_medicine_id is not None:
        for idx,label in enumerate(values):
            if int(lookup[label]["id"]) == int(preselected_medicine_id): selected_index=idx; break
    combo.current(selected_index)
    tk.Label(form, text="Validade (dd/mm/aaaa):").grid(row=1, column=0, sticky="w", pady=3)
    validade_entry=tk.Entry(form, width=18)
    validade_entry.grid(row=1, column=1, sticky="w", pady=3, padx=6)
    validade_entry.bind("<KeyRelease>", lambda e: _format_date_entry(e, validade_entry))
    tk.Label(form, text="Código de barras:").grid(row=2, column=0, sticky="w", pady=3)
    codigo_entry=tk.Entry(form, width=42)
    codigo_entry.grid(row=2, column=1, sticky="w", pady=3, padx=6)
    tree=ttk.Treeview(wrapper, columns=("codigo","validade","status"), show="headings", height=10)
    for c,h,w in [("codigo","Código de barras",230),("validade","Validade",130),("status","Status",360)]:
        tree.heading(c,text=h); tree.column(c,width=w)
    tree.pack(anchor="w", fill="x", pady=10)
    staged=[]
    status_var=tk.StringVar(value="")
    tk.Label(wrapper, textvariable=status_var, fg=COLORS["danger"], wraplength=1000).pack(anchor="w")
    def bipar():
        code=codigo_entry.get().strip(); exp=validade_entry.get().strip()
        if not code:
            status_var.set("Informe o código de barras."); return
        try:
            exp_norm=normalize_expiration_date(exp)
            # add_stock_unit fará a validação final de vencimento/duplicidade. Aqui simulamos inserindo em lista temporária.
            if get_stock_unit_by_qrcode(code):
                raise ValueError("Código já cadastrado no estoque.")
            if any(x[0]==code for x in staged):
                raise ValueError("Código já bipado nesta reposição.")
            if datetime.strptime(exp_norm, "%Y-%m-%d").date() < datetime.now().date():
                raise ValueError("Medicamento vencido. Cadastro bloqueado.")
            staged.append((code, exp_norm))
            tree.insert("", "end", values=(code, datetime.strptime(exp_norm, "%Y-%m-%d").strftime("%d/%m/%Y"), "OK - aguardando salvar"))
            codigo_entry.delete(0, tk.END); codigo_entry.focus_set(); status_var.set("")
        except Exception as erro:
            status_var.set(str(erro))
    def salvar_lote():
        if not staged:
            messagebox.showwarning("Sem itens", "Bipe ao menos uma unidade antes de salvar."); return
        try:
            med=lookup[combo.get()]
            for code, exp_norm in staged:
                add_stock_unit(med["id"], code, "", exp_norm, "", "", nusp)
            messagebox.showinfo("Reestoque salvo", f"{len(staged)} unidade(s) salvas no estoque.")
            gerenciar_estoque(root, nusp, preselected_medicine_id=med["id"])
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível salvar o lote.\n{erro}")
    btns=tk.Frame(wrapper,bg=COLORS["bg"]); btns.pack(anchor="w", pady=8)
    tk.Button(btns, text="Bipar / adicionar à lista", command=bipar).pack(side="left", padx=(0,8))
    tk.Button(btns, text="Salvar lote de reestoque", command=salvar_lote).pack(side="left", padx=8)
    tk.Button(btns, text="Limpar lista", command=lambda: (staged.clear(), [tree.delete(i) for i in tree.get_children()], status_var.set(""))).pack(side="left", padx=8)
    add_fixed_footer(wrapper, [("Consultar estoque", lambda: mostrar_estoque(root, nusp)), ("Voltar ao menu", lambda: menu_tipo(root, nusp))])


def mostrar_relatorios(root, nusp):
    wrapper = frame_base(root, "Relatórios e rastreabilidade", nusp)
    acesso_total = usuario_tem_acesso_total(nusp)
    tk.Label(wrapper, text=("Farmacêuticos podem ver todos os usuários." if acesso_total else "Usuários operacionais visualizam apenas suas próprias transações."), fg="#555").pack(anchor="w", pady=(0,8))
    filtros=make_card(wrapper, padx=12, pady=10); filtros.pack(anchor="w", fill="x", pady=(0,8))
    matricula_var=tk.StringVar(); clinica_var=tk.StringVar(value="Todas"); status_var=tk.StringVar(value="Todos")
    data_ini_var=tk.StringVar(); data_fim_var=tk.StringVar()
    tk.Label(filtros,text="Matrícula:",bg=COLORS["surface"]).grid(row=0,column=0,sticky="w",pady=3)
    tk.Entry(filtros,textvariable=matricula_var,width=22).grid(row=0,column=1,sticky="w",padx=6,pady=3)
    tk.Label(filtros,text="Clínica:",bg=COLORS["surface"]).grid(row=0,column=2,sticky="w",pady=3)
    ttk.Combobox(filtros,textvariable=clinica_var,values=["Todas"]+CLINIC_OPTIONS,state="readonly",width=24).grid(row=0,column=3,sticky="w",padx=6,pady=3)
    tk.Label(filtros,text="Status:",bg=COLORS["surface"]).grid(row=0,column=4,sticky="w",pady=3)
    ttk.Combobox(filtros,textvariable=status_var,values=STATUS_OPTIONS,state="readonly",width=16).grid(row=0,column=5,sticky="w",padx=6,pady=3)
    tk.Label(filtros,text="Data inicial:",bg=COLORS["surface"]).grid(row=1,column=0,sticky="w",pady=3)
    data_ini=tk.Entry(filtros,textvariable=data_ini_var,width=14); data_ini.grid(row=1,column=1,sticky="w",padx=6,pady=3); data_ini.bind("<KeyRelease>", lambda e:_format_date_entry(e,data_ini))
    tk.Label(filtros,text="Data final:",bg=COLORS["surface"]).grid(row=1,column=2,sticky="w",pady=3)
    data_fim=tk.Entry(filtros,textvariable=data_fim_var,width=14); data_fim.grid(row=1,column=3,sticky="w",padx=6,pady=3); data_fim.bind("<KeyRelease>", lambda e:_format_date_entry(e,data_fim))
    meds=list_medicines(); med_values=["Todos"]; med_lookup={"Todos":None}
    for med in meds:
        lab=f"{med['id']} - {med['name']} {med.get('concentration') or ''}"; med_values.append(lab); med_lookup[lab]=med["id"]
    med_var=tk.StringVar(value="Todos")
    tk.Label(filtros,text="Medicamento:",bg=COLORS["surface"]).grid(row=1,column=4,sticky="w",pady=3)
    ttk.Combobox(filtros,textvariable=med_var,values=med_values,state="readonly",width=34).grid(row=1,column=5,sticky="w",padx=6,pady=3)
    users=list_users(); user_values=["Todos"] if acesso_total else [f"{nusp} - meu usuário"]; user_lookup={"Todos":None, f"{nusp} - meu usuário":nusp}
    if acesso_total:
        for u in users:
            lab=f"{u['nusp']} - {u['name']}"; user_values.append(lab); user_lookup[lab]=u["nusp"]
    user_var=tk.StringVar(value=user_values[0])
    tk.Label(filtros,text="Usuário:",bg=COLORS["surface"]).grid(row=2,column=0,sticky="w",pady=3)
    ttk.Combobox(filtros,textvariable=user_var,values=user_values,state=("readonly" if acesso_total else "disabled"),width=30).grid(row=2,column=1,sticky="w",padx=6,pady=3)
    total_var=tk.StringVar(value="")
    tk.Label(filtros,textvariable=total_var,bg=COLORS["surface"],fg=COLORS["muted"]).grid(row=2,column=2,columnspan=4,sticky="w")
    # seleção de colunas
    cols_info=[("created_at","Horário"),("event_type","Evento"),("nusp","Usuário"),("patient_record","Matrícula"),("patient_name","Paciente"),("doctor","Médico"),("sector","Clínica"),("medicine_name","Medicamento"),("qrcode","Código"),("prescription_status","Status"),("details","Detalhes")]
    col_card=make_card(wrapper,padx=12,pady=10); col_card.pack(anchor="w",fill="x",pady=(0,8))
    tk.Label(col_card,text="Colunas do relatório",font=("Arial",14,"bold"),bg=COLORS["surface"]).grid(row=0,column=0,columnspan=6,sticky="w")
    col_vars={}
    default_cols={"created_at","event_type","nusp","patient_record","sector","medicine_name","qrcode","prescription_status"}
    for i,(key,label) in enumerate(cols_info):
        v=tk.BooleanVar(value=key in default_cols); col_vars[key]=v
        tk.Checkbutton(col_card,text=label,variable=v,bg=COLORS["surface"]).grid(row=1+i//6,column=i%6,sticky="w",padx=6)
    columns=("hora","evento","usuario","matricula","paciente","medico","clinica","med","codigo","status","det")
    tree=ttk.Treeview(wrapper,columns=columns,show="headings",height=12)
    headers=[("hora","Horário",120),("evento","Evento",110),("usuario","Usuário",80),("matricula","Matrícula",120),("paciente","Paciente",130),("medico","Médico",120),("clinica","Clínica",120),("med","Medicamento",130),("codigo","Código",120),("status","Status",100),("det","Detalhes",250)]
    for c,h,w in headers: tree.heading(c,text=h); tree.column(c,width=w)
    tree.pack(fill="both",expand=True,pady=6)
    def _date_to_iso(v):
        v=(v or "").strip()
        if not v: return None
        return normalize_expiration_date(v)
    def obter():
        return dict(patient_filter=matricula_var.get().strip() or None, medicine_id=med_lookup.get(med_var.get()), nusp_filter=(user_lookup.get(user_var.get()) if acesso_total else nusp), current_user=nusp, can_view_all=acesso_total, clinic_filter=(None if clinica_var.get()=="Todas" else clinica_var.get()), start_date=_date_to_iso(data_ini_var.get()), end_date=_date_to_iso(data_fim_var.get()), status_filter=(None if status_var.get()=="Todos" else status_var.get()))
    def carregar():
        for iid in tree.get_children(): tree.delete(iid)
        try:
            kwargs=obter(); eventos=get_events(**kwargs)
            for ev in eventos:
                tree.insert("","end",values=(ev.get("created_at"),ev.get("event_type"),ev.get("nusp"),ev.get("patient_record") or "",ev.get("patient_name") or "",ev.get("doctor") or "",ev.get("sector") or "",ev.get("medicine_name") or "",ev.get("qrcode") or "",ev.get("prescription_status") or "",ev.get("details") or ""))
            total_var.set(f"{len(eventos)} evento(s) encontrado(s)")
        except Exception as erro:
            total_var.set(f"Filtro inválido: {erro}")
    _trace_auto_filter([matricula_var, clinica_var, status_var, data_ini_var, data_fim_var, med_var, user_var], carregar)
    def limpar():
        matricula_var.set(""); clinica_var.set("Todas"); status_var.set("Todos"); data_ini_var.set(""); data_fim_var.set(""); med_var.set("Todos"); user_var.set(user_values[0]); carregar()
    def exportar_pdf():
        try:
            fields=[k for k,v in col_vars.items() if v.get()]
            if not fields:
                messagebox.showwarning("Colunas", "Selecione ao menos uma coluna para o relatório."); return
            filepath=os.path.join(tempfile.gettempdir(), f"golgi_relatorio_filtrado_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf")
            saved=export_events_pdf(filepath, **obter(), selected_fields=fields)
            _open_file_for_printing(saved)
            messagebox.showinfo("Relatório aberto", "O PDF foi aberto no visualizador padrão. Use Ctrl+P para imprimir.")
        except Exception as erro:
            messagebox.showerror("Erro", f"Não foi possível gerar relatório.\n{erro}")
    btns=tk.Frame(wrapper,bg=COLORS["bg"]); btns.pack(anchor="w",pady=8)
    tk.Button(btns,text="Limpar filtros",command=limpar).pack(side="left",padx=(0,8))
    tk.Button(btns,text="Gerar PDF com colunas selecionadas",command=exportar_pdf).pack(side="left",padx=8)
    if acesso_total:
        tk.Button(btns,text="Gerar CSV completo",command=lambda: export_events_csv(os.path.join(tempfile.gettempdir(), f"golgi_relatorio_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"), **obter())).pack(side="left",padx=8)
    carregar()
    add_fixed_footer(wrapper, [("Voltar ao menu", lambda: menu_tipo(root, nusp))])

def main():
    create_tables()
    seed_demo_data()
    root = tk.Tk()
    root.title(APP_TITLE)
    root.geometry("1360x820")
    root.minsize(1180, 720)
    apply_theme(root)
    mostrar_login(root)
    root.mainloop()


if __name__ == "__main__":
    main()
