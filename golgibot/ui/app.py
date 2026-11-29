import tkinter as tk

from golgibot.dados.demonstracao import seed_demo_data
from golgibot.dados.esquema import create_tables
from golgibot.ui.tema import apply_theme
from golgibot.ui.usuarios import mostrar_login

APP_TITLE = "Golgi - Protótipo de Dispensação HU-USP"


def main():
    create_tables()
    seed_demo_data()
    root = tk.Tk()
    root.title(APP_TITLE)
    root.geometry("1360x820")
    root.minsize(1180, 720)
    apply_theme(root)
    mostrar_login(root)
    root.mainloop()
