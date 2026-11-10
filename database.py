import csv
import os
import sqlite3
from datetime import datetime, date

DATABASE_NAME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "golgibot.db")


def get_connection():
    conn = sqlite3.connect(DATABASE_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def _column_names(cursor, table_name):
    cursor.execute(f"PRAGMA table_info({table_name})")
    return {row[1] for row in cursor.fetchall()}


def create_tables():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            nusp TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            usertype INTEGER NOT NULL
        )
    """)

    # Cadastro do TIPO de medicamento, nao da capsula/unidade fisica.

    # Se a base vier de uma versao antiga do prototipo, as tabelas de medicamentos
    # e prescricoes podem ter colunas obrigatorias que nao fazem mais sentido
    # (ex.: validade no cadastro do tipo de medicamento). Para evitar erros NOT NULL,
    # recriamos apenas essas tabelas operacionais.
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='medicines'")
    if cursor.fetchone():
        old_cols = _column_names(cursor, "medicines")
        if "expiration" in old_cols or "position" in old_cols:
            cursor.execute("DROP TABLE IF EXISTS medicines")
            cursor.execute("DROP TABLE IF EXISTS stock_units")
            cursor.execute("DROP TABLE IF EXISTS prescription_items")
            cursor.execute("DROP TABLE IF EXISTS dispensations")
            cursor.execute("DROP TABLE IF EXISTS events")

    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='prescriptions'")
    if cursor.fetchone():
        old_cols = _column_names(cursor, "prescriptions")
        if "medicine_ids" in old_cols:
            cursor.execute("DROP TABLE IF EXISTS prescriptions")
            cursor.execute("DROP TABLE IF EXISTS prescription_items")
            cursor.execute("DROP TABLE IF EXISTS dispensations")
            cursor.execute("DROP TABLE IF EXISTS events")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS medicines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            concentration TEXT,
            pharmaceutical_form TEXT,
            route TEXT,
            default_dose TEXT,
            position_row INTEGER,
            position_col INTEGER,
            position_label TEXT,
            min_stock_quantity INTEGER NOT NULL DEFAULT 0,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Migracoes simples para bases antigas do prototipo.
    medicine_cols = _column_names(cursor, "medicines")
    migrations = {
        "pharmaceutical_form": "ALTER TABLE medicines ADD COLUMN pharmaceutical_form TEXT",
        "route": "ALTER TABLE medicines ADD COLUMN route TEXT",
        "default_dose": "ALTER TABLE medicines ADD COLUMN default_dose TEXT",
        "position_row": "ALTER TABLE medicines ADD COLUMN position_row INTEGER",
        "position_col": "ALTER TABLE medicines ADD COLUMN position_col INTEGER",
        "position_label": "ALTER TABLE medicines ADD COLUMN position_label TEXT",
        "min_stock_quantity": "ALTER TABLE medicines ADD COLUMN min_stock_quantity INTEGER NOT NULL DEFAULT 0",
        "active": "ALTER TABLE medicines ADD COLUMN active INTEGER NOT NULL DEFAULT 1",
        "created_at": "ALTER TABLE medicines ADD COLUMN created_at TEXT NOT NULL DEFAULT '2026-01-01 00:00:00'",
    }
    for col, sql in migrations.items():
        if col not in medicine_cols:
            cursor.execute(sql)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS stock_units (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            medicine_id INTEGER NOT NULL,
            qrcode TEXT NOT NULL UNIQUE,
            lot TEXT,
            expiration TEXT,
            manufacturer TEXT,
            anvisa_code TEXT,
            status TEXT NOT NULL DEFAULT 'EM_ESTOQUE',
            position_row INTEGER,
            position_col INTEGER,
            position_label TEXT,
            created_at TEXT NOT NULL,
            created_by_nusp TEXT NOT NULL,
            FOREIGN KEY (medicine_id) REFERENCES medicines(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS prescriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_name TEXT,
            patient_record TEXT,
            doctor TEXT NOT NULL,
            sector TEXT NOT NULL,
            bed TEXT,
            date_stamp TEXT NOT NULL,
            time_stamp TEXT NOT NULL,
            programmed_time TEXT,
            shift TEXT,
            recurrence_interval_hours INTEGER,
            recurrence_group TEXT,
            status TEXT NOT NULL DEFAULT 'PENDENTE'
        )
    """)

    prescription_cols = _column_names(cursor, "prescriptions")
    presc_migrations = {
        "patient_name": "ALTER TABLE prescriptions ADD COLUMN patient_name TEXT",
        "patient_record": "ALTER TABLE prescriptions ADD COLUMN patient_record TEXT",
        "bed": "ALTER TABLE prescriptions ADD COLUMN bed TEXT",
        "shift": "ALTER TABLE prescriptions ADD COLUMN shift TEXT",
        "recurrence_interval_hours": "ALTER TABLE prescriptions ADD COLUMN recurrence_interval_hours INTEGER",
        "recurrence_group": "ALTER TABLE prescriptions ADD COLUMN recurrence_group TEXT",
        "status": "ALTER TABLE prescriptions ADD COLUMN status TEXT NOT NULL DEFAULT 'PENDENTE'",
    }
    for col, sql in presc_migrations.items():
        if col not in prescription_cols:
            cursor.execute(sql)
    try:
        cursor.execute("UPDATE prescriptions SET shift = CASE WHEN CAST(substr(programmed_time,1,2) AS INTEGER) >= 4 AND CAST(substr(programmed_time,1,2) AS INTEGER) < 12 THEN 'MANHA' WHEN CAST(substr(programmed_time,1,2) AS INTEGER) >= 12 AND CAST(substr(programmed_time,1,2) AS INTEGER) < 20 THEN 'TARDE' ELSE 'NOITE' END WHERE shift IS NULL AND programmed_time IS NOT NULL")
    except Exception:
        pass

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS prescription_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            prescription_id INTEGER NOT NULL,
            medicine_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 1,
            dose_text TEXT,
            observations TEXT,
            status TEXT NOT NULL DEFAULT 'PENDENTE',
            FOREIGN KEY (prescription_id) REFERENCES prescriptions(id),
            FOREIGN KEY (medicine_id) REFERENCES medicines(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS dispensations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nusp TEXT NOT NULL,
            prescription_id INTEGER NOT NULL,
            prescription_item_id INTEGER,
            stock_unit_id INTEGER,
            medicine_qrcode TEXT NOT NULL,
            time_stamp TEXT NOT NULL,
            validation_mode TEXT,
            shift TEXT,
            status TEXT NOT NULL DEFAULT 'ATIVA',
            reversed_at TEXT,
            reversed_by_nusp TEXT,
            reversal_observation TEXT,
            FOREIGN KEY (prescription_id) REFERENCES prescriptions(id),
            FOREIGN KEY (prescription_item_id) REFERENCES prescription_items(id),
            FOREIGN KEY (stock_unit_id) REFERENCES stock_units(id)
        )
    """)

    disp_cols = _column_names(cursor, "dispensations")
    disp_migrations = {
        "prescription_item_id": "ALTER TABLE dispensations ADD COLUMN prescription_item_id INTEGER",
        "stock_unit_id": "ALTER TABLE dispensations ADD COLUMN stock_unit_id INTEGER",
        "validation_mode": "ALTER TABLE dispensations ADD COLUMN validation_mode TEXT",
        "shift": "ALTER TABLE dispensations ADD COLUMN shift TEXT",
        "status": "ALTER TABLE dispensations ADD COLUMN status TEXT NOT NULL DEFAULT 'ATIVA'",
        "reversed_at": "ALTER TABLE dispensations ADD COLUMN reversed_at TEXT",
        "reversed_by_nusp": "ALTER TABLE dispensations ADD COLUMN reversed_by_nusp TEXT",
        "reversal_observation": "ALTER TABLE dispensations ADD COLUMN reversal_observation TEXT",
    }
    for col, sql in disp_migrations.items():
        if col not in disp_cols:
            cursor.execute(sql)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            nusp TEXT NOT NULL,
            prescription_id INTEGER,
            prescription_item_id INTEGER,
            medicine_id INTEGER,
            stock_unit_id INTEGER,
            patient_name TEXT,
            doctor TEXT,
            sector TEXT,
            details TEXT,
            created_at TEXT NOT NULL
        )
    """)



    cursor.execute("""
        CREATE TABLE IF NOT EXISTS usability_test_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            participant_code TEXT NOT NULL,
            participant_profile TEXT,
            task_code TEXT NOT NULL,
            task_title TEXT NOT NULL,
            start_time TEXT,
            end_time TEXT NOT NULL,
            duration_seconds REAL,
            outcome TEXT NOT NULL,
            help_count INTEGER NOT NULL DEFAULT 0,
            error_count INTEGER NOT NULL DEFAULT 0,
            click_count INTEGER NOT NULL DEFAULT 0,
            ease_score INTEGER,
            safety_score INTEGER,
            visual_comfort_score INTEGER,
            confidence_score INTEGER,
            notes TEXT,
            observer_nusp TEXT,
            created_at TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS position_coordinates (
            position_label TEXT PRIMARY KEY,
            x REAL NOT NULL,
            z REAL NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()

def get_setting(key, default=None):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = cursor.fetchone()
    conn.commit()
    conn.close()
    return row["value"] if row else default


def set_setting(key, value):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()


def migrate_legacy_port():
    """Importa current_port.txt (projeto antigo) para settings.esp_port, se existir."""
    base = os.path.dirname(os.path.abspath(__file__))
    for candidate in [
        os.path.join(base, "dados", "current_port.txt"),
        os.path.join(base, "current_port.txt"),
    ]:
        if os.path.exists(candidate) and not get_setting("esp_port"):
            try:
                with open(candidate, "r", encoding="utf-8") as f:
                    port = f.read().strip()
                if port:
                    set_setting("esp_port", port)
            except Exception:
                pass
            return


def _label_to_row_col(position_label):
    """Converte '3-C' ou '3-AB' em (row, col_number)."""
    row_str, col_str = str(position_label).split("-")
    row = int(row_str)
    col = 0
    for ch in col_str.upper():
        col = col * 26 + (ord(ch) - 64)
    return row, col


def get_coordinates(position_label):
    """Retorna (x, z) para um position_label, ou None se não cadastrado."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT x, z FROM position_coordinates WHERE position_label = ?", (position_label,))
    row = cursor.fetchone()
    conn.close()
    return (float(row["x"]), float(row["z"])) if row else None


