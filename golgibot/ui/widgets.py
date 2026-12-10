"""Controles reutilizáveis que usam os estilos do GolgiBot."""

import tkinter as tk
from tkinter import messagebox, ttk

import customtkinter as ctk

from golgibot.dados.estoque import normalize_expiration_date
from golgibot.ui.componentes import (
    ActionButton, form_entry, format_date_entry, layout_buttons, reveal_focused_widget,
)
from golgibot.ui.icones import load_icon
from golgibot.ui.tema import (
    BORDER_WIDTH, BUTTON_HEIGHT, BUTTON_STYLES, COLORS, CORNER_RADIUS, PROGRESS_HEIGHT,
    SPACING, ctk_font, feedback_colors, wrap_label,
)
from golgibot.ui.tema import AlertBanner as AlertBanner


class PrimaryButton(ActionButton):
    def __init__(self, parent, text, command=None, **options):
        super().__init__(parent, text, command, role="primary", **options)


class SecondaryButton(ActionButton):
    def __init__(self, parent, text, command=None, **options):
        super().__init__(parent, text, command, role="secondary", **options)


class DangerButton(ActionButton):
    def __init__(self, parent, text, command=None, **options):
        super().__init__(parent, text, command, role="destructive", **options)


class SegmentedSelector(ctk.CTkFrame):
    """Seleção exclusiva com os mesmos controles de teclado dos botões do tema."""

    def __init__(self, parent, values, *, variable):
        super().__init__(parent, fg_color="transparent", border_width=0)
        self._variable = variable
        self._buttons = {}
        for index, value in enumerate(values):
            self.columnconfigure(index, weight=1, uniform="segments")
            button = SecondaryButton(self, value, lambda choice=value: self.select(choice), width=1)
            button.grid(row=0, column=index, sticky="ew")
            self._buttons[value] = button
        self.select(variable.get())

    def select(self, value):
        for label, button in self._buttons.items():
            button.configure(**BUTTON_STYLES["primary" if label == value else "secondary"])
        self._variable.set(value)


class IconButton(ActionButton):
    """Botão com ícone local e texto opcional."""

    def __init__(self, parent, icon, command=None, *, text="", role="secondary", **options):
        self._icon_name = icon
        self._icon_colors = BUTTON_STYLES[role]
        if not text:
            options.setdefault("width", BUTTON_HEIGHT - 2 * BORDER_WIDTH)
        image = self._state_image(parent, options.get("state", "normal"))
        super().__init__(parent, text, command, role=role, image=image, **options)

    def _state_image(self, parent, state):
        token = "text_color_disabled" if state == "disabled" else "text_color"
        return load_icon(parent, self._icon_name, color=self._icon_colors[token])

    def configure(self, require_redraw=False, **options):
        if "state" in options:
            options["image"] = self._state_image(self, options["state"])
        super().configure(require_redraw=require_redraw, **options)


class _TransparentFrame(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color="transparent", border_width=0)


def _text(parent, value="", *, role="body", color="text", align="left", **options):
    label = ctk.CTkLabel(parent, text=value, font=ctk_font(parent, role), text_color=COLORS[color],
                         height=0, anchor="w" if align == "left" else "center", justify=align, **options)
    wrap_label(label)
    return label


class Card(ctk.CTkFrame):
    """Superfície branca. Use `body` como pai dos controles internos."""

    def __init__(self, parent, **options):
        defaults = dict(fg_color=COLORS["surface"], border_color=COLORS["border"],
                        border_width=BORDER_WIDTH, corner_radius=CORNER_RADIUS)
        super().__init__(parent, **(defaults | options))
        self.body = _TransparentFrame(self)
        self.body.pack(fill="both", expand=True, padx=SPACING["md"], pady=SPACING["md"])


class StatCard(Card):
    def __init__(self, parent, title, value, icon="chart", **options):
        super().__init__(parent, **options)
        self.body.columnconfigure(1, weight=1)
        image = load_icon(self.body, icon, color=COLORS["primary"])
        ctk.CTkLabel(self.body, text="", image=image).grid(
            row=0, column=0, rowspan=2, sticky="n", padx=(0, SPACING["sm"]))
        self.value_label = _text(self.body, str(value), role="page_title")
        self.value_label.grid(row=0, column=1, sticky="ew")
        _text(self.body, title, color="text_secondary").grid(row=1, column=1, sticky="ew")

    def set_value(self, value):
        self.value_label.configure(text=str(value))


class CardGrid(_TransparentFrame):
    """Distribui cartões em colunas de largura semelhante."""

    def __init__(self, parent, *, min_width, max_columns):
        super().__init__(parent)
        self._cards = []
        self._columns = 0
        self._min_width = min_width
        self._max_columns = max_columns
        tk.Frame.bind(self, "<Configure>", lambda event: self._layout(event.width))

    def add(self, card):
        self._cards.append(card)
        self._columns = 0
        self._layout(self.winfo_width())

    def _layout(self, width):
        scale = ctk.ScalingTracker.get_widget_scaling(self)
        columns = max(1, min(self._max_columns, len(self._cards), int(width / (self._min_width * scale))))
        if columns == self._columns:
            return
        self._columns = columns
        gap = round(SPACING["sm"] * scale)
        for column in range(self._max_columns):
            self.columnconfigure(column, weight=int(column < columns), uniform="cards" if column < columns else "")
        for index, card in enumerate(self._cards):
            row, column = divmod(index, columns)
            tk.Frame.grid(card, row=row, column=column, sticky="nsew",
                          padx=(0, gap if column < columns - 1 else 0), pady=(0, gap))


