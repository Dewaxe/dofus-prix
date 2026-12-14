import ctypes
import struct
import sys
import tkinter as tk
import zlib
from functools import cache
from pathlib import Path


ASSETS = Path(__file__).with_name("assets")
APP_ICON = ASSETS / "icons" / "prifus.ico"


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
        for name in (
            "recette", "craft", "kamas", "kamas-compact", "parametres", "lecture",
            "reduire", "agrandir", "restaurer", "fermer", "recherche", "prifus",
        )
    }


def blend(start, end, ratio):
    first = bytes.fromhex(start[1:])
    last = bytes.fromhex(end[1:])
    return "#" + bytes(round(a + (b - a) * ratio) for a, b in zip(first, last)).hex()


@cache
def corner_coverages(radius):
    # Sample sixteen points per pixel to preserve partial coverage along the arc.
    offsets = (.125, .375, .625, .875)
    return tuple(
        tuple(
            round(255 * sum(
                (radius - x - dx) ** 2 + (radius - y - dy) ** 2 <= radius ** 2
                for dy in offsets for dx in offsets
            ) / 16)
            for x in range(radius)
        )
        for y in range(radius)
    )


def rgba_image(master, width, height, rows):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")
    return tk.PhotoImage(master=master, data=data, format="png")


def rounded_image(master, width, height, radius, fill, *, bottom=None, cutout=False):
    radius = min(radius, width // 2, height // 2)
    corners = corner_coverages(radius)
    rows = bytearray()
    for y in range(height):
        color = blend(fill, bottom, y / max(1, height - 1)) if bottom else fill
        rgb = bytes.fromhex(color[1:])
        distance = min(y, height - 1 - y)
        side = corners[distance] if distance < radius else ()
        if cutout:
            side = tuple(255 - opacity for opacity in side)
        rows.append(0)  # PNG filter: none
        rows.extend(b"".join(rgb + bytes((opacity,)) for opacity in side))
        rows.extend((rgb + (b"\x00" if cutout else b"\xff")) * (width - 2 * len(side)))
        rows.extend(b"".join(rgb + bytes((opacity,)) for opacity in reversed(side)))

    return rgba_image(master, width, height, rows)


def round_icon(image, radius=4):
    width, height = image.width(), image.height()
    radius = min(radius, width // 2, height // 2)
    for y in range(radius):
        for x in range(radius):
            if (radius - x - .5) ** 2 + (radius - y - .5) ** 2 > radius ** 2:
                for column, row in ((x, y), (width - 1 - x, y), (x, height - 1 - y), (width - 1 - x, height - 1 - y)):
                    image.transparency_set(column, row, True)
    return image
