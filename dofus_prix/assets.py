import ctypes
import sys
import tkinter as tk
from functools import cache
from pathlib import Path


ASSETS = Path(__file__).with_name("assets")


@cache
def register_fonts():
    if sys.platform != "win32":
        return
    add_font = ctypes.windll.gdi32.AddFontResourceExW
    add_font.argtypes = (ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p)
    for path in sorted((ASSETS / "fonts").glob("*.ttf")):
        add_font(str(path.resolve()), 0x10, None)  # FR_PRIVATE


def load_icons(root):
    return {
        name: tk.PhotoImage(master=root, file=ASSETS / "icons" / f"{name}.png")
        for name in ("recette", "craft", "kamas", "kamas-compact", "parametres", "lecture")
    }


def round_icon(image, radius=4):
    width, height = image.width(), image.height()
    radius = min(radius, width // 2, height // 2)
    for y in range(radius):
        for x in range(radius):
            if (radius - x - .5) ** 2 + (radius - y - .5) ** 2 > radius ** 2:
                for column, row in ((x, y), (width - 1 - x, y), (x, height - 1 - y), (width - 1 - x, height - 1 - y)):
                    image.transparency_set(column, row, True)
    return image
