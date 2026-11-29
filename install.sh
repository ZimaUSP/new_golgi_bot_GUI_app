#!/usr/bin/env bash
set -Eeuo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
project_dir="$(pwd -P)"
applications_dir="${XDG_DATA_HOME:-$HOME/.local/share}/applications"

sudo apt update
sudo apt install -y python3 python3-venv python3-tk
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt

.venv/bin/python - <<'PY'
from golgibot.dados.configuracao import migrate_legacy_port
from golgibot.dados.demonstracao import seed_demo_data
from golgibot.dados.esquema import create_tables

create_tables()
seed_demo_data()
migrate_legacy_port()
PY

mkdir -p -- "$applications_dir"
.venv/bin/python - "$project_dir" "$applications_dir/GolgiBotGUI.desktop" <<'PY'
from pathlib import Path
import sys


def exec_argument(value):
    # Escape the Exec argument before escaping the desktop entry value.
    value = value.replace("\\", "\\\\")
    for char in ('"', "`", "$"):
        value = value.replace(char, "\\" + char)
    return '"' + value.replace("%", "%%").replace("\\", "\\\\") + '"'


project = Path(sys.argv[1])
desktop_file = Path(sys.argv[2])
python = exec_argument(str(project / ".venv/bin/python"))
main = exec_argument(str(project / "main.py"))
desktop_file.write_text(
    "[Desktop Entry]\n"
    "Type=Application\n"
    "Name=GolgiBot\n"
    f"Exec={python} {main}\n"
    "Terminal=false\n",
    encoding="utf-8",
)
PY
