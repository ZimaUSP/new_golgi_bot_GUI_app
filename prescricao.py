import os
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, date, timedelta
import requests
from ui_theme import COLORS, apply_theme, make_card, info_banner, section_title

# Mantém o simulador compatível com a API, mas também permite funcionar sem API.
# Isso evita travar a apresentação caso outro api.py antigo esteja rodando na porta 5000.
API_URL = os.environ.get("GOLGI_API_URL", "http://127.0.0.1:5000")
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# Garante que, quando o programa for aberto por duplo clique, o banco usado seja
# o mesmo da pasta do projeto, e não a pasta corrente do Windows.
os.chdir(SCRIPT_DIR)


def carregar_medicamentos_api():
    response = requests.get(f"{API_URL}/medicines", timeout=3)
    response.raise_for_status()
    return response.json()


def carregar_medicamentos_local():
    from database import create_tables, seed_demo_data, list_medicines
    create_tables()
    seed_demo_data()
    return list_medicines()


def enviar_prescricao_api(payload):
    response = requests.post(f"{API_URL}/prescriptions", json=payload, timeout=5)
    response.raise_for_status()
    return response.json()


def enviar_prescricao_local(payload):
    from database import create_tables, seed_demo_data, create_prescription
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
        self.root.geometry("1180x800")
        self.root.minsize(1040, 700)
        apply_theme(self.root)
        self.medicamentos = []
        self.lookup = {}
        self.itens = []
        self.modo_dados = tk.StringVar(value="tentando API...")
        self._build()
        self._carregar()

    def _build(self):
        outer = tk.Frame(self.root, bg=COLORS["bg"])
        outer.pack(fill="both", expand=True)
        header = tk.Frame(outer, bg=COLORS["primary"], padx=22, pady=14)
        header.pack(fill="x")
        tk.Label(header, text="GolgiBot", font=("Arial", 22, "bold"), bg=COLORS["primary"], fg="white").pack(side="left")
        tk.Label(header, text="Simulador de entrada de prescrições", font=("Arial", 16, "bold"), bg=COLORS["primary"], fg="white").pack(side="left", padx=24)

        canvas = tk.Canvas(outer, highlightthickness=0, bg=COLORS["bg"])
        scrollbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        wrapper = tk.Frame(canvas, padx=24, pady=18, bg=COLORS["bg"])
        window_id = canvas.create_window((0, 0), window=wrapper, anchor="nw")
        wrapper.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window_id, width=e.width))
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        tk.Label(wrapper, text="Simulador de entrada de prescrições", font=("Arial", 24, "bold"), fg=COLORS["text"], bg=COLORS["bg"]).pack(anchor="w", pady=(0, 8))
        info_banner(
            wrapper,
            "Como o hospital ainda não possui prescrição eletrônica estruturada, esta tela simula a entrada de prescrições para testar o fluxo de dispensação.",
        ).pack(fill="x", anchor="w", pady=(0, 8))
        tk.Label(wrapper, textvariable=self.modo_dados, fg=COLORS["primary"], bg=COLORS["bg"], font=("Arial", 12, "bold")).pack(anchor="w", pady=(0, 12))

        card_form = make_card(wrapper)
        card_form.pack(fill="x", anchor="w", pady=(0, 12))
        tk.Label(card_form, text="Dados da prescrição", font=("Arial", 16, "bold"), fg=COLORS["text"], bg=COLORS["surface"]).pack(anchor="w", pady=(0, 8))
        form = tk.Frame(card_form, bg=COLORS["surface"])
        form.pack(anchor="w")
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
        for i, (label, key) in enumerate(fields):
            tk.Label(form, text=label + ":").grid(row=i, column=0, sticky="w", pady=3)
            entry = tk.Entry(form, width=46)
            entry.grid(row=i, column=1, sticky="w", pady=3, padx=6)
            entry.insert(0, defaults.get(key, ""))
            self.entries[key] = entry

        self.continua_var = tk.IntVar(value=0)
        tk.Checkbutton(form, text="Prescrição contínua / recorrente", variable=self.continua_var).grid(row=len(fields), column=0, columnspan=2, sticky="w", pady=(8, 2))
        tk.Label(form, text="Intervalo (horas):").grid(row=len(fields)+1, column=0, sticky="w", pady=3)
        self.intervalo = tk.Entry(form, width=10)
        self.intervalo.grid(row=len(fields)+1, column=1, sticky="w", pady=3, padx=6)
        self.intervalo.insert(0, "6")
        tk.Label(form, text="Gerar para próximas horas:").grid(row=len(fields)+2, column=0, sticky="w", pady=3)
        self.horizonte = tk.Entry(form, width=10)
        self.horizonte.grid(row=len(fields)+2, column=1, sticky="w", pady=3, padx=6)
        self.horizonte.insert(0, "24")
        tk.Label(form, text="Ex.: 08:00 a cada 6h gera 08:00, 14:00, 20:00 e 02:00 para dispensação por turnos.", fg=COLORS["muted"]).grid(row=len(fields)+3, column=0, columnspan=2, sticky="w", pady=2)

        sep = tk.Frame(wrapper, height=1, bg=COLORS["border"])
        sep.pack(fill="x", pady=12)

        section_title(wrapper, "Adicionar medicamento à prescrição").pack(anchor="w")
        add_frame = tk.Frame(wrapper)
        add_frame.pack(anchor="w", pady=4)
        tk.Label(add_frame, text="Medicamento:").grid(row=0, column=0, sticky="w")
        self.combo = ttk.Combobox(add_frame, width=65, state="readonly")
        self.combo.grid(row=0, column=1, padx=6, pady=3)
        tk.Button(add_frame, text="Recarregar lista", command=self._carregar).grid(row=0, column=2, padx=6)

        tk.Label(add_frame, text="Quantidade:").grid(row=1, column=0, sticky="w")
        self.qtd = tk.Entry(add_frame, width=8)
        self.qtd.grid(row=1, column=1, sticky="w", padx=6, pady=3)
        self.qtd.insert(0, "1")
        tk.Label(add_frame, text="Dose/observação:").grid(row=2, column=0, sticky="w")
        self.dose = tk.Entry(add_frame, width=68)
        self.dose.grid(row=2, column=1, sticky="w", padx=6, pady=3)
        tk.Button(add_frame, text="Adicionar item", command=self.adicionar_item).grid(row=2, column=2, padx=6)

        self.lista = tk.Listbox(wrapper, width=112, height=10)
        self.lista.pack(anchor="w", pady=8)
        btns = tk.Frame(wrapper)
        btns.pack(anchor="w")
        tk.Button(btns, text="Remover item selecionado", command=self.remover_item).pack(side="left", padx=(0, 8))
        tk.Button(btns, text="Criar prescrição teste rápida", command=self.criar_prescricao_teste).pack(side="left")
        tk.Button(wrapper, text="Enviar prescrição simulada", height=2, command=self.enviar).pack(anchor="w", pady=14)

    def _carregar(self):
        origem = "API"
        try:
            self.medicamentos = carregar_medicamentos_api()
            self.modo_dados.set(f"Modo: API conectada em {API_URL}")
        except Exception as erro_api:
            try:
                self.medicamentos = carregar_medicamentos_local()
                origem = "LOCAL"
                self.modo_dados.set(
                    "Modo: banco local. A API não respondeu corretamente; o simulador continuará funcionando pela base SQLite da pasta."
                )
            except Exception as erro_local:
                messagebox.showerror(
                    "Erro",
                    "Não foi possível carregar medicamentos pela API nem pelo banco local.\n\n"
                    f"Erro da API: {erro_api}\n\nErro local: {erro_local}"
                )
                return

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
            messagebox.showwarning(
                "Sem medicamentos",
                "Nenhum medicamento cadastrado. Cadastre tipos de medicamentos no app principal."
            )
        if origem == "LOCAL":
            # Não é erro: é uma proteção para permitir testar sem API.
            pass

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
        self.itens.append(item)
        self.lista.insert(
            tk.END,
            f"{med['name']} {med.get('concentration') or ''} | qtd {qtd} | {item['dose_text']}"
        )

    def remover_item(self):
        idx = self.lista.curselection()
        if not idx:
            return
        i = idx[0]
        self.lista.delete(i)
        self.itens.pop(i)

    def criar_prescricao_teste(self):
        if not self.medicamentos:
            self._carregar()
        self.itens.clear()
        self.lista.delete(0, tk.END)
        for idx, med in enumerate(self.medicamentos[:2]):
            qty = 2 if idx == 0 else 1
            item = {
                "medicine_id": med["id"],
                "quantity": qty,
                "dose_text": med.get("default_dose") or "Dose teste",
                "observations": "Item automático de teste",
            }
            self.itens.append(item)
            self.lista.insert(tk.END, f"{med['name']} {med.get('concentration') or ''} | qtd {qty} | {item['dose_text']}")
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
        self.itens.clear()
        self.lista.delete(0, tk.END)


def main():
    root = tk.Tk()
    PrescricaoApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