def set_coordinates(position_label, x, z):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO position_coordinates (position_label, x, z, updated_at)
        VALUES (?, ?, ?, ?)
    """, (position_label, float(x), float(z), datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()
    conn.close()


def list_coordinates():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT position_label, x, z, updated_at FROM position_coordinates ORDER BY position_label")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def populate_default_coordinates(spacing_cm=100.0):
    """Popula position_coordinates para todo position_label em uso.

    Heurística provisória até haver medição real do braço:
        x = (número da coluna) * spacing_cm   [A=1, B=2, ..., T=20]
        z = (número da linha)  * spacing_cm   [1..10]
    Posição '3-C' → x = 30.0, z = 30.0.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT DISTINCT position_label FROM medicines
        WHERE active = 1 AND position_label IS NOT NULL
    """)
    labels = [r["position_label"] for r in cursor.fetchall()]
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for label in labels:
        try:
            row, col = _label_to_row_col(label)
            x = col * float(spacing_cm)
            z = row * float(spacing_cm)
            cursor.execute("""
                INSERT INTO position_coordinates
                    (position_label, x, z, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(position_label)
                DO UPDATE SET
                    x = excluded.x,
                    z = excluded.z,
                    updated_at = excluded.updated_at
            """, (label, x, z, now))
        except Exception:
            pass
    conn.commit()
    conn.close()

def seed_demo_data():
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


def add_user(name, nusp, password, usertype):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO users (name, nusp, password, usertype) VALUES (?, ?, ?, ?)", (name, nusp, password, int(usertype)))
    conn.commit()
    conn.close()


def check_user(nusp, password):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE nusp = ? AND password = ?", (nusp, password))
    user = cursor.fetchone()
    conn.close()
    return user is not None


def check_usertype(nusp):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT usertype FROM users WHERE nusp = ?", (nusp,))
    row = cursor.fetchone()
    conn.close()
    return [(row["usertype"],)] if row else []




def get_usertype_value(nusp):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT usertype FROM users WHERE nusp = ?", (nusp,))
    row = cursor.fetchone()
    conn.close()
    return int(row["usertype"]) if row else None


def has_full_access(nusp):
    """Perfil 1 = farmacêutico/admin. Perfil 4 é mantido como legado/supervisor de versões anteriores."""
    return get_usertype_value(nusp) in (1, 4)


def list_users():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, nusp, usertype FROM users ORDER BY name, nusp")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows

def add_medicine_type(name, concentration, pharmaceutical_form, route, default_dose, position_row, position_col, min_stock_quantity=0):
    label = make_position_label(position_row, position_col)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, name, concentration
        FROM medicines
        WHERE active = 1 AND position_row = ? AND position_col = ?
    """, (position_row, position_col))
    occupied = cursor.fetchone()
    if occupied:
        conn.close()
        desc = f"{occupied['name']} {occupied['concentration'] or ''}".strip()
        raise ValueError(f"A posição {label} já está ocupada por {desc}. Escolha uma posição livre para evitar mistura de medicamentos.")
    try:
        min_stock_quantity = int(min_stock_quantity or 0)
    except Exception:
        min_stock_quantity = 0
    if min_stock_quantity < 0:
        min_stock_quantity = 0
    cursor.execute("""
        INSERT INTO medicines (name, concentration, pharmaceutical_form, route, default_dose, position_row, position_col, position_label, min_stock_quantity)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (name, concentration, pharmaceutical_form, route, default_dose, position_row, position_col, label, min_stock_quantity))
    medicine_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return medicine_id


def list_occupied_positions():
    """Retorna posições já ocupadas por tipos ativos de medicamentos."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, name, concentration, position_row, position_col, position_label, min_stock_quantity
        FROM medicines
        WHERE active = 1 AND position_row IS NOT NULL AND position_col IS NOT NULL
        ORDER BY position_row, position_col
    """)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def list_medicines(active_only=True):
    conn = get_connection()
    cursor = conn.cursor()
    sql = "SELECT id, name, concentration, pharmaceutical_form, route, default_dose, position_row, position_col, position_label, min_stock_quantity FROM medicines"
    if active_only:
        sql += " WHERE active = 1"
    sql += " ORDER BY name, concentration"
    cursor.execute(sql)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows




def update_medicine_type(medicine_id, name, concentration, pharmaceutical_form, route, default_dose, position_row, position_col, min_stock_quantity=0):
    label = make_position_label(position_row, position_col)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, name, concentration
        FROM medicines
        WHERE active = 1 AND position_row = ? AND position_col = ? AND id <> ?
    """, (position_row, position_col, medicine_id))
    occupied = cursor.fetchone()
    if occupied:
        conn.close()
        desc = f"{occupied['name']} {occupied['concentration'] or ''}".strip()
        raise ValueError(f"A posição {label} já está ocupada por {desc}.")
    try:
        min_stock_quantity = int(min_stock_quantity or 0)
    except Exception:
        min_stock_quantity = 0
    if min_stock_quantity < 0:
        min_stock_quantity = 0
    cursor.execute("""
        UPDATE medicines
        SET name = ?, concentration = ?, pharmaceutical_form = ?, route = ?, default_dose = ?,
            position_row = ?, position_col = ?, position_label = ?, min_stock_quantity = ?
        WHERE id = ?
    """, (name, concentration, pharmaceutical_form, route, default_dose, position_row, position_col, label, min_stock_quantity, medicine_id))
    conn.commit()
    conn.close()
    return True


