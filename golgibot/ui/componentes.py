from functools import wraps
import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

from golgibot.dados.usuarios import has_full_access
from golgibot.ui.tema import (
    BORDER_WIDTH, BUTTON_HEIGHT, BUTTON_STYLES, COLORS, FIELD_HEIGHT, PAGE_MARGIN, SPACING,
    ctk_font, plain_label, tk_font,
)


class Page(tk.Frame):
    def __init__(self, root, *, ends_session=False):
        super().__init__(root, bg=COLORS["bg"])
        self.ends_session = ends_session
        self.session_key = None
        self.refresh = None
        self.title = ""
        self.primary_route = False
        self.initial_focus = None
        self.has_unsaved = None
        self.leave_message = None


def _show_page(host, page):
    if not page.winfo_manager():
        host.rowconfigure(0, weight=1)
        host.columnconfigure(0, weight=1)
        page.grid(row=0, column=0, sticky="nsew")
    page.tkraise()

    for child in host.winfo_children():
        if child is page or not isinstance(child, Page):
            continue
        if child.session_key and not page.ends_session:
            if not page.session_key or child.session_key[:2] == page.session_key[:2]:
                child.grid_remove()
                continue
        child.destroy()

    if page.initial_focus is not None:
        # O Tk ignora a transferência de foco para campos ainda não mapeados.
        page.update_idletasks()
        page.initial_focus.focus_set()


def _build_page(host, build, session_key=None, refresh_args=(), refresh_options=None):
    previous = tuple(host.winfo_children())
    try:
        result = build()
        page = next((child for child in host.winfo_children()
                     if isinstance(child, Page) and child not in previous and not child.winfo_manager()), None)
        if page is not None:
            page.session_key = session_key
            if session_key is not None:
                page.refresh = result
                if page.refresh is not None:
                    page.refresh(*refresh_args, **(refresh_options or {}))
            _show_page(host, page)
        return page
    except Exception:
        for child in host.winfo_children():
            if isinstance(child, Page) and child not in previous:
                child.destroy()
        raise


def can_manage(root, nusp):
    shell = getattr(root, "_app_shell", None)
    return bool(shell and shell.nusp == nusp and shell.full_access and has_full_access(nusp))


def _open_page(root, nusp, build, section, cached, require_full_access, primary_route, args, kwargs):
    shell = getattr(root, "_app_shell", None)
    if shell is None or shell.nusp != nusp:
        return
    full_access = can_manage(root, nusp)
    if require_full_access and not full_access:
        return

    with shell.transition() as allowed:
        if not allowed:
            return
        host = shell.content
        if cached:
            key = (nusp, full_access, build)
            page = next((child for child in host.winfo_children()
                         if isinstance(child, Page) and child.session_key == key), None)
            if page is not None:
                if page.refresh is not None:
                    page.refresh(*args, **kwargs)
                page.canvas.yview_moveto(0)
                _show_page(host, page)
            else:
                page = _build_page(host, lambda: build(root, nusp, full_access), key, args, kwargs)
        else:
            page = _build_page(host, lambda: build(root, nusp, *args, **kwargs))
        if page is not None:
            page.primary_route = primary_route
            shell.show(page, section)


def page_transition(build=None, *, section=None, require_full_access=False, primary_route=False):
    """Monta uma página nova no contêiner apropriado."""
    if build is None:
        return lambda builder: page_transition(
            builder, section=section, require_full_access=require_full_access, primary_route=primary_route)
    if section is None:
        @wraps(build)
        def standalone(root, *args, **kwargs):
            return _build_page(root, lambda: build(root, *args, **kwargs))

        return standalone

    @wraps(build)
    def render(root, nusp, *args, **kwargs):
        return _open_page(root, nusp, build, section, False, require_full_access, primary_route, args, kwargs)

    return render


def session_page(*, section, require_full_access=False, primary_route=True):
    """Reaproveita a página e atualiza seus dados a cada visita."""
    def decorate(build):
        @wraps(build)
        def render(root, nusp, *args, **kwargs):
            return _open_page(root, nusp, build, section, True, require_full_access, primary_route, args, kwargs)

        return render

    return decorate


