from datetime import date

from golgibot.dados.conexao import get_connection
from golgibot.dados.eventos import log_event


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


def get_prescriptions(status=None, *, scheduled_date: date | None = None):
    conn = get_connection()
    cursor = conn.cursor()
    sql = "SELECT id, patient_name, patient_record, doctor, sector, bed, date_stamp, time_stamp, programmed_time, shift, recurrence_interval_hours, recurrence_group, status FROM prescriptions"
    params = []
    filters = []
    if status:
        filters.append("status = ?")
        params.append(status)
    if scheduled_date is not None:
        # Registros da API podem ter mês e dia sem zero à esquerda.
        year, month, day = scheduled_date.year, scheduled_date.month, scheduled_date.day
        dates = sorted({f"{year:04d}-{m}-{d}"
                        for m in (str(month), f"{month:02d}")
                        for d in (str(day), f"{day:02d}")})
        placeholders = ", ".join("?" for _ in dates)
        filters.append(f"date_stamp IN ({placeholders})")
        params.extend(dates)
    if filters:
        sql += " WHERE " + " AND ".join(filters)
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


def get_prescription_by_id(prescription_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM prescriptions WHERE id = ?", (prescription_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None
