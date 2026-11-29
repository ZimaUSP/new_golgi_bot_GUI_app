from datetime import datetime

from golgibot.dados.conexao import get_connection
from golgibot.dados.estoque import get_stock_unit_by_qrcode
from golgibot.dados.eventos import log_event
from golgibot.dados.prescricoes import (
    get_prescription_by_id,
    get_prescription_items,
    shift_from_time,
    shift_label,
)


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