class ActionCard(Card):
    """Atalho com uma área clicável e um único ponto de foco por teclado."""

    def __init__(self, parent, title, description, icon, command):
        super().__init__(parent)
        self.body.columnconfigure(1, weight=1)
        picture = ctk.CTkLabel(self.body, text="", height=0,
                               image=load_icon(self.body, icon, color=COLORS["primary"]))
        picture.grid(row=0, column=0, sticky="nw", padx=(0, SPACING["sm"]))
        heading = _text(self.body, title, role="card_title")
        heading.grid(row=0, column=1, sticky="ew")
        detail = _text(self.body, description, color="text_secondary")
        detail.grid(row=1, column=1, sticky="ew", pady=(SPACING["xs"], 0))
        tk.Frame.configure(self, takefocus=True)

        hovered = False

        def highlight():
            focused = self.focus_get() is self
            self.configure(fg_color=COLORS["primary_light"] if hovered or focused else COLORS["surface"],
                           border_color=COLORS["primary"] if focused else COLORS["border"])

        def hover(event):
            nonlocal hovered
            hovered = 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
            highlight()

        def focus_enter(event):
            highlight()
            reveal_focused_widget(event)

        def activate(_event):
            command()
            return "break"

        for widget in (self, self.body, picture, heading, detail):
            tk.Misc.configure(widget, cursor="hand2")
            widget.bind("<Button-1>", activate, add="+")
            if isinstance(widget, ctk.CTkFrame):
                tk.Frame.bind(widget, "<Button-1>", activate, add="+")
        tk.Frame.bind(self, "<Enter>", hover)
        tk.Frame.bind(self, "<Leave>", hover)
        tk.Frame.bind(self, "<FocusIn>", focus_enter)
        tk.Frame.bind(self, "<FocusOut>", lambda _event: highlight())
        for key in ("<Return>", "<space>"):
            tk.Frame.bind(self, key, activate)


class SectionHeader(_TransparentFrame):
    title_role = "section_title"

    def __init__(self, parent, title, description=None):
        super().__init__(parent)
        if title:
            _text(self, title, role=self.title_role).pack(fill="x")
        self._description = None
        if description is not None:
            self._description = _text(self, description, color="text_secondary")
            self._description.pack(fill="x", pady=(SPACING["xs"], 0))

    def set_description(self, description):
        if self._description is None:
            self._description = _text(self, description, color="text_secondary")
            self._description.pack(fill="x", pady=(SPACING["xs"], 0))
        else:
            self._description.configure(text=description)


class PageHeader(SectionHeader):
    title_role = "page_title"

    def __init__(self, parent, title, description=None, *, actions=()):
        super().__init__(parent, title, description)
        if actions:
            body = _TransparentFrame(self)
            body.pack(fill="x", pady=(SPACING["sm"], 0))
            layout_buttons(body, [SecondaryButton(body, text, command) for text, command in actions])


class _Field(_TransparentFrame):
    def __init__(self, parent, label, validator):
        super().__init__(parent)
        self._validator = validator
        if label:
            _text(self, label, role="body_bold").pack(fill="x", pady=(0, SPACING["xs"]))
        self._input = _TransparentFrame(self)
        self._input.pack(fill="x")
        self._error = _text(self, role="small", color="danger")

    def set_error(self, message=None):
        if message:
            self._error.configure(text=message)
            self._error.pack(fill="x", pady=(SPACING["xs"], 0))
        else:
            self._error.pack_forget()

    def validate(self):
        """Executa o validador existente e mostra mensagens recebidas via ValueError."""
        try:
            if self._validator is not None:
                self._validator(self.get())
        except ValueError as error:
            self.set_error(str(error))
            return False
        self.set_error()
        return True


class FormField(_Field):
    def __init__(self, parent, label, *, validator=None, **entry_options):
        super().__init__(parent, label, validator)
        self.entry = form_entry(self._input, **entry_options)
        self.entry.pack(side="right", fill="x", expand=True)

    def get(self):
        return self.entry.get()


class SearchField(FormField):
    def __init__(self, parent, label="Buscar", *, on_search=None, **entry_options):
        super().__init__(parent, label, **entry_options)
        image = load_icon(self._input, "search", color=COLORS["text_secondary"])
        icon = ctk.CTkLabel(self._input, text="", image=image)
        icon.pack(side="left", before=self.entry, padx=(0, SPACING["sm"]))
        if on_search is not None:
            def search(_event):
                on_search(self.get())
                return "break"

            self.entry.bind("<Return>", search)