def track_changes(footer, *readers):
    """Compara os valores atuais com a última versão carregada ou salva."""
    page = footer.master

    def snapshot():
        return tuple(read() for read in readers)

    saved = snapshot()

    def mark_saved():
        nonlocal saved
        saved = snapshot()

    page.has_unsaved = lambda: snapshot() != saved
    return mark_saved


class _PageCanvas(tk.Canvas):
    pass


class HorizontalScrollCanvas(tk.Canvas):
    pass


class _WidePageCanvas(_PageCanvas, HorizontalScrollCanvas):
    pass


def bind_page_scroll(root):
    """Encaminha a roda à página sob o ponteiro."""
    is_aqua = root.tk.call("tk", "windowingsystem") == "aqua"

    def scroll(event, horizontal=False):
        widget = event.widget
        if not horizontal and isinstance(widget, (tk.Listbox, tk.Text, ttk.Treeview)) and widget.yview() != (0.0, 1.0):
            return
        canvas_type = HorizontalScrollCanvas if horizontal else _PageCanvas
        while widget is not None and not isinstance(widget, canvas_type):
            widget = getattr(widget, "master", None)
        if widget is None:
            return
        view = widget.xview if horizontal else widget.yview
        if view() == (0.0, 1.0):
            return

        return _scroll_by_wheel(event, view, is_aqua)

    for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind(sequence, scroll, add="+")
        root.bind("<Shift-" + sequence[1:], lambda event: scroll(event, horizontal=True), add="+")


def enable_button_keyboard(button):
    """Inclui um CTkButton na ordem de Tab e ativa com Enter ou espaço."""
    tk.Frame.configure(button, takefocus=button.cget("state") != "disabled", highlightthickness=BORDER_WIDTH,
                       highlightbackground=COLORS["surface"], highlightcolor=COLORS["primary"])

    def activate(event):
        button.invoke()
        return "break"

    tk.Frame.bind(button, "<Return>", activate)
    tk.Frame.bind(button, "<space>", activate)
    tk.Frame.bind(button, "<FocusIn>", reveal_focused_widget, add="+")


def reveal_focused_widget(event):
    """Traz o controle focado para dentro das áreas de rolagem que o contêm."""
    reveal_widget(event.widget)


def reveal_widget(widget, *, top=0, bottom=None):
    parent = widget.master
    while parent is not None:
        if isinstance(parent, HorizontalScrollCanvas):
            _reveal_axis(parent.xview, widget.winfo_rootx() - parent.winfo_rootx(),
                         widget.winfo_width(), parent.winfo_width())
        if isinstance(parent, _PageCanvas):
            height = widget.winfo_height() if bottom is None else bottom
            _reveal_axis(parent.yview, widget.winfo_rooty() - parent.winfo_rooty() + top,
                         height - top, parent.winfo_height())
        parent = parent.master


def _reveal_axis(view, start, size, viewport):
    first, last = view()
    offset = start if start < 0 else max(0, start + size - viewport)
    if offset and viewport > 1:
        view("moveto", first + offset * (last - first) / viewport)


