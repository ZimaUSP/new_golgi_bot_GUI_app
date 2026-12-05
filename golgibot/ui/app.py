import tkinter as tk

from golgibot.dados.demonstracao import seed_demo_data
from golgibot.dados.esquema import create_tables
from golgibot.ui.componentes import bind_page_scroll
from golgibot.ui.tema import apply_theme
from golgibot.ui.usuarios import mostrar_login

APP_TITLE = "Golgi - Protótipo de Dispensação HU-USP"


def main():
    create_tables()
    seed_demo_data()
    root = tk.Tk()
    root.title(APP_TITLE)
    width = min(1360, root.winfo_screenwidth() - 32)
    height = min(820, root.winfo_screenheight() - 80)
    root.geometry(f"{width}x{height}")
    root.minsize(min(480, width), min(320, height))
    apply_theme(root)
    bind_page_scroll(root)
    mostrar_login(root)
    root.mainloop()
