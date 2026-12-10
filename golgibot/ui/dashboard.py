"""Visão operacional atualizada ao entrar na página ou solicitar atualização."""

from collections import Counter
from datetime import date
from sqlite3 import Error as DatabaseError

from golgibot.dados.configuracao import get_setting
from golgibot.dados.estoque import get_stock_summary_by_position
from golgibot.dados.prescricoes import get_prescriptions
from golgibot.ui.tema import SPACING
from golgibot.ui.widgets import ActionCard, Card, CardGrid, PageHeader, SectionHeader, StatCard, StatusLabel


_QUICK_ACTIONS = {
    "prescriptions": "Consulte prescrições e dispense os itens.",
    "restock": "Registre a entrada de unidades por código de barras.",
    "stock": "Consulte as posições e quantidades disponíveis.",
    "medicine": "Cadastre um tipo de medicamento e sua posição.",
    "reports": "Consulte movimentações e exporte relatórios.",
}


def _prescription_counts(day):
    rows = get_prescriptions(scheduled_date=day)
    statuses = Counter((row["status"] or "PENDENTE").upper() for row in rows)
    return statuses["PENDENTE"] + statuses["PARCIAL"], statuses["DISPENSADA"]


def _stock_counts():
    rows = get_stock_summary_by_position()
    below_minimum = sum(0 < row["stock_qty"] < row["min_stock_quantity"] for row in rows)
    out_of_stock = sum(row["stock_qty"] == 0 for row in rows)
    return below_minimum, out_of_stock


def _refresh_stats(cards, query):
    try:
        values = query()
    except DatabaseError:
        values = ("Indisponível",) * len(cards)
    for card, value in zip(cards, values):
        card.set_value(value)


def build_dashboard(parent, shell, full_access):
    header = PageHeader(parent, None, "Acompanhe as operações da farmácia hospitalar.",
                        actions=[("Atualizar", lambda: refresh())])
    header.pack(fill="x", pady=(0, SPACING["md"]))

    indicators = SectionHeader(parent, "Indicadores")
    indicators.pack(fill="x", pady=(0, SPACING["sm"]))
    stats = CardGrid(parent, min_width=SPACING["xxl"] * 5, max_columns=4)
    stats.pack(fill="x", pady=(0, SPACING["md"]))
    pending = StatCard(stats, "Prescrições pendentes", "Indisponível", icon="clipboard")
    dispensed = StatCard(stats, "Prescrições dispensadas", "Indisponível", icon="chart")
    below = StatCard(stats, "Medicamentos abaixo do estoque mínimo", "Indisponível", icon="restock")
    empty = StatCard(stats, "Medicamentos sem estoque", "Indisponível", icon="archive")
    for card in (pending, dispensed, below, empty):
        stats.add(card)

    SectionHeader(parent, "Operações rápidas").pack(fill="x", pady=(0, SPACING["sm"]))
    shortcuts = CardGrid(parent, min_width=SPACING["xxl"] * 6, max_columns=3)
    shortcuts.pack(fill="x", pady=(0, SPACING["md"]))
    for _, routes in shell.groups:
        for route in routes:
            description = _QUICK_ACTIONS.get(route.key)
            if description and (full_access or not route.admin):
                shortcuts.add(ActionCard(shortcuts, route.title, description, route.icon,
                                         lambda route=route: shell.open(route)))

    SectionHeader(parent, "Equipamento").pack(fill="x", pady=(0, SPACING["sm"]))
    equipment = Card(parent)
    equipment.pack(anchor="w")
    StatusLabel(equipment.body, "Estado da comunicação indisponível").pack(anchor="w")
    serial_port = SectionHeader(equipment.body, None, "Porta serial selecionada · Indisponível")
    serial_port.pack(fill="x", pady=(SPACING["xs"], 0))

    def refresh():
        day = date.today()
        indicators.set_description(
            f"Prescrições programadas para {day:%d/%m/%Y}. Pendentes incluem as parciais. "
            "O indicador abaixo do mínimo conta medicamentos com estoque positivo."
        )
        _refresh_stats((pending, dispensed), lambda: _prescription_counts(day))
        _refresh_stats((below, empty), _stock_counts)
        try:
            port = get_setting("esp_port") or "Nenhuma porta selecionada"
        except DatabaseError:
            port = "Indisponível"
        serial_port.set_description(f"Porta serial selecionada · {port}")

    return refresh