def _scroll_by_wheel(event, view, is_aqua):
    if event.num == 4:
        units = -1
    elif event.num == 5:
        units = 1
    elif event.delta:
        steps = abs(event.delta) if is_aqua else max(1, abs(event.delta) // 120)
        units = -steps if event.delta > 0 else steps
    else:
        return
    view("scroll", units, "units")
    return "break"


def bind_scrollbar_wheel(scrollbar, view):
    """Encaminha a roda sobre a barra ao conteúdo associado."""
    is_aqua = scrollbar.tk.call("tk", "windowingsystem") == "aqua"
    for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        scrollbar.bind(sequence, lambda event: _scroll_by_wheel(event, view, is_aqua))


class ActionButton(ctk.CTkButton):
    def __init__(self, parent, text, command=None, *, role="secondary", **options):
        # O contorno de foco nativo soma um pixel acima e abaixo do botão.
        defaults = {"height": BUTTON_HEIGHT - 2 * BORDER_WIDTH, "font": ctk_font(parent, "button")}
        super().__init__(parent, text=text, command=command, **(defaults | BUTTON_STYLES[role] | options))
        enable_button_keyboard(self)

    # As teclas e o indicador de foco pertencem à moldura, inclusive em botões sem texto.
    focus_set = tk.Frame.focus_set
    focus_force = tk.Frame.focus_force
    focus = focus_set

    def _clicked(self, _event=None):
        # Uma ação pode destruir o botão imediatamente durante a troca de página.
        # Invocar direto evita deixar a animação agendada pelo CTk após o descarte.
        return self.invoke()

    def configure(self, require_redraw=False, **options):
        super().configure(require_redraw=require_redraw, **options)
        if "state" in options:
            tk.Frame.configure(self, takefocus=options["state"] != "disabled")


def action_button(parent, text, command, *, role="secondary", **options):
    return ActionButton(parent, text, command, role=role, **options)


def form_entry(parent, **options):
    entry = ctk.CTkEntry(parent, **({"height": FIELD_HEIGHT} | options))
    border_color = entry.cget("border_color")
    border_width = entry.cget("border_width")

    def show_focus(event):
        entry.configure(border_color=COLORS["primary"], border_width=max(border_width, 2 * BORDER_WIDTH))
        reveal_focused_widget(event)

    def clear_focus(_event):
        entry.configure(border_color=border_color, border_width=border_width)

    entry.bind("<FocusIn>", show_focus, add="+")
    entry.bind("<FocusOut>", clear_focus, add="+")
    return entry


def light_button(parent, text, command, *, role="secondary", style=None):
    button = ttk.Button(parent, text=text, command=command, width=0,
                        style=style or f"{role}.Action.TButton")

    def activate(event):
        event.widget.invoke()
        return "break"

    button.bind("<Return>", activate)
    button.bind("<space>", activate)
    button.bind("<FocusIn>", reveal_focused_widget, add="+")
    return button


def light_entry(parent, **options):
    entry = ttk.Entry(parent, style="Form.TEntry", **options)
    entry.bind("<FocusIn>", reveal_focused_widget, add="+")
    return entry


def format_date_entry(_event, entry):
    """Aplica a máscara dd/mm/aaaa aos dígitos do campo."""
    value = entry.get()
    digits = "".join(ch for ch in value if ch.isdigit())[:8]
    formatted = "/".join(part for part in (digits[:2], digits[2:4], digits[4:]) if part)
    if formatted != value:
        entry.delete(0, tk.END)
        entry.insert(0, formatted)
        entry.icursor(len(formatted))


def pack_table(tree, *, pady=6):
    """Exibe a tabela com barras próprias e preserva sua seleção nativa."""
    holder = tk.Frame(tree.master, bg=COLORS["bg"], width=1)
    holder.pack(fill="x", pady=pady)
    tree.grid(in_=holder, row=0, column=0, sticky="nsew")
    # O grid posiciona a tabela dentro do quadro, mas ambos têm o mesmo pai.
    tree.lift(holder)
    attach_table_scrollbars(holder, tree)


def attach_table_scrollbars(holder, tree, *, autohide=False):
    holder.columnconfigure(0, weight=1)
    holder.rowconfigure(0, weight=1)
    vertical = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
    horizontal = ttk.Scrollbar(holder, orient="horizontal", command=tree.xview)
    vertical.grid(row=0, column=1, sticky="ns")
    horizontal.grid(row=1, column=0, sticky="ew")
    def update_view(bar, first, last):
        bar.set(first, last)
        needed = float(first) > 0 or float(last) < 1
        if needed and not bar.winfo_manager():
            bar.grid()
        elif not needed and bar.winfo_manager():
            bar.grid_remove()

    if autohide:
        tree.configure(yscrollcommand=lambda first, last: update_view(vertical, first, last),
                       xscrollcommand=lambda first, last: update_view(horizontal, first, last))
    else:
        tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    bind_scrollbar_wheel(vertical, tree.yview)
    bind_scrollbar_wheel(horizontal, tree.xview)
    return vertical, horizontal


def frame_base(root, titulo, nusp=None, *, full_access=None, horizontal=True):
    """Página padrão com cabeçalho fixo e rolagem."""
    shell = getattr(root, "_app_shell", None)
    if shell is not None:
        outer = Page(shell.content)
        outer.title = titulo
        content = scrollable_content(outer, horizontal=horizontal)
        return content, tk.Frame(outer, bg=COLORS["surface"])

    outer = Page(root)

    header = tk.Frame(outer, bg=COLORS["primary"])
    header.grid(row=0, column=0, sticky="ew")
    header.columnconfigure(1, weight=1)
    brand = plain_label(header, text="GolgiBot", fg=COLORS["surface"], font=tk_font(header, "card_title"))
    brand.grid(row=0, column=0, sticky="w", padx=(12, 10), pady=5)
    heading = {"textvariable": titulo} if isinstance(titulo, tk.Variable) else {"text": titulo}
    title = plain_label(header, **heading, font=tk_font(header, "body_bold"),
                        fg=COLORS["surface"], justify="left", anchor="w")
    title.grid(row=0, column=1, sticky="ew", padx=(0, 12), pady=5)
    account = None
    if nusp:
        if full_access is None:
            full_access = has_full_access(nusp)
        perfil = "Farmacêutico" if full_access else "Operacional"
        account = plain_label(header, text=f"Usuário: {nusp}  |  Perfil: {perfil}",
                              fg=COLORS["primary_light"], font=tk_font(header, "caption"))

    def resize_header(event):
        available = event.width - brand.winfo_reqwidth() - 34
        if account is not None:
            account_width = account.winfo_reqwidth() + 12
            if available - account_width >= 320:
                account.grid(row=0, column=2, columnspan=1, sticky="e", padx=(0, 12))
                available -= account_width
            else:
                account.grid(row=1, column=0, columnspan=3, sticky="w", padx=12, pady=(0, 4))
        title.configure(wraplength=max(1, int(available)))

    header.bind("<Configure>", resize_header)
    content = scrollable_content(outer)
    footer = tk.Frame(outer, bg=COLORS["surface"], height=1)
    return content, footer


def scrollable_content(outer, *, centered=False, horizontal=False, background=COLORS["background"],
                       padx=PAGE_MARGIN, pady=SPACING["md"]):
    outer.columnconfigure(0, weight=1)
    outer.rowconfigure(1, weight=1)
    scroll_area = tk.Frame(outer, bg=background)
    scroll_area.grid(row=1, column=0, sticky="nsew")
    canvas_class = _WidePageCanvas if horizontal else _PageCanvas
    canvas = canvas_class(scroll_area, highlightthickness=0, bg=background)
    # A CTkScrollbar força update_idletasks ao desenhar, inclusive durante a montagem da página.
    if isinstance(outer, Page):
        outer.canvas = canvas
    scrollbar = ttk.Scrollbar(scroll_area, orient="vertical", command=canvas.yview)
    bind_scrollbar_wheel(scrollbar, canvas.yview)
    def update_vertical(first, last):
        scrollbar.set(first, last)
        needed = float(first) > 0 or float(last) < 1
        if needed and not scrollbar.winfo_manager():
            if centered:
                scrollbar.place(relx=1, relheight=1, anchor="ne")
                scrollbar.lift()
            else:
                scrollbar.grid(row=0, column=1, sticky="ns")
        elif not needed and scrollbar.winfo_manager():
            if centered:
                scrollbar.place_forget()
            else:
                scrollbar.grid_remove()

    canvas.configure(yscrollcommand=update_vertical)
    scroll_area.columnconfigure(0, weight=1)
    scroll_area.rowconfigure(0, weight=1)
    canvas.grid(row=0, column=0, sticky="nsew")
    horizontal_bar = None
    if horizontal:
        horizontal_bar = ttk.Scrollbar(scroll_area, orient="horizontal", command=canvas.xview)
        canvas.configure(xscrollcommand=horizontal_bar.set)
        bind_scrollbar_wheel(horizontal_bar, canvas.xview)

    wrapper = tk.Frame(canvas, padx=padx, pady=pady, bg=background)
    window_id = canvas.create_window((0, 0), window=wrapper, anchor="nw")

    def _on_frame_configure(_event=None):
        if centered:
            viewport = canvas.winfo_height()
            height = wrapper.winfo_height()
            canvas.coords(window_id, 0, max(0, (viewport - height) // 2))
            canvas.configure(scrollregion=(0, 0, canvas.winfo_width(), max(viewport, height)))
        else:
            canvas.configure(scrollregion=canvas.bbox("all"))

    def _on_canvas_configure(event):
        width = event.width
        if horizontal_bar is not None:
            minimum = round(canvas.winfo_fpixels("1i") * (460 / 96))
            width = max(width, minimum)
            if width > event.width:
                horizontal_bar.grid(row=1, column=0, sticky="ew")
            else:
                horizontal_bar.grid_remove()
                canvas.xview_moveto(0)
        canvas.itemconfigure(window_id, width=width)
        if centered:
            _on_frame_configure()

    wrapper.bind("<Configure>", _on_frame_configure)
    canvas.bind("<Configure>", _on_canvas_configure)
    return wrapper


def activate_modal(window, initial_focus):
    """Ativa o diálogo ao ser mapeado, sem iniciar um loop de eventos aninhado."""
    def activate(event=None):
        if event is None or event.widget is window:
            window.grab_set()
            initial_focus.focus_set()

    window.bind("<Escape>", lambda _event: window.destroy(), add="+")
    if window.winfo_viewable():
        activate()
    else:
        window.bind("<Map>", activate, add="+")


def layout_buttons(frame, buttons):
    """Distribui botões em linhas conforme o espaço disponível."""
    last_layout = None

    def layout(_event):
        nonlocal last_layout
        available = frame.winfo_width()
        sizes = tuple((button.winfo_reqwidth(), button.winfo_reqheight()) for button in buttons)
        if last_layout == (available, sizes):
            return
        last_layout = available, sizes

        x = y = row_height = 0
        for button, (requested_width, height) in zip(buttons, sizes):
            width = min(requested_width, max(1, available - 8))
            if x and x + width + 8 > available:
                x = 0
                y += row_height
                row_height = 0
            # As dimensões medidas pelo Tk já estão em pixels.
            tk.Place.place_configure(button, x=x + 4, y=y + 3,
                                     width="" if width == requested_width else width)
            x += width + 8
            row_height = max(row_height, height + 6)
        if frame.winfo_reqheight() != y + row_height:
            frame.configure(height=y + row_height)

    frame.bind("<Configure>", layout, add="+")
    for button in buttons:
        tk.Misc.bind(button, "<Configure>", layout, add="+")


def add_fixed_footer(footer, buttons):
    """Mantém as ações visíveis e distribui os botões conforme a largura."""
    footer.grid(row=2, column=0, sticky="ew")
    actions = [light_button(footer, text, command, style="Navigation.TButton")
               for text, command in buttons]
    layout_buttons(footer, actions)
    return footer


def _trace_auto_filter(owner, variables, callback, *, debounce_ms=0):
    """Agrupa as mudanças de filtro feitas no mesmo evento da interface."""
    pending = None
    page = owner
    while page is not None and not isinstance(page, Page):
        page = page.master

    def refresh(*, skip_hidden_page=False):
        nonlocal pending
        pending = None
        if not skip_hidden_page or page is None or page.winfo_manager():
            callback()

    def schedule(*_):
        nonlocal pending
        if pending is not None and debounce_ms:
            owner.after_cancel(pending)
            pending = None
        if pending is None:
            pending = owner.after(debounce_ms, lambda: refresh(skip_hidden_page=True))

    traces = [(variable, variable.trace_add("write", schedule)) for variable in variables]

    def cleanup(_event):
        if pending is not None:
            owner.after_cancel(pending)
        for variable, trace in traces:
            variable.trace_remove("write", trace)

    owner.bind("<Destroy>", cleanup, add="+")

    def refresh_now():
        if pending is not None:
            owner.after_cancel(pending)
        refresh()

    return refresh_now
