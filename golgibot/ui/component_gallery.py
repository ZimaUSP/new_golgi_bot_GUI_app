"""Galeria independente dos componentes de interface, com dados fictícios."""

import tkinter as tk

from golgibot.ui.componentes import bind_page_scroll, layout_buttons, scrollable_content
from golgibot.ui.tabela import DataTable, TableColumn
from golgibot.ui.tema import COLORS, SPACING, configure_window, create_window, plain_label, tk_font
from golgibot.ui.widgets import (
    AlertBanner, Card, ConfirmationDialog, DangerButton, DateField, EmptyState,
    FormField, IconButton, PageHeader, PrimaryButton, ProgressIndicator, SearchField,
    SecondaryButton, SectionHeader, SelectField, StatCard, StatusLabel,
)


def _card(parent, title, description=None):
    card = Card(parent)
    card.pack(fill="x", pady=(0, SPACING["md"]))
    SectionHeader(card.body, title, description).pack(fill="x", pady=(0, SPACING["sm"]))
    return card.body


def _actions(parent, build):
    row = tk.Frame(parent, bg=COLORS["surface"])
    row.pack(fill="x", pady=(SPACING["xs"], 0))
    layout_buttons(row, build(row))


def _show_buttons(parent, notify):
    body = _card(parent, "Botões", "Use Tab para navegar e Enter ou Espaço para acionar.")

    def ask():
        ConfirmationDialog.ask(
            parent, "Confirmação de exemplo", "Confirma a remoção deste item fictício?",
            on_confirm=lambda: notify("Operação fictícia confirmada.", "success"),
            on_cancel=lambda: notify("Operação cancelada.", "warning"),
        )

    _actions(body, lambda row: [
        PrimaryButton(row, "Ação primária", lambda: notify("Ação primária executada.", "success")),
        SecondaryButton(row, "Ação secundária", lambda: notify("Ação secundária executada.")),
        DangerButton(row, "Confirmar remoção", ask),
        IconButton(row, "refresh", lambda: notify("Atualizado."), text="Atualizar"),
    ])
    _actions(body, lambda row: [
        PrimaryButton(row, "Primário", state="disabled"),
        SecondaryButton(row, "Secundário", state="disabled"),
        DangerButton(row, "Destrutivo", state="disabled"),
        IconButton(row, "refresh", text="Atualizar", state="disabled"),
    ])


def _show_surfaces(parent):
    body = _card(parent, "Superfícies")
    StatCard(body, "Unidades disponíveis", 128).pack(anchor="w", fill="x")
    EmptyState(body, "Nenhum resultado", "Altere os filtros para encontrar outros registros.").pack(
        fill="x", pady=(SPACING["sm"], 0))


def _show_fields(parent, notify):
    body = _card(parent, "Campos de formulário")

    def require_name(value):
        if not value.strip():
            raise ValueError("Informe um nome para o item de exemplo.")

    name = FormField(body, "Nome do item", validator=require_name, placeholder_text="Ex.: Item A")
    search = SearchField(body, placeholder_text="Digite e pressione Enter",
                         on_search=lambda value: notify(f"Busca por: {value or 'todos os itens'}"))
    select = SelectField(body, "Setor", ["Farmácia", "Enfermaria", "Ambulatório"],
                         on_select=lambda value: notify(f"Setor selecionado: {value}."))
    select.combo.current(0)
    date = DateField(body, "Data de entrada")
    for field in (name, search, select, date):
        field.pack(fill="x", pady=(0, SPACING["sm"]))
    name.validate()

    def validate_fields():
        results = (name.validate(), date.validate())
        if all(results):
            notify(f"Campos validados. Data em ISO: {date.get_iso()}.", "success")
        else:
            notify("Revise os campos destacados.", "error")

    PrimaryButton(body, "Validar campos", validate_fields).pack(anchor="w")


def _show_feedback(parent):
    body = _card(parent, "Feedback")
    examples = [
        ("info", "Informação", "As ações da galeria usam dados fictícios."),
        ("success", "Concluído", "O exemplo foi processado."),
        ("warning", "Atenção", "Confirme os dados antes de continuar."),
        ("error", "Erro", "O exemplo precisa de correção."),
    ]
    for kind, status, message in examples:
        StatusLabel(body, status, kind=kind).pack(anchor="w", pady=(SPACING["xs"], SPACING["xs"]))
        AlertBanner(body, message, kind).pack(fill="x", pady=(0, SPACING["sm"]))
    StatusLabel(body, "Pendente").pack(anchor="w")
    for title, value in (("Aguardando", 0), ("Em andamento", 0.55), ("Concluído", 1)):
        ProgressIndicator(body, title, value=value).pack(fill="x", pady=(SPACING["sm"], 0))


def _show_table(parent, notify):
    body = _card(parent, "Tabela", "Clique em um cabeçalho ordenável. Use as setas para selecionar e Enter para abrir.")
    columns = (
        TableColumn("item", "Item", sortable=True),
        TableColumn("units", "Unidades", anchor="e", sortable=True, sort_key=int),
        TableColumn("status", "Status", sortable=True),
        TableColumn("notes", "Observação", width=SPACING["xxl"] * 8, stretch=False),
    )
    table = DataTable(
        body, columns, height=5,
        on_select=lambda ids: notify(f"Selecionado: {ids[0]}") if ids else None,
        on_activate=lambda item: notify(f"Registro aberto: {item}.", "success"),
    )
    table.set_rows({
        f"Item {letter}": (f"Item {letter}", count, "Disponível" if count else "Sem estoque", "Registro fictício")
        for letter, count in zip("ABCDEFGH", (12, 2, 0, 55, 4, 20, 1, 10))
    })
    table.pack(fill="x")


def build_gallery(root):
    root.title("Galeria de componentes do GolgiBot")
    configure_window(root, preferred=(1040, 820), minimum=(480, 320))
    bind_page_scroll(root)
    content = scrollable_content(root)
    notification = AlertBanner(content, "Pressione um botão ou interaja com os campos para ver o resultado.")

    footer = tk.Frame(root, bg=COLORS["surface"])
    footer.grid(row=2, column=0, sticky="ew")
    summary = plain_label(
        footer, text="Demonstração pronta.", fg=COLORS["text"], font=tk_font(footer, "small"),
        anchor="w", padx=SPACING["md"], pady=SPACING["sm"],
    )
    summary.pack(fill="x")

    def notify(text, kind="info"):
        notification.set_message(text, kind)
        summary.configure(text=text)

    PageHeader(content, "Galeria de componentes", "Design System do GolgiBot",
               actions=[("Limpar mensagem", lambda: notify("Mensagem limpa."))]).pack(
        fill="x", pady=(0, SPACING["md"]))
    notification.pack(fill="x", pady=(0, SPACING["md"]))
    _show_buttons(content, notify)
    _show_surfaces(content)
    _show_fields(content, notify)
    _show_feedback(content)
    _show_table(content, notify)
    return content


def main():
    root = create_window()
    build_gallery(root)
    root.mainloop()


if __name__ == "__main__":
    main()
