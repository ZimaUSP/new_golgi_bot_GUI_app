from golgibot.dados.conexao import get_connection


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
