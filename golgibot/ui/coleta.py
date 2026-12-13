"""Janela de espera enquanto o controlador coleta os medicamentos."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import customtkinter as ctk
from PIL import Image, ImageSequence

from golgibot.ui.tema import COLORS, SPACING, configure_window, ctk_font, wrap_label


_ANIMATION = Path(__file__).resolve().parents[1] / "assets" / "golgi-coleta.gif"


def aguardar_coleta(root, coletar, items):
    """Mantém a transição da sessão em curso até a coleta responder."""
    dialog = ctk.CTkToplevel(root)
    dialog.title("Coleta em andamento")
    dialog.transient(root)
    dialog.protocol("WM_DELETE_WINDOW", lambda: None)
    configure_window(dialog, preferred=(420, 365), minimum=(280, 310))

    heading = ctk.CTkLabel(dialog, text="Coletando medicamentos…", font=ctk_font(dialog, "section_title"))
    heading.pack(fill="x", padx=SPACING["md"], pady=(SPACING["md"], SPACING["xs"]))
    wrap_label(heading)
    art = ctk.CTkLabel(dialog, text="", height=1)
    art.pack(pady=SPACING["sm"])
    caption = ctk.CTkLabel(dialog, text="Aguarde a resposta do equipamento para continuar.",
                           text_color=COLORS["text_secondary"], justify="center")
    caption.pack(fill="x", padx=SPACING["md"], pady=(0, SPACING["sm"]))
    wrap_label(caption)

    frames = []
    try:
        with Image.open(_ANIMATION) as gif:
            for frame in ImageSequence.Iterator(gif):
                image = ctk.CTkImage(light_image=frame.convert("RGBA"), size=frame.size)
                frames.append((image, frame.info.get("duration", 110)))
    except OSError:
        # A coleta continua com a mensagem de espera se o recurso gráfico estiver indisponível.
        frames.clear()
    if frames:
        art.configure(image=frames[0][0])

    def grab(event=None):
        if event is None or event.widget is dialog:
            dialog.grab_set()
            dialog.focus_set()

    dialog.bind("<Map>", grab, add="+")
    if dialog.winfo_viewable():
        grab()

    timer = None
    finished = False

    def cleanup(event):
        if event.widget is dialog and timer is not None:
            dialog.after_cancel(timer)

    dialog.bind("<Destroy>", cleanup, add="+")
    # Tk fica na thread principal; só o trabalho de coleta roda em segundo plano.
    with ThreadPoolExecutor(max_workers=1) as executor:
        result = executor.submit(coletar, items)

        def tick(index):
            nonlocal timer, finished
            timer = None
            if result.done():
                finished = True
                dialog.destroy()
                return
            delay = 110
            if frames:
                image, delay = frames[index % len(frames)]
                art.configure(image=image)
            timer = dialog.after(delay, tick, index + 1)

        timer = dialog.after(110, tick, 1)
        dialog.wait_window()
    if finished:
        return result.result()