def deactivate_medicine_type(medicine_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) AS n FROM stock_units WHERE medicine_id = ? AND status = 'EM_ESTOQUE'", (medicine_id,))
    in_stock = int(cursor.fetchone()["n"] or 0)
    if in_stock > 0:
        conn.close()
        raise ValueError("Não é possível apagar/desativar este medicamento enquanto houver unidades em estoque. Remova/dispense/ajuste o estoque antes.")
    cursor.execute("UPDATE medicines SET active = 0, position_row = NULL, position_col = NULL, position_label = NULL WHERE id = ?", (medicine_id,))
    conn.commit()
    conn.close()
    return True


def get_stock_summary_by_position():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            m.id AS medicine_id,
            m.name,
            m.concentration,
            m.pharmaceutical_form,
            m.route,
            m.default_dose,
            m.position_row,
            m.position_col,
            m.position_label,
            COALESCE(m.min_stock_quantity, 0) AS min_stock_quantity,
            SUM(CASE WHEN su.status = 'EM_ESTOQUE' THEN 1 ELSE 0 END) AS stock_qty,
            SUM(CASE WHEN su.status = 'DISPENSADO' THEN 1 ELSE 0 END) AS dispensed_qty,
            COUNT(su.id) AS total_units
        FROM medicines m
        LEFT JOIN stock_units su ON su.medicine_id = m.id
        WHERE m.active = 1
        GROUP BY m.id
        ORDER BY m.position_row, m.position_col, m.name
    """)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def list_stock_units_for_medicine(medicine_id, status=None):
    conn = get_connection()
    cursor = conn.cursor()
    sql = """
        SELECT su.*, m.name AS medicine_name, m.concentration, m.pharmaceutical_form, m.route,
               m.position_label AS medicine_position_label
        FROM stock_units su
        JOIN medicines m ON m.id = su.medicine_id
        WHERE su.medicine_id = ?
    """
    params = [medicine_id]
    if status:
        sql += " AND su.status = ?"
        params.append(status)
    sql += " ORDER BY su.status, su.expiration, su.qrcode"
    cursor.execute(sql, params)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows

def get_medicine(medicine_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM medicines WHERE id = ?", (medicine_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def _excel_col_label(col):
    """Converte 1 -> A, 2 -> B, ... 26 -> Z, 27 -> AA."""
    col = int(col)
    label = ""
    while col > 0:
        col, rem = divmod(col - 1, 26)
        label = chr(65 + rem) + label
    return label or "?"


def make_position_label(row, col):
    """Posição visual no padrão linha-número e coluna-letra, como planilha.

    Exemplo: linha 2, coluna 4 => 2-D.
    """
    if row in (None, "") or col in (None, ""):
        return "Nao definida"
    return f"{int(row)}-{_excel_col_label(int(col))}"


def shift_from_time(programmed_time):
    """Retorna MANHA (04-12), TARDE (12-20) ou NOITE (20-04)."""
    try:
        hour = int(str(programmed_time or "00:00").split(":")[0])
    except Exception:
        hour = 0
    if 4 <= hour < 12:
        return "MANHA"
    if 12 <= hour < 20:
        return "TARDE"
    return "NOITE"


def shift_label(shift):
    return {"MANHA": "Manhã (04h-12h)", "TARDE": "Tarde (12h-20h)", "NOITE": "Noite (20h-04h)"}.get(str(shift or "").upper(), "-")


def normalize_expiration_date(value):
    """Normaliza validade para YYYY-MM-DD. Aceita YYYY-MM-DD, DD/MM/YYYY ou DD-MM-YYYY."""
    raw = str(value or "").strip()
    if not raw:
        raise ValueError("Informe a validade da unidade. Formato esperado: AAAA-MM-DD ou DD/MM/AAAA.")
    formats = ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"]
    for fmt in formats:
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError("Data de validade inválida. Use AAAA-MM-DD, por exemplo 2027-12-31, ou DD/MM/AAAA, por exemplo 31/12/2027.")


def ensure_not_expired(expiration):
    exp = datetime.strptime(normalize_expiration_date(expiration), "%Y-%m-%d").date()
    if exp < date.today():
        raise ValueError(f"Medicamento vencido ({exp.isoformat()}). Cadastro bloqueado para evitar dispensação de unidade expirada.")
    return exp.isoformat()


def parse_qrcode_payload(payload):
    """
    Aceita código de barras simples ou textos simulados como:
    QR123|2027-12-31
    QR123|LOTE45|2027-12-31|Fabricante|Registro
    Retorna os campos conhecidos, mas a tela de estoque usa apenas código de barras e validade.
    """
    parts = [p.strip() for p in str(payload or "").split("|") if p.strip()]
    result = {"qrcode": parts[0] if parts else "", "lot": "", "expiration": "", "manufacturer": "", "anvisa_code": ""}
    if len(parts) == 2:
        result["expiration"] = parts[1]
    elif len(parts) >= 3:
        result["lot"] = parts[1]
        result["expiration"] = parts[2]
        if len(parts) > 3:
            result["manufacturer"] = parts[3]
        if len(parts) > 4:
            result["anvisa_code"] = parts[4]
    return result


def add_stock_unit(medicine_id, qrcode, lot, expiration, manufacturer, anvisa_code, created_by_nusp):
    medicine = get_medicine(medicine_id)
    if not medicine:
        raise ValueError("Tipo de medicamento nao encontrado.")
    qrcode = str(qrcode or "").strip()
    if not qrcode:
        raise ValueError("Informe o código de barras único da unidade.")
    expiration = ensure_not_expired(expiration)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO stock_units (
            medicine_id, qrcode, lot, expiration, manufacturer, anvisa_code, status,
            position_row, position_col, position_label, created_at, created_by_nusp
        ) VALUES (?, ?, ?, ?, ?, ?, 'EM_ESTOQUE', ?, ?, ?, ?, ?)
    """, (
        medicine_id, qrcode, lot, expiration, manufacturer, anvisa_code,
        medicine.get("position_row"), medicine.get("position_col"), medicine.get("position_label"), now, created_by_nusp
    ))
    stock_unit_id = cursor.lastrowid
    conn.commit()
    conn.close()
    log_event(
        event_type="REESTOQUE",
        nusp=created_by_nusp,
        medicine_id=medicine_id,
        stock_unit_id=stock_unit_id,
        details=f"Entrada em estoque. código={qrcode}; lote={lot}; validade={expiration}; posicao={medicine.get('position_label')}"
    )
    return stock_unit_id


