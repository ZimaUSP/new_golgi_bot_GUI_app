import csv
from collections import Counter
from datetime import datetime

from golgibot.dados.dispensacoes import list_active_dispensations_for_prescription
from golgibot.dados.eventos import get_events
from golgibot.dados.prescricoes import get_prescription_by_id, get_prescription_items, shift_label
from golgibot.dados.usabilidade import list_usability_test_results


def export_hu_receipt_pdf(filepath, prescription_id):
    from golgibot.recibo_hu import ReciboHU

    prescricao = get_prescription_by_id(prescription_id)
    if not prescricao:
        raise ValueError("Prescrição não encontrada.")

    baixas = list_active_dispensations_for_prescription(prescription_id)
    quantidades = Counter(baixa["prescription_item_id"] for baixa in baixas)
    if not quantidades:
        raise ValueError("O recibo HU requer ao menos uma unidade dispensada nesta prescrição.")

    itens = [
        {
            "item": f"{item['name']} {item.get('concentration') or ''}".strip(),
            "paciente": prescricao.get("patient_name") or "",
            "unidade": prescricao.get("sector") or "",
            "produto": item.get("pharmaceutical_form") or "",
            "qtd": quantidades[item["id"]],
        }
        for item in get_prescription_items(prescription_id)
        if item["id"] in quantidades
    ]
    operadores = sorted({str(baixa["nusp"]) for baixa in baixas if baixa.get("nusp")})
    dados = {
        "num_baixa": str(prescription_id),
        "solicitante": prescricao.get("doctor") or "Não informado",
        "operador": ", ".join(operadores),
        "tipo_baixa": prescricao.get("sector") or "Dispensação",
        "itens": itens,
    }
    return ReciboHU(dados).gerar_pdf(filepath)


def export_dispensation_report_pdf(filepath, prescription_id, current_user):
    presc = get_prescription_by_id(prescription_id)
    items = get_prescription_items(prescription_id)
    disp = list_active_dispensations_for_prescription(prescription_id)
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.units import cm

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
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.units import cm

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
