from datetime import datetime

from golgibot.dados.conexao import get_connection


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