def list_stock_units(status=None):
    conn = get_connection()
    cursor = conn.cursor()
    sql = """
        SELECT su.*, m.name AS medicine_name, m.concentration, m.pharmaceutical_form, m.route
        FROM stock_units su
        JOIN medicines m ON m.id = su.medicine_id
    """
    params = []
    if status:
        sql += " WHERE su.status = ?"
        params.append(status)
    sql += " ORDER BY m.name, su.expiration"
    cursor.execute(sql, params)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_stock_unit_by_qrcode(qrcode):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT su.*, m.name AS medicine_name, m.concentration, m.position_label AS medicine_position
        FROM stock_units su
        JOIN medicines m ON m.id = su.medicine_id
        WHERE su.qrcode = ?
    """, (qrcode,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def create_prescription(doctor, sector, medicine_ids, date_stamp, time_stamp, programmed_time, patient_name="Paciente simulado", patient_record="", bed="", item_details=None, recurrence_interval_hours=None, recurrence_group=None):
    """medicine_ids pode ser lista de ids ou string separada por virgula. item_details opcional: lista de dicts."""
    if isinstance(medicine_ids, str):
        ids = [int(x.strip()) for x in medicine_ids.split(",") if x.strip()]
    else:
        ids = [int(x) for x in medicine_ids]
    if not ids:
        raise ValueError("Selecione ao menos um medicamento.")
    shift = shift_from_time(programmed_time)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO prescriptions (patient_name, patient_record, doctor, sector, bed, date_stamp, time_stamp, programmed_time, shift, recurrence_interval_hours, recurrence_group, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDENTE')
    """, (patient_name, patient_record, doctor, sector, bed, date_stamp, time_stamp, programmed_time, shift, recurrence_interval_hours, recurrence_group))
    prescription_id = cursor.lastrowid

    details_by_id = {}
    if item_details:
        for item in item_details:
            details_by_id[int(item["medicine_id"])] = item

    for mid in ids:
        item = details_by_id.get(mid, {})
        qty = int(item.get("quantity", 1) or 1)
        dose_text = item.get("dose_text", "")
        observations = item.get("observations", "")
        cursor.execute("""
            INSERT INTO prescription_items (prescription_id, medicine_id, quantity, dose_text, observations, status)
            VALUES (?, ?, ?, ?, ?, 'PENDENTE')
        """, (prescription_id, mid, qty, dose_text, observations))

    conn.commit()
    conn.close()
    rec_txt = f"; prescricao continua a cada {recurrence_interval_hours}h" if recurrence_interval_hours else ""
    log_event("PRESCRICAO_CRIADA", "SISTEMA", prescription_id=prescription_id, patient_name=patient_name, doctor=doctor, sector=sector, details=f"Prescricao simulada com {len(ids)} item(ns); turno={shift_label(shift)}{rec_txt}")
    return prescription_id


