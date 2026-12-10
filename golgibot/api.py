from flask import Flask, jsonify, request
from datetime import datetime, date

from golgibot.dados.conexao import DEMO_MODE, DEMO_MODE_HEADER
from golgibot.dados.demonstracao import seed_demo_data
from golgibot.dados.esquema import create_tables
from golgibot.dados.estoque import (
    add_medicine_type,
    add_stock_unit,
    list_medicines,
    list_stock_units,
    parse_qrcode_payload,
)
from golgibot.dados.prescricoes import create_prescription, get_prescription_items, get_prescriptions


app = Flask(__name__)
create_tables()
seed_demo_data()


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "message": "API funcionando", "demo_mode": DEMO_MODE})


@app.route("/medicines", methods=["GET", "POST"])
@app.route("/api/medicines", methods=["GET", "POST"])
@app.route("/medicamentos", methods=["GET", "POST"])
def medicines():
    if request.method == "GET":
        return jsonify(list_medicines())
    data = request.get_json() or {}
    mid = add_medicine_type(
        data.get("name", "").strip(),
        data.get("concentration", "").strip(),
        data.get("pharmaceutical_form", "").strip(),
        data.get("route", "").strip(),
        data.get("default_dose", "").strip(),
        int(data.get("position_row") or 1),
        int(data.get("position_col") or 1),
    )
    return jsonify({"message": "Tipo de medicamento cadastrado", "id": mid}), 201


@app.route("/stock_units", methods=["GET", "POST"])
def stock_units():
    if request.method == "GET":
        return jsonify(list_stock_units())
    data = request.get_json() or {}
    payload = parse_qrcode_payload(data.get("barcode") or data.get("codigo_barras") or data.get("qrcode", ""))
    qrcode = payload["qrcode"]
    if not qrcode:
        return jsonify({"error": "codigo de barras e obrigatorio"}), 400
    stock_id = add_stock_unit(
        int(data.get("medicine_id")),
        qrcode,
        data.get("lot") or payload["lot"],
        data.get("expiration") or payload["expiration"],
        data.get("manufacturer") or payload["manufacturer"],
        data.get("anvisa_code") or payload["anvisa_code"],
        data.get("created_by_nusp", "SISTEMA"),
    )
    return jsonify({"message": "Unidade cadastrada no estoque", "id": stock_id}), 201


@app.route("/prescriptions", methods=["GET", "POST"])
@app.route("/api/prescriptions", methods=["GET", "POST"])
@app.route("/prescricoes", methods=["GET", "POST"])
def prescriptions():
    if request.method == "GET":
        prescriptions = get_prescriptions()
        for p in prescriptions:
            p["items"] = get_prescription_items(p["id"])
        return jsonify(prescriptions)

    if request.headers.get(DEMO_MODE_HEADER) == "1" and not DEMO_MODE:
        return jsonify({"error": "Esta API está em modo operacional."}), 409

    data = request.get_json() or {}
    doctor = str(data.get("doctor", "")).strip()
    sector = str(data.get("sector", "")).strip()
    medicine_ids = data.get("medicine_ids") or []
    patient_name = str(data.get("patient_name", "Paciente simulado")).strip()
    patient_record = str(data.get("patient_record", "")).strip()
    bed = str(data.get("bed", "")).strip()
    programmed_time = str(data.get("programmed_time", "")).strip()

    if not doctor or not sector or not medicine_ids:
        return jsonify({"error": "Campos obrigatorios: medico, clínica e ao menos um medicamento"}), 400
    if not programmed_time:
        programmed_time = datetime.now().strftime("%H:%M")
    else:
        try:
            programmed_time = datetime.strptime(programmed_time, "%H:%M").strftime("%H:%M")
        except ValueError:
            return jsonify({"error": "O campo horario deve estar no formato HH:MM (ex.: 14:30)"}), 400

    prescription_id = create_prescription(
        doctor=doctor,
        sector=sector,
        medicine_ids=medicine_ids,
        date_stamp=str(data.get("date_stamp") or date.today().isoformat()),
        time_stamp=datetime.now().strftime("%H:%M"),
        programmed_time=programmed_time,
        patient_name=patient_name,
        patient_record=patient_record,
        bed=bed,
        item_details=data.get("items", []),
        recurrence_interval_hours=data.get("recurrence_interval_hours"),
        recurrence_group=data.get("recurrence_group"),
    )
    return jsonify({"message": "Prescricao simulada enviada com sucesso", "id": prescription_id}), 201


def main():
    app.run(host="127.0.0.1", port=5000, debug=True)
