from golgibot.dados.demonstracao import seed_demo_data
from golgibot.dados.esquema import create_tables
from golgibot.ui.componentes import bind_page_scroll
from golgibot.ui.navegacao import close_window
from golgibot.ui.tema import configure_window, create_window
from golgibot.ui.usuarios import mostrar_login

APP_TITLE = "Golgi - Protótipo de Dispensação HU-USP"


def main():
    create_tables()
    seed_demo_data()
    root = create_window()
    root.title(APP_TITLE)
    configure_window(root, preferred=(1360, 820), minimum=(480, 320))
    bind_page_scroll(root)
    root.protocol("WM_DELETE_WINDOW", lambda: close_window(root))
    mostrar_login(root)
    root.mainloop()