def get_prescriptions(status=None):
    conn = get_connection()
    cursor = conn.cursor()
    sql = "SELECT id, patient_name, patient_record, doctor, sector, bed, date_stamp, time_stamp, programmed_time, shift, recurrence_interval_hours, recurrence_group, status FROM prescriptions"
    params = []
    if status:
        sql += " WHERE status = ?"
        params.append(status)
    sql += " ORDER BY date_stamp DESC, programmed_time"
    cursor.execute(sql, params)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_prescription_items(prescription_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT pi.*, m.name, m.concentration, m.pharmaceutical_form, m.route, m.position_label
        FROM prescription_items pi
        JOIN medicines m ON m.id = pi.medicine_id
        WHERE pi.prescription_id = ?
        ORDER BY pi.id
    """, (prescription_id,))
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def check_prescription_status(prescription_id):
    items = get_prescription_items(prescription_id)
    return bool(items) and all(item["status"] == "DISPENSADO" for item in items)


def get_item_dispensed_count(prescription_item_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) AS n FROM dispensations WHERE prescription_item_id = ? AND COALESCE(status, 'ATIVA') = 'ATIVA'", (prescription_item_id,))
    n = cursor.fetchone()["n"]
    conn.close()
    return int(n or 0)


def save_dispensation(nusp, prescription_id, prescription_item_id, qrcode, validation_mode="CODIGO_BARRAS_SIMULADO"):
    item = next((i for i in get_prescription_items(prescription_id) if int(i["id"]) == int(prescription_item_id)), None)
    if not item:
        raise ValueError("Item da prescricao nao encontrado.")
    stock_unit = get_stock_unit_by_qrcode(qrcode)
    if not stock_unit:
        raise ValueError("Código de barras não encontrado no estoque.")
    if int(stock_unit["medicine_id"]) != int(item["medicine_id"]):
        raise ValueError(f"Código de barras lido pertence a {stock_unit['medicine_name']}, mas a prescricao pede {item['name']}.")
    expiration = stock_unit.get("expiration")
    if expiration:
        try:
            exp_dt = datetime.strptime(str(expiration), "%Y-%m-%d").date()
            if exp_dt < datetime.now().date():
                raise ValueError(f"Unidade com validade vencida ({expiration}); não pode ser dispensada.")
        except ValueError as exc:
            if "não pode ser dispensada" in str(exc):
                raise
            raise ValueError(f"Validade da unidade inválida ({expiration}); não pode ser dispensada.")
    if stock_unit["status"] != "EM_ESTOQUE":
        raise ValueError(f"Unidade com status {stock_unit['status']}; não pode ser dispensada novamente.")
    already = get_item_dispensed_count(prescription_item_id)
    requested_qty = int(item.get("quantity") or 1)
    if already >= requested_qty:
        raise ValueError("A quantidade prescrita para este item já foi totalmente dispensada.")

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO dispensations (nusp, prescription_id, prescription_item_id, stock_unit_id, medicine_qrcode, time_stamp, validation_mode, shift, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ATIVA')
    """, (nusp, prescription_id, prescription_item_id, stock_unit["id"], qrcode, now, validation_mode, shift_from_time(get_prescription_by_id(prescription_id).get("programmed_time") if get_prescription_by_id(prescription_id) else None)))
    cursor.execute("UPDATE stock_units SET status = 'DISPENSADO' WHERE id = ?", (stock_unit["id"],))
    if already + 1 >= requested_qty:
        cursor.execute("UPDATE prescription_items SET status = 'DISPENSADO' WHERE id = ?", (prescription_item_id,))
    else:
        cursor.execute("UPDATE prescription_items SET status = 'PARCIAL' WHERE id = ?", (prescription_item_id,))
    cursor.execute("SELECT COUNT(*) AS pending FROM prescription_items WHERE prescription_id = ? AND status <> 'DISPENSADO'", (prescription_id,))
    if cursor.fetchone()["pending"] == 0:
        cursor.execute("UPDATE prescriptions SET status = 'DISPENSADA' WHERE id = ?", (prescription_id,))
    conn.commit()
    conn.close()

    presc = get_prescription_by_id(prescription_id)
    log_event(
        event_type="DISPENSACAO",
        nusp=nusp,
        prescription_id=prescription_id,
        prescription_item_id=prescription_item_id,
        medicine_id=item["medicine_id"],
        stock_unit_id=stock_unit["id"],
        patient_name=presc.get("patient_name") if presc else "",
        doctor=presc.get("doctor") if presc else "",
        sector=presc.get("sector") if presc else "",
        details=f"Dispensado {item['name']} {item.get('concentration') or ''}; código de barras={qrcode}; validade={stock_unit.get('expiration')}; item {already + 1}/{requested_qty}; turno={shift_label(presc.get('shift') if presc else None)}"
    )



