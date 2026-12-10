import os
import re
from datetime import datetime

from golgibot.dados.conexao import get_connection
from golgibot.dados.estoque import make_position_label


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


def stock_grid_positions():
    """Posições da grade configurada e pontos adicionais com calibração registrada."""
    def dimension(key, default):
        try:
            value = int(get_setting(key, default))
            return value if value > 0 else default
        except (TypeError, ValueError):
            return default

    # Instalações antigas só têm coordenadas para algumas posições.
    rows = dimension("stock_grid_rows", 10)
    columns = dimension("stock_grid_columns", 20)
    positions = {(row, col) for row in range(1, rows + 1) for col in range(1, columns + 1)}
    for coordinate in list_coordinates():
        label = coordinate["position_label"]
        if isinstance(label, str) and re.fullmatch(r"[0-9]+-[A-Za-z]+", label):
            row, col = _label_to_row_col(label)
            if row > 0 and label == make_position_label(row, col):
                positions.add((row, col))
    return positions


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
