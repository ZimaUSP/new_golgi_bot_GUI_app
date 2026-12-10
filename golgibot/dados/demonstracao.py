import sqlite3
from datetime import datetime

from golgibot.dados.conexao import DEMO_MODE, get_connection, require_demo_mode
from golgibot.dados.esquema import create_tables
from golgibot.dados.estoque import make_position_label
from golgibot.dados.prescricoes import shift_from_time, shift_label


def seed_demo_data():
    if not DEMO_MODE:
        return
    create_tables()
    conn = get_connection()
    cursor = conn.cursor()
    users = [
        ("Farmaceutica Demo", "123", "123", 1),
        ("Operacional Demo", "456", "123", 2),
    ]
    for user in users:
        try:
            cursor.execute("INSERT INTO users (name, nusp, password, usertype) VALUES (?, ?, ?, ?)", user)
        except sqlite3.IntegrityError:
            pass

    cursor.execute("SELECT COUNT(*) AS n FROM medicines")
    if cursor.fetchone()["n"] == 0:
        meds = [
            ("Dipirona", "500 mg", "Comprimido", "VO", "1 comprimido", 2, 4, "L02-C04", 4),
            ("Paracetamol", "750 mg", "Comprimido", "VO", "1 comprimido", 3, 2, "L03-C02", 4),
            ("Omeprazol", "20 mg", "Capsula", "VO", "1 capsula", 4, 6, "L04-C06", 3),
            ("Ondansetrona", "4 mg", "Ampola", "IV", "1 ampola", 7, 1, "L07-C01", 3),
        ]
        cursor.executemany("""
            INSERT INTO medicines (name, concentration, pharmaceutical_form, route, default_dose, position_row, position_col, position_label, min_stock_quantity)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, meds)



    # Dados demo mínimos para a apresentação: permitem testar o app principal
    # mesmo antes de criar prescrições pelo simulador externo.
    cursor.execute("SELECT COUNT(*) AS n FROM stock_units")
    if cursor.fetchone()["n"] == 0:
        cursor.execute("SELECT id, name FROM medicines ORDER BY id LIMIT 4")
        med_rows = cursor.fetchall()
        for med in med_rows:
            base = str(med["name"]).upper()[:3].replace(" ", "") or "MED"
            for i in range(1, 3):
                qrcode = f"QR-{base}-{med['id']}-{i}"
                try:
                    # Inserção direta para evitar recursão de log_event durante o seed inicial.
                    cursor.execute("SELECT position_row, position_col, position_label FROM medicines WHERE id = ?", (med["id"],))
                    pos = cursor.fetchone()
                    cursor.execute("""
                        INSERT INTO stock_units (medicine_id, qrcode, lot, expiration, manufacturer, anvisa_code, status, position_row, position_col, position_label, created_at, created_by_nusp)
                        VALUES (?, ?, ?, ?, ?, ?, 'EM_ESTOQUE', ?, ?, ?, ?, ?)
                    """, (
                        med["id"], qrcode, f"LOTE-DEMO-{i}", "2027-12-31", "Fabricante Demo", "ANVISA-DEMO",
                        pos["position_row"], pos["position_col"], pos["position_label"], datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "SISTEMA"
                    ))
                except sqlite3.IntegrityError:
                    pass

    cursor.execute("SELECT COUNT(*) AS n FROM prescriptions")
    if cursor.fetchone()["n"] == 0:
        cursor.execute("""
            INSERT INTO prescriptions (patient_name, patient_record, doctor, sector, bed, date_stamp, time_stamp, programmed_time, shift, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDENTE')
        """, ("Paciente Demonstração", "HU-DEMO-001", "Dra. Prescritora Demo", "Internação", "A-101", datetime.now().date().isoformat(), datetime.now().strftime("%H:%M"), "14:00", shift_from_time("14:00")))
        prescription_id = cursor.lastrowid
        cursor.execute("SELECT id, default_dose FROM medicines ORDER BY id LIMIT 2")
        for med in cursor.fetchall():
            cursor.execute("""
                INSERT INTO prescription_items (prescription_id, medicine_id, quantity, dose_text, observations, status)
                VALUES (?, ?, 1, ?, ?, 'PENDENTE')
            """, (prescription_id, med["id"], med["default_dose"] or "Dose demo", "Prescrição criada automaticamente para teste"))
        cursor.execute("""
            INSERT INTO events (event_type, nusp, prescription_id, patient_name, doctor, sector, details, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, ("PRESCRICAO_CRIADA", "SISTEMA", prescription_id, "Paciente Demonstração", "Dra. Prescritora Demo", "Internação", "Prescrição demo criada para facilitar testes do protótipo", datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

    conn.commit()
    conn.close()


def prepare_usability_test_data(observer_nusp="SISTEMA"):
    """Cria uma base densa e realista para o teste com usuários.

    A base contém pelo menos 60 tipos de medicamentos, mais de 100 unidades em
    estoque e cerca de 20 prescrições por turno. Também cria códigos estáveis
    usados nas tarefas do formulário de teste.
    """
    require_demo_mode()
    create_tables()
    now = datetime.now()
    today = now.date().isoformat()
    conn = get_connection()
    cur = conn.cursor()

    base_catalog = [
        ("Dipirona", "500 mg", "Comprimido", "VO", "1 comprimido"),
        ("Paracetamol", "750 mg", "Comprimido", "VO", "1 comprimido"),
        ("Omeprazol", "20 mg", "Cápsula", "VO", "1 cápsula"),
        ("Ondansetrona", "4 mg", "Ampola", "IV", "1 ampola"),
        ("Metoclopramida", "10 mg/2 mL", "Ampola", "IV/IM", "1 ampola"),
        ("Ceftriaxona", "1 g", "Frasco-ampola", "IV", "1 frasco"),
        ("Amoxicilina + Clavulanato", "875/125 mg", "Comprimido", "VO", "1 comprimido"),
        ("Losartana", "50 mg", "Comprimido", "VO", "1 comprimido"),
        ("Atenolol", "25 mg", "Comprimido", "VO", "1 comprimido"),
        ("Enoxaparina", "40 mg/0,4 mL", "Seringa", "SC", "1 seringa"),
        ("Insulina Regular", "100 UI/mL", "Frasco", "SC/IV", "conforme escala"),
        ("Soro Fisiológico", "0,9% 100 mL", "Bolsa", "IV", "1 bolsa"),
        ("Soro Fisiológico", "0,9% 500 mL", "Bolsa", "IV", "1 bolsa"),
        ("Cloreto de Potássio", "19,1% 10 mL", "Ampola", "IV", "conforme diluição"),
        ("Furosemida", "20 mg/2 mL", "Ampola", "IV/IM", "1 ampola"),
        ("Hidrocortisona", "100 mg", "Frasco-ampola", "IV", "1 frasco"),
        ("Tramadol", "50 mg/mL", "Ampola", "IV/IM", "1 ampola"),
        ("Morfina", "10 mg/mL", "Ampola", "IV/SC", "conforme prescrição"),
        ("Bromoprida", "10 mg", "Comprimido", "VO", "1 comprimido"),
        ("Pantoprazol", "40 mg", "Frasco-ampola", "IV", "1 frasco"),
        ("Dexametasona", "4 mg/mL", "Ampola", "IV/IM", "1 ampola"),
        ("Heparina", "5000 UI/0,25 mL", "Ampola", "SC", "1 ampola"),
        ("Água para injetáveis", "10 mL", "Ampola", "Diluente", "conforme preparo"),
        ("Glicose", "50% 10 mL", "Ampola", "IV", "conforme prescrição"),
        ("Cetoprofeno", "100 mg", "Frasco-ampola", "IV", "1 frasco"),
        ("Ranitidina", "50 mg/2 mL", "Ampola", "IV", "1 ampola"),
        ("Prednisona", "20 mg", "Comprimido", "VO", "1 comprimido"),
        ("Sinvastatina", "20 mg", "Comprimido", "VO", "1 comprimido"),
        ("Captopril", "25 mg", "Comprimido", "VO", "1 comprimido"),
        ("AAS", "100 mg", "Comprimido", "VO", "1 comprimido"),
        ("Clopidogrel", "75 mg", "Comprimido", "VO", "1 comprimido"),
        ("Haloperidol", "5 mg/mL", "Ampola", "IM", "1 ampola"),
        ("Midazolam", "5 mg/mL", "Ampola", "IV", "conforme prescrição"),
        ("Diazepam", "10 mg/2 mL", "Ampola", "IV", "conforme prescrição"),
        ("Fenitoína", "50 mg/mL", "Ampola", "IV", "conforme prescrição"),
        ("Fenobarbital", "100 mg", "Comprimido", "VO", "1 comprimido"),
        ("Carbamazepina", "200 mg", "Comprimido", "VO", "1 comprimido"),
        ("Levotiroxina", "50 mcg", "Comprimido", "VO", "1 comprimido"),
        ("Metformina", "850 mg", "Comprimido", "VO", "1 comprimido"),
        ("Glibenclamida", "5 mg", "Comprimido", "VO", "1 comprimido"),
        ("Nifedipino", "20 mg", "Comprimido", "VO", "1 comprimido"),
        ("Anlodipino", "5 mg", "Comprimido", "VO", "1 comprimido"),
        ("Espironolactona", "25 mg", "Comprimido", "VO", "1 comprimido"),
        ("Varfarina", "5 mg", "Comprimido", "VO", "conforme INR"),
        ("Clonazepam", "2 mg", "Comprimido", "VO", "conforme prescrição"),
        ("Fluconazol", "150 mg", "Cápsula", "VO", "1 cápsula"),
        ("Azitromicina", "500 mg", "Comprimido", "VO", "1 comprimido"),
        ("Gentamicina", "80 mg/2 mL", "Ampola", "IV/IM", "1 ampola"),
        ("Vancomicina", "500 mg", "Frasco-ampola", "IV", "conforme prescrição"),
        ("Meropenem", "1 g", "Frasco-ampola", "IV", "conforme prescrição"),
        ("Noradrenalina", "4 mg/4 mL", "Ampola", "IV", "conforme prescrição"),
        ("Adrenalina", "1 mg/mL", "Ampola", "IV/IM", "conforme emergência"),
        ("Atropina", "0,25 mg/mL", "Ampola", "IV/IM", "conforme prescrição"),
        ("Lidocaína", "2% 20 mL", "Frasco", "Local/IV", "conforme prescrição"),
        ("Bicarbonato de Sódio", "8,4% 10 mL", "Ampola", "IV", "conforme prescrição"),
        ("Sulfato de Magnésio", "50% 10 mL", "Ampola", "IV", "conforme prescrição"),
        ("Gluconato de Cálcio", "10% 10 mL", "Ampola", "IV", "conforme prescrição"),
        ("Albumina Humana", "20% 50 mL", "Frasco", "IV", "conforme prescrição"),
        ("Manitol", "20% 250 mL", "Frasco", "IV", "conforme prescrição"),
        ("Polivitamínico", "Comprimido", "Comprimido", "VO", "1 comprimido"),
    ]

    # Cria posições únicas dentro da matriz 20x10 (colunas 1-20, linhas 1-10).
    catalog = []
    for idx, (name, conc, form, route, dose) in enumerate(base_catalog[:60]):
        row = (idx // 20) + 1
        col = (idx % 20) + 1
        min_stock = 3 + (idx % 6)
        catalog.append((name, conc, form, route, dose, row, col, min_stock))

    for name, conc, form, route, dose, row, col, min_stock in catalog:
        label = make_position_label(row, col)
        cur.execute("""
            SELECT * FROM medicines
            WHERE active = 1 AND name = ? AND COALESCE(concentration, '') = ?
            ORDER BY id LIMIT 1
        """, (name, conc))
        med = cur.fetchone()
        if med:
            cur.execute("""
                UPDATE medicines
                SET pharmaceutical_form=?, route=?, default_dose=?, position_row=?, position_col=?, position_label=?, min_stock_quantity=?
                WHERE id=?
            """, (form, route, dose, row, col, label, min_stock, med["id"]))
        else:
            cur.execute("""
                INSERT INTO medicines (name, concentration, pharmaceutical_form, route, default_dose,
                    position_row, position_col, position_label, min_stock_quantity, active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """, (name, conc, form, route, dose, row, col, label, min_stock))
    conn.commit()

    cur.execute("SELECT * FROM medicines WHERE active=1 ORDER BY position_row, position_col, name")
    meds = [dict(r) for r in cur.fetchall()]
    med_by_full = {(m["name"], m.get("concentration") or ""): m for m in meds}
    med_by_name = {}
    for m in meds:
        med_by_name.setdefault(m["name"], m)

    def med(name, conc=None):
        return med_by_full.get((name, conc or "")) if conc is not None else med_by_name.get(name)

    stamp = now.strftime("%m%d%H%M%S")
    created_codes = []

    def upsert_stock(medicine, code, expiration="2027-12-31", status="EM_ESTOQUE"):
        if not medicine:
            return
        cur.execute("SELECT id FROM stock_units WHERE qrcode = ?", (code,))
        row = cur.fetchone()
        if row:
            cur.execute("""
                UPDATE stock_units
                SET medicine_id=?, expiration=?, status=?, position_row=?, position_col=?, position_label=?
                WHERE id=?
            """, (medicine["id"], expiration, status, medicine.get("position_row"), medicine.get("position_col"), medicine.get("position_label"), row["id"]))
        else:
            cur.execute("""
                INSERT INTO stock_units (medicine_id, qrcode, lot, expiration, manufacturer, anvisa_code, status,
                    position_row, position_col, position_label, created_at, created_by_nusp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                medicine["id"], code, f"LT-{stamp}", expiration, "HU-USP", "", status,
                medicine.get("position_row"), medicine.get("position_col"), medicine.get("position_label"),
                now.strftime("%Y-%m-%d %H:%M:%S"), observer_nusp
            ))
        created_codes.append(code)

    # Códigos estáveis alinhados às tarefas do formulário de teste.
    upsert_stock(med("Dipirona"), "QR-DIP-1-1", "2027-12-31")
    upsert_stock(med("Omeprazol"), "QR-OME-3-1", "2027-12-31")
    upsert_stock(med("Paracetamol"), "TEST-DIP-003", "2027-12-31")  # propositalmente errado para uma prescrição de Dipirona
    upsert_stock(med("Dipirona"), "TEST-DIP-004", "2027-12-31")
    upsert_stock(med("Dipirona"), "TEST-DIP-005", "2020-01-01")  # vencido
    upsert_stock(med("Dipirona"), "TEST-DIP-006", "2027-12-31")
    upsert_stock(med("Dipirona"), "TEST-DIP-007", "2020-01-01")
    upsert_stock(med("Dipirona"), "TEST-DIP-008", "2028-01-01")
    upsert_stock(med("Paracetamol"), "TEST-REP-001", "2027-12-31")

    # Estoque adicional para poluir a matriz.
    for idx, medicine in enumerate(meds[:60]):
        min_q = int(medicine.get("min_stock_quantity") or 4)
        target = max(1, min_q - 1) if idx % 7 == 0 else min_q + (idx % 5) + 2
        cur.execute("SELECT COUNT(*) AS n FROM stock_units WHERE medicine_id=? AND status='EM_ESTOQUE'", (medicine["id"],))
        current_stock = int(cur.fetchone()["n"] or 0)
        to_create = max(0, target - current_stock)
        base = ''.join(ch for ch in (medicine["name"][:3] + str(medicine["id"])) if ch.isalnum()).upper() or f"MED{medicine['id']}"
        for i in range(1, to_create + 1):
            upsert_stock(medicine, f"TEST-{stamp}-{base}-{i:02d}", "2027-12-31")

    clinics = ["Clínica Médica", "Clínica Cirúrgica", "Pediatria", "Pronto-Socorro", "UTI"]
    doctors = ["Dra. Helena Costa", "Dr. Marcelo Nunes", "Dra. Ana Ribeiro", "Dr. Paulo Azevedo", "Dra. Camila Torres", "Dr. Ricardo Mello"]
    first_names = ["Ana", "Bruno", "Carla", "Diego", "Elisa", "Fabio", "Gabriela", "Henrique", "Iris", "João", "Karina", "Lucas", "Mariana", "Nicolas", "Olivia", "Pedro", "Renata", "Sofia", "Tiago", "Viviane"]
    last_names = ["Martins", "Lima", "Souza", "Ramos", "Rocha", "Mendes", "Alves", "Castro", "Ferreira", "Pereira"]
    morning_times = ["04:30", "05:00", "05:30", "06:00", "06:30", "07:00", "07:30", "08:00", "08:30", "09:00", "09:30", "10:00", "10:30", "11:00", "11:15", "11:30", "04:45", "05:45", "07:45", "10:45"]
    afternoon_times = ["12:00", "12:30", "13:00", "13:30", "14:00", "14:30", "15:00", "15:30", "16:00", "16:30", "17:00", "17:30", "18:00", "18:30", "19:00", "19:30", "12:15", "14:45", "16:45", "18:45"]
    night_times = ["20:00", "20:30", "21:00", "21:30", "22:00", "22:30", "23:00", "23:30", "00:00", "00:30", "01:00", "01:30", "02:00", "02:30", "03:00", "03:30", "20:15", "21:45", "22:45", "03:45"]

    medicine_pool = [m for m in meds[:60] if m.get("active", 1)]

    def add_presc(patient, record, doctor, clinic, bed, programmed_time, items, recurrence_interval_hours=None, recurrence_group=None):
        shift = shift_from_time(programmed_time)
        cur.execute("""
            INSERT INTO prescriptions (patient_name, patient_record, doctor, sector, bed, date_stamp, time_stamp,
                programmed_time, shift, recurrence_interval_hours, recurrence_group, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDENTE')
        """, (patient, record, doctor, clinic, bed, today, now.strftime("%H:%M"), programmed_time, shift, recurrence_interval_hours, recurrence_group))
        pid = cur.lastrowid
        for m, qty, dose, obs in items:
            if not m:
                continue
            cur.execute("""
                INSERT INTO prescription_items (prescription_id, medicine_id, quantity, dose_text, observations, status)
                VALUES (?, ?, ?, ?, ?, 'PENDENTE')
            """, (pid, m["id"], int(qty), dose, obs))
        cur.execute("""
            INSERT INTO events (event_type, nusp, prescription_id, patient_name, doctor, sector, details, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, ("PRESCRICAO_TESTE_CRIADA", observer_nusp, pid, patient, doctor, clinic,
              f"Prescrição fictícia criada para teste. Horário {programmed_time}; turno={shift_label(shift)}.", now.strftime("%Y-%m-%d %H:%M:%S")))
        return pid

    pids = []
    # Prescrições estáveis diretamente relacionadas ao formulário.
    pids.append(add_presc("Ana Martins", f"HU-TEST-ANA-{stamp}", doctors[0], clinics[0], "A-101", "08:00", [(med("Dipirona"), 1, "1 comprimido", "teste código 1"), (med("Omeprazol"), 1, "1 cápsula", "teste código 2")], 6, f"TEST-RUN-{stamp}"))
    pids.append(add_presc("Paciente Código Incorreto", f"HU-TEST-ERR-{stamp}", doctors[1], clinics[1], "B-203", "14:00", [(med("Dipirona"), 1, "1 comprimido", "usar código errado e depois correto")], None, f"TEST-RUN-{stamp}"))
    pids.append(add_presc("Paciente Validade", f"HU-TEST-VAL-{stamp}", doctors[2], clinics[2], "UTI-04", "21:00", [(med("Dipirona"), 1, "1 comprimido", "usar código vencido e depois correto")], None, f"TEST-RUN-{stamp}"))

    # Gera 20 prescrições por turno; as 3 estáveis acima já contam uma em cada turno.
    shifts = [("MANHA", morning_times, 19), ("TARDE", afternoon_times, 19), ("NOITE", night_times, 19)]
    seq = 0
    for shift_name, times, count in shifts:
        for i in range(count):
            seq += 1
            patient = f"Paciente {first_names[(seq+i) % len(first_names)]} {last_names[(seq*2+i) % len(last_names)]}"
            record = f"HU-TEST-{shift_name[:1]}-{stamp}-{i+1:02d}"
            doctor = doctors[(i + seq) % len(doctors)]
            clinic = clinics[(i + seq) % len(clinics)]
            bed_prefix = {"MANHA": "M", "TARDE": "T", "NOITE": "N"}[shift_name]
            bed = f"{bed_prefix}-{100+i:03d}"
            time_ = times[i % len(times)]
            m1 = medicine_pool[(i * 2 + seq) % len(medicine_pool)]
            m2 = medicine_pool[(i * 2 + seq + 7) % len(medicine_pool)]
            qty1 = 2 if i % 5 == 0 else 1
            items = [(m1, qty1, m1.get("default_dose") or "conforme prescrição", "prescrição de teste")]
            if i % 3 != 0:
                items.append((m2, 1, m2.get("default_dose") or "conforme prescrição", "item complementar"))
            interval = 6 if i % 8 == 0 else (12 if i % 11 == 0 else None)
            pids.append(add_presc(patient, record, doctor, clinic, bed, time_, items, interval, f"TEST-RUN-{stamp}"))

    conn.commit()
    cur.execute("SELECT COUNT(*) AS n FROM medicines WHERE active=1")
    med_count = int(cur.fetchone()["n"] or 0)
    cur.execute("SELECT COUNT(*) AS n FROM stock_units WHERE status='EM_ESTOQUE'")
    stock_count = int(cur.fetchone()["n"] or 0)
    cur.execute("SELECT COUNT(*) AS n FROM prescriptions")
    presc_count = int(cur.fetchone()["n"] or 0)
    cur.execute("SELECT COUNT(*) AS n FROM prescription_items")
    item_count = int(cur.fetchone()["n"] or 0)
    conn.close()

    return {
        "stamp": stamp,
        "medicines": med_count,
        "stock_units": stock_count,
        "prescriptions": presc_count,
        "items": item_count,
        "barcodes_prefix": f"TEST-{stamp}",
        "barcodes": created_codes[:60],
        "task_data": [
            {"tarefa": "Login", "descricao": "Entrar como usuário operacional", "dados": ["ID: 456", "Senha: 123"]},
            {"tarefa": "Dispensar prescrição da manhã", "descricao": "Paciente Ana Martins, horário 08:00", "dados": ["Código de barras 1: QR-DIP-1-1", "Código de barras 2: QR-OME-3-1"]},
            {"tarefa": "Código de barras incorreto", "descricao": "Paciente Código Incorreto, horário 14:00", "dados": ["Código incorreto: TEST-DIP-003", "Código correto: TEST-DIP-004"]},
            {"tarefa": "Código fora da validade", "descricao": "Paciente Validade, horário 21:00", "dados": ["Código vencido: TEST-DIP-005", "Código correto: TEST-DIP-006"]},
            {"tarefa": "Reposição", "descricao": "Cadastrar uma unidade em estoque", "dados": ["Código de barras: TEST-REP-001", "Validade: 31/12/2027"]},
            {"tarefa": "Cadastro vencido", "descricao": "Testar bloqueio de validade vencida", "dados": ["Código vencido: TEST-DIP-007 | validade: 01/01/2020", "Código válido: TEST-DIP-008 | validade: 01/01/2028"]},
            {"tarefa": "Estorno", "descricao": "Após dispensar uma prescrição, retornar à mesma prescrição na janela de 24h e estornar uma unidade", "dados": ["Observação sugerida: Prescrição cancelada após reavaliação médica."]},
        ],
    }