def list_active_dispensations_for_prescription(prescription_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT d.*, pi.quantity, pi.dose_text, m.name AS medicine_name, m.concentration,
               su.qrcode, su.expiration, p.patient_name, p.doctor, p.sector, p.bed, p.programmed_time, p.shift
        FROM dispensations d
        JOIN prescription_items pi ON pi.id = d.prescription_item_id
        JOIN medicines m ON m.id = pi.medicine_id
        JOIN stock_units su ON su.id = d.stock_unit_id
        JOIN prescriptions p ON p.id = d.prescription_id
        WHERE d.prescription_id = ? AND COALESCE(d.status, 'ATIVA') = 'ATIVA'
        ORDER BY d.time_stamp DESC, d.id DESC
    """, (prescription_id,))
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def reverse_dispensation(dispensation_id, nusp, observation=""):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT d.*, p.patient_name, p.doctor, p.sector, m.id AS medicine_id, m.name AS medicine_name, m.concentration, su.qrcode
        FROM dispensations d
        JOIN prescriptions p ON p.id = d.prescription_id
        JOIN prescription_items pi ON pi.id = d.prescription_item_id
        JOIN medicines m ON m.id = pi.medicine_id
        JOIN stock_units su ON su.id = d.stock_unit_id
        WHERE d.id = ?
    """, (dispensation_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        raise ValueError("Dispensação não encontrada.")
    if row["status"] == "ESTORNADA":
        conn.close()
        raise ValueError("Esta dispensação já foi estornada.")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("""
        UPDATE dispensations
        SET status = 'ESTORNADA', reversed_at = ?, reversed_by_nusp = ?, reversal_observation = ?
        WHERE id = ?
    """, (now, nusp, observation, dispensation_id))
    cursor.execute("UPDATE stock_units SET status = 'EM_ESTOQUE' WHERE id = ?", (row["stock_unit_id"],))
    cursor.execute("UPDATE prescription_items SET status = 'PENDENTE' WHERE id = ?", (row["prescription_item_id"],))
    cursor.execute("UPDATE prescriptions SET status = 'PENDENTE' WHERE id = ?", (row["prescription_id"],))
    conn.commit()
    conn.close()
    log_event(
        event_type="ESTORNO",
        nusp=nusp,
        prescription_id=row["prescription_id"],
        prescription_item_id=row["prescription_item_id"],
        medicine_id=row["medicine_id"],
        stock_unit_id=row["stock_unit_id"],
        patient_name=row["patient_name"],
        doctor=row["doctor"],
        sector=row["sector"],
        details=f"Estorno de {row['medicine_name']} {row['concentration'] or ''}; código de barras={row['qrcode']}; observação={observation or '-'}"
    )
    return True


def export_dispensation_report_pdf(filepath, prescription_id, current_user):
    presc = get_prescription_by_id(prescription_id)
    items = get_prescription_items(prescription_id)
    disp = list_active_dispensations_for_prescription(prescription_id)
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.units import cm
    except Exception:
        return export_dispensation_report_html(filepath.replace('.pdf', '.html'), prescription_id, current_user)
    doc = SimpleDocTemplate(filepath, pagesize=A4, rightMargin=1.2*cm, leftMargin=1.2*cm, topMargin=1.2*cm, bottomMargin=1.2*cm)
    styles = getSampleStyleSheet()
    story = [Paragraph("Relatório de dispensação - GolgiBot", styles["Title"])]
    story += [Paragraph(f"Paciente: {presc.get('patient_name') or '-'} | Registro: {presc.get('patient_record') or '-'} | Leito: {presc.get('bed') or '-'}", styles["Normal"])]
    story += [Paragraph(f"Clínica: {presc.get('sector') or '-'} | Médico prescritor: {presc.get('doctor') or '-'}", styles["Normal"])]
    story += [Paragraph(f"Horário: {presc.get('programmed_time') or '-'} | Turno: {shift_label(presc.get('shift'))} | Usuário que gerou: {current_user}", styles["Normal"]), Spacer(1, 0.3*cm)]
    data = [["Medicamento", "Qtd", "Dose", "Códigos de barras dispensados"]]
    disp_by_item = {}
    for d in disp:
        disp_by_item.setdefault(d['prescription_item_id'], []).append(d.get('qrcode') or d.get('medicine_qrcode') or '')
    for it in items:
        med = f"{it.get('name')} {it.get('concentration') or ''}"
        codes = ", ".join(disp_by_item.get(it['id'], [])) or "A dispensar"
        data.append([med, str(it.get('quantity') or 1), it.get('dose_text') or '-', codes])
    table = Table(data, repeatRows=1, colWidths=[6*cm, 1.5*cm, 4*cm, 6*cm])
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.lightgrey),('GRID',(0,0),(-1,-1),0.25,colors.grey),('VALIGN',(0,0),(-1,-1),'TOP'),('FONTSIZE',(0,0),(-1,-1),9)]))
    story.append(table)
    story += [Spacer(1, 1.2*cm), Paragraph("Assinatura do funcionário que administrará os medicamentos:", styles["Normal"]), Spacer(1, 0.8*cm), Paragraph("____________________________________________________________", styles["Normal"])]
    story += [Spacer(1, 0.4*cm), Paragraph("Observações: ____________________________________________________________", styles["Normal"])]
    doc.build(story)
    return filepath


def export_dispensation_report_html(filepath, prescription_id, current_user):
    presc = get_prescription_by_id(prescription_id)
    items = get_prescription_items(prescription_id)
    disp = list_active_dispensations_for_prescription(prescription_id)
    disp_by_item = {}
    for d in disp:
        disp_by_item.setdefault(d['prescription_item_id'], []).append(d.get('qrcode') or d.get('medicine_qrcode') or '')
    rows = []
    for it in items:
        rows.append(f"<tr><td>{it.get('name')} {it.get('concentration') or ''}</td><td>{it.get('quantity') or 1}</td><td>{it.get('dose_text') or '-'}</td><td>{', '.join(disp_by_item.get(it['id'], [])) or 'A dispensar'}</td></tr>")
    html = f"""<!doctype html><html><head><meta charset='utf-8'><title>Relatório de dispensação</title>
<style>body{{font-family:Arial;margin:28px;font-size:16px}} table{{border-collapse:collapse;width:100%;margin-top:16px}} td,th{{border:1px solid #777;padding:8px}} th{{background:#eee}} .sig{{margin-top:60px}}</style></head><body>
<h1>Relatório de dispensação - GolgiBot</h1>
<p><b>Paciente:</b> {presc.get('patient_name') or '-'} &nbsp; <b>Registro:</b> {presc.get('patient_record') or '-'} &nbsp; <b>Leito:</b> {presc.get('bed') or '-'}</p>
<p><b>Clínica:</b> {presc.get('sector') or '-'} &nbsp; <b>Médico:</b> {presc.get('doctor') or '-'} &nbsp; <b>Turno:</b> {shift_label(presc.get('shift'))}</p>
<p><b>Usuário que gerou:</b> {current_user}</p>
<table><tr><th>Medicamento</th><th>Qtd</th><th>Dose</th><th>Códigos de barras dispensados</th></tr>{''.join(rows)}</table>
<div class='sig'>Assinatura do funcionário que administrará os medicamentos:<br><br>____________________________________________________________</div>
</body></html>"""
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(html)
    return filepath

