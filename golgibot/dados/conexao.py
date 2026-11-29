import sqlite3
from pathlib import Path

DATABASE_NAME = Path(__file__).resolve().parents[2] / "golgibot.db"


def get_connection():
    conn = sqlite3.connect(DATABASE_NAME)
    conn.row_factory = sqlite3.Row
    return conn
