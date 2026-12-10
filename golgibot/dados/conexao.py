import os
import sqlite3
from pathlib import Path

OPERATIONAL_DATABASE = Path(__file__).resolve().parents[2] / "golgibot.db"
DEMO_MODE = os.environ.get("GOLGI_DEMO") == "1"
DEMO_MODE_HEADER = "X-Golgi-Demo"
DATABASE_NAME = OPERATIONAL_DATABASE.with_name("golgibot-demo.db") if DEMO_MODE else OPERATIONAL_DATABASE


def require_demo_mode():
    if not DEMO_MODE:
        raise RuntimeError("Ative GOLGI_DEMO=1 para usar dados de demonstração.")


def get_connection():
    if DEMO_MODE:
        database = Path(DATABASE_NAME)
        operational = OPERATIONAL_DATABASE
        if database.resolve() == operational.resolve() or (
            database.exists() and operational.exists() and database.samefile(operational)
        ):
            raise RuntimeError("O modo de demonstração requer um banco separado do banco operacional.")
    conn = sqlite3.connect(DATABASE_NAME)
    conn.row_factory = sqlite3.Row
    return conn