def get_prescription_by_id(prescription_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM prescriptions WHERE id = ?", (prescription_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def log_event(event_type, nusp, prescription_id=None, prescription_item_id=None, medicine_id=None, stock_unit_id=None, patient_name=None, doctor=None, sector=None, details=""):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO events (event_type, nusp, prescription_id, prescription_item_id, medicine_id, stock_unit_id, patient_name, doctor, sector, details, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (event_type, nusp, prescription_id, prescription_item_id, medicine_id, stock_unit_id, patient_name, doctor, sector, details, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()
    conn.close()


def get_events(patient_filter=None, medicine_id=None, nusp_filter=None, current_user=None, can_view_all=False, clinic_filter=None, start_date=None, end_date=None, status_filter=None):
    """Lista eventos com filtros. Usuário operacional só enxerga os próprios eventos.

    patient_filter agora filtra a matrícula/registro do paciente quando há prescrição associada.
    clinic_filter filtra o campo interno sector, exibido para o usuário como "Clínica".
    status_filter filtra o status da prescrição associada: PENDENTE, PARCIAL ou DISPENSADA.
    """
    conn = get_connection()
    cursor = conn.cursor()
    sql = """
        SELECT e.*, m.name AS medicine_name, m.concentration AS medicine_concentration, su.qrcode,
               p.patient_record, p.status AS prescription_status
        FROM events e
        LEFT JOIN medicines m ON m.id = e.medicine_id
        LEFT JOIN stock_units su ON su.id = e.stock_unit_id
        LEFT JOIN prescriptions p ON p.id = e.prescription_id
        WHERE 1=1
    """
    params = []
    if current_user and not can_view_all:
        sql += " AND e.nusp = ?"
        params.append(current_user)
    elif nusp_filter:
        sql += " AND e.nusp = ?"
        params.append(nusp_filter)
    if patient_filter:
        sql += " AND (COALESCE(p.patient_record, '') LIKE ? OR COALESCE(e.patient_name, '') LIKE ?)"
        params.extend([f"%{patient_filter}%", f"%{patient_filter}%"])
    if clinic_filter:
        sql += " AND COALESCE(e.sector, '') LIKE ?"
        params.append(f"%{clinic_filter}%")
    if status_filter:
        sql += " AND COALESCE(p.status, '') = ?"
        params.append(status_filter)
    if medicine_id:
        sql += " AND e.medicine_id = ?"
        params.append(int(medicine_id))
    if start_date:
        sql += " AND date(e.created_at) >= date(?)"
        params.append(start_date)
    if end_date:
        sql += " AND date(e.created_at) <= date(?)"
        params.append(end_date)
    sql += " ORDER BY e.created_at DESC, e.id DESC"
    cursor.execute(sql, params)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows

def _event_fields():
    return ["created_at", "event_type", "nusp", "patient_record", "patient_name", "doctor", "sector", "medicine_name", "qrcode", "prescription_status", "details"]


def export_events_csv(filepath, patient_filter=None, medicine_id=None, nusp_filter=None, current_user=None, can_view_all=False, clinic_filter=None, start_date=None, end_date=None, status_filter=None):
    rows = get_events(patient_filter=patient_filter, medicine_id=medicine_id, nusp_filter=nusp_filter, current_user=current_user, can_view_all=can_view_all, clinic_filter=clinic_filter, start_date=start_date, end_date=end_date, status_filter=status_filter)
    fields = _event_fields()
    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return filepath


def export_events_html(filepath, patient_filter=None, medicine_id=None, nusp_filter=None, current_user=None, can_view_all=False, clinic_filter=None, start_date=None, end_date=None, status_filter=None, selected_fields=None):
    rows = get_events(patient_filter=patient_filter, medicine_id=medicine_id, nusp_filter=nusp_filter, current_user=current_user, can_view_all=can_view_all, clinic_filter=clinic_filter, start_date=start_date, end_date=end_date, status_filter=status_filter)
    html_rows = []
    for r in rows:
        html_rows.append("<tr>" + "".join(f"<td>{str(r.get(k) or '')}</td>" for k in _event_fields()) + "</tr>")
    filtros = []
    if patient_filter:
        filtros.append(f"Paciente contém: {patient_filter}")
    if clinic_filter:
        filtros.append(f"Clínica contém: {clinic_filter}")
    if medicine_id:
        filtros.append(f"Medicamento ID: {medicine_id}")
    if start_date:
        filtros.append(f"Data inicial: {start_date}")
    if end_date:
        filtros.append(f"Data final: {end_date}")
    if status_filter:
        filtros.append(f"Status: {status_filter}")
    if current_user and not can_view_all:
        filtros.append(f"Usuário: {current_user}")
    elif nusp_filter:
        filtros.append(f"Usuário: {nusp_filter}")
    filtros_txt = " | ".join(filtros) if filtros else "sem filtros"
    html = f"""<!doctype html>
<html><head><meta charset='utf-8'><title>Relatorio Golgi</title>
<style>body{{font-family:Arial,sans-serif;margin:24px}} table{{border-collapse:collapse;width:100%;font-size:12px}} th,td{{border:1px solid #aaa;padding:6px;vertical-align:top}} th{{background:#eee}}</style></head>
<body><h1>Relatorio de transacoes - Golgi</h1><p>Gerado em {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p><p>Filtros: {filtros_txt}</p>
<table><thead><tr><th>Horario</th><th>Evento</th><th>Usuario</th><th>Paciente</th><th>Medico</th><th>Clínica</th><th>Medicamento</th><th>Codigo de barras</th><th>Detalhes</th></tr></thead><tbody>{''.join(html_rows)}</tbody></table></body></html>"""
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(html)
    return filepath

def export_events_pdf(filepath, patient_filter=None, medicine_id=None, nusp_filter=None, current_user=None, can_view_all=False, clinic_filter=None, start_date=None, end_date=None, status_filter=None, selected_fields=None):
    rows = get_events(patient_filter=patient_filter, medicine_id=medicine_id, nusp_filter=nusp_filter, current_user=current_user, can_view_all=can_view_all, clinic_filter=clinic_filter, start_date=start_date, end_date=end_date, status_filter=status_filter)
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.units import cm
    except Exception:
        # fallback semelhante a PDF: HTML abrivel/imprimivel.
        return export_events_html(filepath.replace(".pdf", ".html"), patient_filter=patient_filter, medicine_id=medicine_id, nusp_filter=nusp_filter, current_user=current_user, can_view_all=can_view_all, clinic_filter=clinic_filter, start_date=start_date, end_date=end_date)

    doc = SimpleDocTemplate(filepath, pagesize=landscape(A4), rightMargin=1*cm, leftMargin=1*cm, topMargin=1*cm, bottomMargin=1*cm)
    styles = getSampleStyleSheet()
    filtros = []
    if patient_filter:
        filtros.append(f"Paciente contém: {patient_filter}")
    if clinic_filter:
        filtros.append(f"Clínica contém: {clinic_filter}")
    if medicine_id:
        filtros.append(f"Medicamento ID: {medicine_id}")
    if start_date:
        filtros.append(f"Data inicial: {start_date}")
    if end_date:
        filtros.append(f"Data final: {end_date}")
    if status_filter:
        filtros.append(f"Status: {status_filter}")
    if current_user and not can_view_all:
        filtros.append(f"Usuário: {current_user}")
    elif nusp_filter:
        filtros.append(f"Usuário: {nusp_filter}")
    filtros_txt = " | ".join(filtros) if filtros else "sem filtros"
    story = [Paragraph("Relatorio de transacoes - Golgi", styles["Title"]), Paragraph(f"Gerado em {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles["Normal"]), Paragraph(f"Filtros: {filtros_txt}", styles["Normal"]), Spacer(1, 0.3*cm)]
    field_labels = {
        "created_at": "Horário", "event_type": "Evento", "nusp": "Usuário",
        "patient_record": "Matrícula", "patient_name": "Paciente", "doctor": "Médico",
        "sector": "Clínica", "medicine_name": "Medicamento", "qrcode": "Código de barras",
        "prescription_status": "Status", "details": "Detalhes",
    }
    fields = selected_fields or ["created_at", "event_type", "nusp", "patient_record", "sector", "medicine_name", "qrcode", "prescription_status", "details"]
    data = [[field_labels.get(f, f) for f in fields]]
    for r in rows:
        data.append([str(r.get(k) or "") for k in fields])
    # Larguras aproximadas; o ReportLab ajusta o conteúdo com quebra simples.
    base_widths = {"created_at": 2.7*cm, "event_type": 2.4*cm, "nusp": 1.7*cm, "patient_record": 2.4*cm,
                   "patient_name": 3.0*cm, "doctor": 3.0*cm, "sector": 2.5*cm, "medicine_name": 3.0*cm,
                   "qrcode": 3.2*cm, "prescription_status": 2.0*cm, "details": 7.0*cm}
    table = Table(data, repeatRows=1, colWidths=[base_widths.get(f, 3*cm) for f in fields])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.lightgrey),
        ("GRID", (0,0), (-1,-1), 0.25, colors.grey),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("FONTSIZE", (0,0), (-1,-1), 7),
    ]))
    story.append(table)
    doc.build(story)
    return filepath


