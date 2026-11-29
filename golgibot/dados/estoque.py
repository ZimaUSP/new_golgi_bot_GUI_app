from datetime import datetime, date

from golgibot.dados.conexao import get_connection
from golgibot.dados.eventos import log_event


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