class SelectField(_Field):
    def __init__(self, parent, label, values, *, on_select=None, validator=None, **options):
        super().__init__(parent, label, validator)
        defaults = {"state": "readonly", "width": 1}
        self.combo = ttk.Combobox(self._input, values=tuple(values), **(defaults | options))
        self.combo.pack(fill="x")
        self.combo.bind("<FocusIn>", reveal_focused_widget, add="+")
        if on_select is not None:
            self.combo.bind("<<ComboboxSelected>>", lambda _event: on_select(self.get()), add="+")

    def get(self):
        return self.combo.get()


class DateField(FormField):
    def __init__(self, parent, label, *, validator=None, required=True, **options):
        self.required = required

        def validate_date(value):
            if self.get_iso() is not None and validator is not None:
                validator(value)

        defaults = {"placeholder_text": "dd/mm/aaaa"}
        super().__init__(parent, label, validator=validate_date, **(defaults | options))
        self.entry.bind("<KeyRelease>", self._mask, add="+")

    def _mask(self, event):
        value = self.get()
        groups = value.split("/")
        digits = "".join(groups)
        # Formata os dígitos digitados e preserva datas já separadas para validação.
        inserting_month_separator = len(groups) == 2 and len(groups[0]) == 2 and len(groups[1]) > 2
        if digits.isdecimal() and len(digits) <= 8 and (len(groups) == 1 or inserting_month_separator):
            format_date_entry(event, self.entry)

    def get_iso(self):
        """Devolve a data em AAAA-MM-DD, ou None para data opcional vazia."""
        value = self.get()
        if not value.strip() and not self.required:
            return None
        return normalize_expiration_date(value)


class StatusLabel(ctk.CTkLabel):
    def __init__(self, parent, text, *, kind="neutral"):
        bg, fg = feedback_colors(kind)
        super().__init__(parent, text=text, fg_color=bg, text_color=fg, font=ctk_font(parent, "small"),
                         corner_radius=CORNER_RADIUS, padx=SPACING["sm"], pady=SPACING["xs"], height=0)

    def set_status(self, text, *, kind="neutral"):
        bg, fg = feedback_colors(kind)
        self.configure(text=text, fg_color=bg, text_color=fg)


class StepIndicator(Card):
    def __init__(self, parent, steps, *, current=0, unconfirmed=()):
        super().__init__(parent)
        self._steps = steps
        self._unconfirmed = unconfirmed
        self._caption = _text(self.body, role="body_bold")
        self._caption.pack(fill="x", pady=(0, SPACING["xs"]))
        grid = CardGrid(self.body, min_width=SPACING["xxl"] * 2, max_columns=len(steps))
        grid.pack(fill="x")
        self._labels = [StatusLabel(grid, "") for _ in steps]
        for label in self._labels:
            grid.add(label)
        self.set_step(current)

    def set_step(self, current):
        self._caption.configure(text=f"Etapa atual · {self._steps[current]}")
        for index, (step, label) in enumerate(zip(self._steps, self._labels)):
            if index in self._unconfirmed:
                kind = "warning"
            elif index < current:
                kind = "success"
            else:
                kind = "info" if index == current else "neutral"
            label.set_status(f"{index + 1} · {step}", kind=kind)


class EmptyState(_TransparentFrame):
    def __init__(self, parent, title, description=None, *, icon="archive"):
        super().__init__(parent)
        image = load_icon(self, icon, size=SPACING["xl"], color=COLORS["text_secondary"])
        ctk.CTkLabel(self, text="", image=image).pack(pady=(SPACING["sm"], SPACING["xs"]))
        _text(self, title, role="card_title", align="center").pack(fill="x")
        if description:
            _text(self, description, color="text_secondary", align="center").pack(
                fill="x", pady=(SPACING["xs"], SPACING["sm"]))


class ProgressIndicator(_TransparentFrame):
    """Mostra o progresso determinado de uma operação (valor entre 0 e 1)."""

    def __init__(self, parent, label, *, value=0):
        super().__init__(parent)
        self._label = label
        self._caption = _text(self, role="small")
        self._caption.pack(fill="x", pady=(0, SPACING["xs"]))
        self._bar = ctk.CTkProgressBar(self, height=PROGRESS_HEIGHT, corner_radius=CORNER_RADIUS,
                                       fg_color=COLORS["neutral_bg"], progress_color=COLORS["primary"])
        self._bar.pack(fill="x")
        self.set(value)

    def set(self, value):
        if not 0 <= value <= 1:
            raise ValueError("O progresso deve estar entre 0 e 1.")
        self._bar.set(value)
        self._caption.configure(text=f"{self._label} · {value:.0%}")


class ConfirmationDialog:
    @staticmethod
    def ask(parent, title, message, *, on_confirm=None, on_cancel=None):
        accepted = messagebox.askyesno(title, message, parent=parent)
        callback = on_confirm if accepted else on_cancel
        if callback is not None:
            callback()
        return accepted