# ---------------- Dados e métricas para teste de usabilidade ----------------
def prepare_usability_test_data(observer_nusp="SISTEMA"):
    """Cria uma base densa e realista para o teste com usuários.

    A base contém pelo menos 60 tipos de medicamentos, mais de 100 unidades em
    estoque e cerca de 20 prescrições por turno. Também cria códigos estáveis
    usados nas tarefas do formulário de teste.
    """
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

def save_usability_test_result(participant_code, participant_profile, task_code, task_title, start_time, end_time,
                               duration_seconds, outcome, help_count=0, error_count=0, click_count=0,
                               ease_score=None, safety_score=None, visual_comfort_score=None, confidence_score=None,
                               notes="", observer_nusp=""):
    create_tables()
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO usability_test_results (
            participant_code, participant_profile, task_code, task_title, start_time, end_time,
            duration_seconds, outcome, help_count, error_count, click_count,
            ease_score, safety_score, visual_comfort_score, confidence_score,
            notes, observer_nusp, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        participant_code, participant_profile, task_code, task_title, start_time, end_time,
        duration_seconds, outcome, int(help_count or 0), int(error_count or 0), int(click_count or 0),
        ease_score, safety_score, visual_comfort_score, confidence_score,
        notes, observer_nusp, datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ))
    conn.commit()
    conn.close()


def list_usability_test_results():
    create_tables()
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM usability_test_results ORDER BY created_at DESC, id DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def export_usability_test_results_csv(filepath):
    rows = list_usability_test_results()
    fields = ["created_at", "participant_code", "participant_profile", "task_code", "task_title", "duration_seconds", "outcome", "help_count", "error_count", "click_count", "ease_score", "safety_score", "visual_comfort_score", "confidence_score", "notes", "observer_nusp"]
    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return filepath


def export_usability_test_results_pdf(filepath):
    rows = list_usability_test_results()
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.units import cm
    except Exception:
        # fallback simples em texto se reportlab nao estiver instalado
        txt_path = filepath.replace(".pdf", ".txt")
        with open(txt_path, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(str(r) + "\n")
        return txt_path
    doc = SimpleDocTemplate(filepath, pagesize=landscape(A4), rightMargin=0.8*cm, leftMargin=0.8*cm, topMargin=0.8*cm, bottomMargin=0.8*cm)
    styles = getSampleStyleSheet()
    story = [Paragraph("Relatório de teste de usabilidade - GolgiBot", styles["Title"]), Paragraph(f"Gerado em {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles["Normal"]), Spacer(1, 0.25*cm)]
    data = [["Participante", "Perfil", "Tarefa", "Duração(s)", "Resultado", "Ajuda", "Erros", "Cliques", "Facilidade", "Segurança", "Conforto", "Confiança", "Notas"]]
    for r in rows:
        data.append([str(r.get(k) or "") for k in ["participant_code", "participant_profile", "task_code", "duration_seconds", "outcome", "help_count", "error_count", "click_count", "ease_score", "safety_score", "visual_comfort_score", "confidence_score", "notes"]])
    table = Table(data, repeatRows=1, colWidths=[2.3*cm,2.6*cm,2.0*cm,1.8*cm,2.5*cm,1.3*cm,1.3*cm,1.3*cm,1.8*cm,1.8*cm,1.8*cm,1.8*cm,8.0*cm])
    table.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.lightgrey), ("GRID", (0,0), (-1,-1), 0.25, colors.grey), ("VALIGN", (0,0), (-1,-1), "TOP"), ("FONTSIZE", (0,0), (-1,-1), 7)]))
    story.append(table)
    doc.build(story)
    return filepath
