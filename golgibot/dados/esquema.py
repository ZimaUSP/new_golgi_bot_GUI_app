from golgibot.dados.conexao import get_connection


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
