from datetime import datetime

from golgibot.dados.conexao import get_connection
from golgibot.dados.esquema import create_tables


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
