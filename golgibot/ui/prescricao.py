import os
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, date, timedelta

import customtkinter as ctk
import requests

from golgibot.dados.conexao import DEMO_MODE, DEMO_MODE_HEADER, require_demo_mode
from golgibot.dados.demonstracao import seed_demo_data
from golgibot.dados.esquema import create_tables
from golgibot.dados.estoque import list_medicines
from golgibot.dados.prescricoes import create_prescription
from golgibot.ui.componentes import (
    action_button, bind_page_scroll, form_entry, frame_base, layout_buttons, pack_table, page_transition, reveal_focused_widget,
)
from golgibot.ui.tema import COLORS, SPACING, configure_window, create_window, ctk_font, make_card, info_banner, wrap_label

# Mantém o simulador compatível com a API, mas também permite funcionar sem API.
# Isso evita travar a apresentação caso outro api.py antigo esteja rodando na porta 5000.
API_URL = os.environ.get("GOLGI_API_URL", "http://127.0.0.1:5000")


def _verificar_api_demo():
    response = requests.get(f"{API_URL}/health", timeout=3, allow_redirects=False)
    response.raise_for_status()
    if response.json().get("demo_mode") is not True:
        raise RuntimeError("A API não confirmou o modo de demonstração.")


def carregar_medicamentos_api():
    if DEMO_MODE:
        _verificar_api_demo()
    response = requests.get(f"{API_URL}/medicines", timeout=3)
    response.raise_for_status()
    return response.json()


def carregar_medicamentos_local():
    create_tables()
    seed_demo_data()
    return list_medicines()


def enviar_prescricao_api(payload):
    require_demo_mode()
    _verificar_api_demo()
    response = requests.post(f"{API_URL}/prescriptions", json=payload, timeout=5,
                             headers={DEMO_MODE_HEADER: "1"}, allow_redirects=False)
    response.raise_for_status()
    return response.json()


def enviar_prescricao_local(payload):
    require_demo_mode()
    create_tables()
    seed_demo_data()
    pid = create_prescription(
        doctor=payload["doctor"],
        sector=payload["sector"],
        medicine_ids=payload["medicine_ids"],
        date_stamp=payload.get("date_stamp") or date.today().isoformat(),
        time_stamp=datetime.now().strftime("%H:%M"),
        programmed_time=payload.get("programmed_time") or datetime.now().strftime("%H:%M"),
        patient_name=payload.get("patient_name") or "Paciente simulado",
        patient_record=payload.get("patient_record") or "",
        bed=payload.get("bed") or "",
        item_details=payload.get("items") or [],
        recurrence_interval_hours=payload.get("recurrence_interval_hours"),
        recurrence_group=payload.get("recurrence_group"),
    )
    return {"id": pid, "message": "Prescrição criada localmente"}


class PrescricaoApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Simulador de Prescrição - Golgi")
        configure_window(root, preferred=(1180, 800), minimum=(480, 320))
        self.medicamentos = []
        self.lookup = {}
        self.itens = []
        self.modo_dados = tk.StringVar(master=root, value="Conectando à API…")
        self._load_poll = None
        self._loading = False
        root.bind("<Destroy>", self._cancel_load_poll, add="+")
        bind_page_scroll(root)
        page_transition(self._build)(self.root)
        self._carregar()

    def _build(self, root):
        wrapper, _footer = frame_base(root, "Simulador de prescrição")
        instructions = ("Use dados fictícios para testar o fluxo de dispensação." if DEMO_MODE
                        else "Inicie com GOLGI_DEMO=1 para enviar prescrições simuladas.")
        info_banner(wrapper, instructions).pack(
            fill="x", pady=(0, SPACING["xs"])
        )
        status = ctk.CTkLabel(wrapper, textvariable=self.modo_dados, text_color=COLORS["muted"],
                              font=ctk_font(wrapper, "body"), anchor="w", justify="left")
        status.pack(fill="x", pady=(0, SPACING["sm"]))
        wrap_label(status)

        form = make_card(wrapper)
        form.pack(fill="x", pady=(0, SPACING["sm"]))
        form.columnconfigure(1, weight=1)
        ctk.CTkLabel(form, text="Dados da prescrição", font=ctk_font(wrapper, "section_title")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, SPACING["xs"])
        )
        self.entries = {}
        fields = [
            ("Paciente", "patient_name"),
            ("Registro", "patient_record"),
            ("Médico prescritor", "doctor"),
            ("Clínica", "sector"),
            ("Leito", "bed"),
            ("Horário HH:MM", "programmed_time"),
        ]
        defaults = {
            "patient_name": "Paciente Teste",
            "patient_record": "HU0001",
            "doctor": "Dr(a). Simulado(a)",
            "sector": "Internação",
            "bed": "A-101",
            "programmed_time": datetime.now().strftime("%H:%M"),
        }
        for row, (label, key) in enumerate(fields, start=1):
            self.entries[key] = self._entry_row(form, row, label, defaults[key])

        recurrence_row = len(fields) + 1
        self.continua_var = tk.IntVar(master=form, value=0)
        recurrence = ttk.Checkbutton(form, text="Prescrição contínua", variable=self.continua_var)
        recurrence.grid(row=recurrence_row, column=0, columnspan=2, sticky="w", pady=(8, 2))
        recurrence.bind("<FocusIn>", reveal_focused_widget, add="+")
        self.intervalo = self._entry_row(form, recurrence_row + 1, "Intervalo em horas", "6")
        self.horizonte = self._entry_row(form, recurrence_row + 2, "Período em horas", "24")
        ctk.CTkLabel(
            form, text="Na prescrição contínua, 08:00 com intervalo de 6 h gera 08:00, 14:00, 20:00 e 02:00.",
            text_color=COLORS["muted"], font=ctk_font(wrapper, "body"), wraplength=SPACING["xxl"] * 7, justify="left",
        ).grid(row=recurrence_row + 3, column=0, columnspan=2, sticky="w", pady=(SPACING["xs"], 0))

        add_frame = make_card(wrapper)
        add_frame.pack(fill="x", pady=(0, SPACING["sm"]))
        add_frame.columnconfigure(1, weight=1)
        ctk.CTkLabel(add_frame, text="Adicionar medicamento", font=ctk_font(wrapper, "section_title")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, SPACING["xs"])
        )
        ctk.CTkLabel(add_frame, text="Medicamento").grid(row=1, column=0, sticky="w")
        self.combo = ttk.Combobox(add_frame, width=14, state="readonly")
        self.combo.grid(row=1, column=1, sticky="ew", padx=(SPACING["sm"], 0), pady=SPACING["xs"])
        self.combo.bind("<FocusIn>", reveal_focused_widget, add="+")
        self.qtd = self._entry_row(add_frame, 2, "Quantidade", "1")
        self.dose = self._entry_row(add_frame, 3, "Dose / observação", "")
        add_actions = tk.Frame(add_frame, bg=COLORS["surface"])
        add_actions.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(SPACING["xs"], 0))
        self.add_button = action_button(add_actions, "Adicionar item", self.adicionar_item, role="primary")
        self.reload_button = action_button(add_actions, "Recarregar lista", self._carregar)
        layout_buttons(add_actions, [self.add_button, self.reload_button])

        items_card = make_card(wrapper)
        items_card.pack(fill="x")
        ctk.CTkLabel(items_card, text="Itens da prescrição", font=ctk_font(wrapper, "section_title")).pack(anchor="w")
        self.lista = ttk.Treeview(items_card, columns=("medicamento", "quantidade", "dose"),
                                  show="headings", selectmode="browse", height=5)
        self.lista.bind("<FocusIn>", reveal_focused_widget, add="+")
        for column, title, width in (
            ("medicamento", "Medicamento", 220), ("quantidade", "Qtd.", 55), ("dose", "Dose / observação", 210)
        ):
            self.lista.heading(column, text=title)
            self.lista.column(column, width=width, stretch=False)
        pack_table(self.lista)
        details = ctk.CTkLabel(items_card, text="Selecione um item para ver os dados completos.",
                               anchor="w", justify="left", text_color=COLORS["text_secondary"])
        details.pack(fill="x", pady=(0, SPACING["sm"]))
        wrap_label(details)

        def show_item_details(_event):
            selection = self.lista.selection()
            if not selection:
                details.configure(text="Selecione um item para ver os dados completos.")
                return
            medicine, quantity, dose = self.lista.item(selection[0], "values")
            details.configure(text=f"{medicine}\nQuantidade: {quantity}\nDose / observação: {dose or '—'}")

        self.lista.bind("<<TreeviewSelect>>", show_item_details)
        item_actions = tk.Frame(items_card, bg=COLORS["surface"])
        item_actions.pack(fill="x")
        remove_button = action_button(item_actions, "Remover item selecionado", self.remover_item)
        simulation_state = "normal" if DEMO_MODE else "disabled"
        self.quick_button = action_button(item_actions, "Criar prescrição teste rápida", self.criar_prescricao_teste,
                                          state=simulation_state)
        self.send_button = action_button(item_actions, "Enviar prescrição simulada", self.enviar, role="primary",
                                         state=simulation_state)
        layout_buttons(item_actions, [remove_button, self.quick_button, self.send_button])

    @staticmethod
    def _entry_row(parent, row, label, default):
        ctk.CTkLabel(parent, text=label).grid(row=row, column=0, sticky="w")
        entry = form_entry(parent, width=150)
        entry.grid(row=row, column=1, sticky="ew", padx=(SPACING["sm"], 0), pady=SPACING["xs"])
        entry.insert(0, default)
        return entry

    def _append_item(self, med, item):
        self.itens.append(item)
        name = f"{med['name']} {med.get('concentration') or ''}".strip()
        row = self.lista.insert("", "end", values=(name, item["quantity"], item["dose_text"]))
        self.lista.see(row)

    def _clear_items(self):
        self.itens.clear()
        self.lista.delete(*self.lista.get_children())

    def _cancel_load_poll(self, event):
        if event.widget is self.root and self._load_poll is not None:
            self.root.after_cancel(self._load_poll)
            self._load_poll = None

    def _carregar(self, *, ao_concluir=None):
        if self._loading:
            return
        self._loading = True
        buttons = (self.add_button, self.reload_button)
        if DEMO_MODE:
            buttons += (self.quick_button, self.send_button)
        for button in buttons:
            button.configure(state="disabled")
        self.modo_dados.set("Carregando medicamentos…")
        result = Queue()

        def fetch():
            try:
                result.put((carregar_medicamentos_api(), f"Modo: API conectada em {API_URL}", None))
            except Exception as erro_api:
                try:
                    result.put((carregar_medicamentos_local(), "Modo: banco local. A API está indisponível.", None))
                except Exception as erro_local:
                    result.put((None, "Falha ao carregar medicamentos.", f"Erro da API: {erro_api}\n\nErro local: {erro_local}"))

        def collect():
            try:
                medicines, status, error = result.get_nowait()
            except Empty:
                self._load_poll = self.root.after(50, collect)
                return
            self._load_poll = None
            self._loading = False
            for button in buttons:
                button.configure(state="normal")
            self.modo_dados.set(status)
            if error is not None:
                messagebox.showerror("Erro", "Não foi possível carregar medicamentos.\n\n" + error, parent=self.root)
                return
            self._set_medicamentos(medicines)
            if medicines and ao_concluir is not None:
                ao_concluir()

        Thread(target=fetch, daemon=True).start()
        self._load_poll = self.root.after(50, collect)

    def _set_medicamentos(self, medicines):
        self.medicamentos = medicines
        self.lookup = {}
        values = []
        for med in self.medicamentos:
            label = f"{med['id']} - {med['name']} {med.get('concentration') or ''} | {med.get('pharmaceutical_form') or ''} | pos. {med.get('position_label') or '-'}"
            values.append(label)
            self.lookup[label] = med
        self.combo["values"] = values
        if values:
            self.combo.current(0)
        else:
            self.combo.set("")
            messagebox.showwarning(
                "Sem medicamentos",
                "Nenhum medicamento cadastrado. Cadastre tipos de medicamentos no app principal."
            )

    def adicionar_item(self):
        label = self.combo.get()
        if not label:
            messagebox.showerror("Erro", "Selecione um medicamento.")
            return
        try:
            qtd = int(self.qtd.get() or 1)
            if qtd <= 0:
                raise ValueError()
        except ValueError:
            messagebox.showerror("Erro", "Quantidade deve ser número inteiro positivo.")
            return
        med = self.lookup[label]
        item = {
            "medicine_id": med["id"],
            "quantity": qtd,
            "dose_text": self.dose.get().strip() or med.get("default_dose") or "",
            "observations": "",
        }
        self._append_item(med, item)

    def remover_item(self):
        selected = self.lista.selection()
        if not selected:
            return
        row = selected[0]
        self.itens.pop(self.lista.index(row))
        self.lista.delete(row)

    def criar_prescricao_teste(self):
        if not DEMO_MODE:
            return
        if not self.medicamentos:
            self._carregar(ao_concluir=self.criar_prescricao_teste)
            return
        self._clear_items()
        for idx, med in enumerate(self.medicamentos[:2]):
            qty = 2 if idx == 0 else 1
            item = {
                "medicine_id": med["id"],
                "quantity": qty,
                "dose_text": med.get("default_dose") or "Dose teste",
                "observations": "Item automático de teste",
            }
            self._append_item(med, item)
        self.enviar()

    def _gerar_payloads_por_recorrencia(self, payload_base):
        base_hour = datetime.strptime(payload_base["programmed_time"], "%H:%M").time()
        base_dt = datetime.combine(date.today(), base_hour)
        if not self.continua_var.get():
            p = dict(payload_base)
            p["date_stamp"] = base_dt.date().isoformat()
            return [p]
        try:
            intervalo = int(self.intervalo.get() or 6)
            horizonte = int(self.horizonte.get() or 24)
            if intervalo <= 0 or horizonte <= 0:
                raise ValueError()
        except ValueError:
            raise ValueError("Para prescrição contínua, intervalo e horizonte devem ser inteiros positivos.")
        payloads = []
        group = f"CONT-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        t = base_dt
        elapsed = 0
        while elapsed < horizonte:
            p = dict(payload_base)
            p["date_stamp"] = t.date().isoformat()
            p["programmed_time"] = t.strftime("%H:%M")
            p["recurrence_interval_hours"] = intervalo
            p["recurrence_group"] = group
            payloads.append(p)
            t += timedelta(hours=intervalo)
            elapsed += intervalo
        return payloads

    def enviar(self):
        if not DEMO_MODE:
            return
        if not self.itens:
            messagebox.showerror("Erro", "Adicione ao menos um medicamento.")
            return
        payload = {key: entry.get().strip() for key, entry in self.entries.items()}
        if not payload.get("doctor") or not payload.get("sector"):
            messagebox.showerror("Erro", "Informe médico prescritor e clínica.")
            return
        try:
            if payload.get("programmed_time"):
                payload["programmed_time"] = datetime.strptime(payload["programmed_time"], "%H:%M").strftime("%H:%M")
        except ValueError:
            messagebox.showerror("Erro", "O horário deve estar no formato HH:MM, por exemplo 14:30.")
            return
        payload["medicine_ids"] = [item["medicine_id"] for item in self.itens]
        payload["items"] = self.itens

        try:
            payloads = self._gerar_payloads_por_recorrencia(payload)
        except Exception as erro:
            messagebox.showerror("Erro", str(erro))
            return

        criadas = 0
        falhas = []
        usou_local = False
        for p in payloads:
            try:
                enviar_prescricao_api(p)
                criadas += 1
            except Exception as erro_api:
                try:
                    enviar_prescricao_local(p)
                    criadas += 1
                    usou_local = True
                except Exception as erro_local:
                    falhas.append(f"{p.get('date_stamp')} {p.get('programmed_time')}: API={erro_api}; local={erro_local}")

        if falhas:
            messagebox.showerror("Erro", "Algumas ocorrências não foram criadas:\n" + "\n".join(falhas[:5]))
            return

        if usou_local:
            self.modo_dados.set("Modo: banco local após falha da API")
        modo = "prescrição" if criadas == 1 else "ocorrências de prescrição contínua"
        messagebox.showinfo("Sucesso", f"{criadas} {modo} criada(s). Elas aparecerão no app de dispensação nas próximas 24h.")
        self._clear_items()


def main():
    root = create_window()
    PrescricaoApp(root)
    root.mainloop()
