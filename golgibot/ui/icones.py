from functools import lru_cache
from pathlib import Path

from customtkinter import CTkImage
from PIL import Image

from golgibot.ui.tema import COLORS, ICON_SIZE

_ICON_DIR = Path(__file__).resolve().parents[1] / "assets" / "icons"
_ICON_NAMES = (
    "archive", "barcode", "chart", "clipboard", "equipment", "logout", "medicine",
    "login-eye", "login-lock", "login-shield", "login-user",
    "overview", "refresh", "restock", "robot", "search", "users",
)


def load_icon(widget, name, *, size=ICON_SIZE, color=COLORS["text"]):
    """Retorna um ícone local tingido com uma cor do tema."""
    if name not in _ICON_NAMES:
        raise ValueError(f"Ícone desconhecido: {name!r}")
    if size <= 0:
        raise ValueError("O tamanho do ícone deve ser positivo.")
    root = widget
    while root.master is not None:
        root = root.master
    # CTkImage mantém PhotoImages válidas apenas no interpretador que as criou.
    if not hasattr(root, "_golgibot_icons"):
        root._golgibot_icons = lru_cache(maxsize=48)(_color_icon)
    return root._golgibot_icons(name, size, color)


@lru_cache(maxsize=len(_ICON_NAMES))
def _icon_mask(name):
    with Image.open(_ICON_DIR / f"{name}.png") as source:
        return source.getchannel("A")


def _color_icon(name, size, color):
    mask = _icon_mask(name)
    image = Image.new("RGBA", mask.size, color)
    image.putalpha(mask)
    return CTkImage(light_image=image, dark_image=image, size=(size, size))
