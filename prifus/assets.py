import ctypes
import struct
import sys
import tkinter as tk
import zlib
from functools import cache
from pathlib import Path

from .palette import CHECK_FOCUS, DIM, GOLD, MUTED, SUNKEN, TEXT, channels, hsl, scale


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


def tinted_icon(root, source, color, *, interior=None):
    # Recover alpha from two composites so the original antialiasing is preserved.
    width, height = source.width(), source.height()
    layers = []
    for background in (TEXT, scale(SUNKEN, 0)):
        layer = tk.PhotoImage(master=root, width=width, height=height)
        layer.put(background, to=(0, 0, width, height))
        root.tk.call(layer, "copy", source, "-compositingrule", "overlay")
        layers.append(layer)
    light, dark = layers
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            pixel = channels(color)
            if interior:
                # Remap only the light fill, including its blend with the dark outline.
                edge, fill = interior
                original = source.get(x, y)
                weight = max(0, min(1, (original[0] - edge) / (fill[0] - edge)))
                pixel = bytes(max(0, min(255, round(c + weight * (new - old))))
                              for c, new, old in zip(original, pixel, fill))
            rows.extend(pixel)
            rows.append(255 - light.get(x, y)[0] + dark.get(x, y)[0])
    return rgba_image(root, width, height, rows)


def load_icons(root):
    icons = {
        name: tk.PhotoImage(master=root, file=ASSETS / "icons" / f"{name}.png")
        for name in (
            "recette", "craft", "kamas", "kamas-compact", "parametres", "lecture",
            "reduire", "agrandir", "restaurer", "fermer", "recherche", "prifus",
        )
    }
    # Original PNG outline red level and interior RGB.
    for name, interior in (
        ("recette", (61, (158, 152, 152))),
        ("craft", (40, (157, 150, 151))),
        ("parametres", (44, (188, 188, 188))),
    ):
        icons[name] = tinted_icon(root, icons[name], DIM, interior=interior)
    icons["recherche"] = tinted_icon(root, icons["recherche"], MUTED)
    for name in ("reduire", "agrandir", "restaurer", "fermer"):
        icons[name] = tinted_icon(root, icons[name], TEXT)
    return icons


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


def favorite_stars(master, size=22):
    # Round the five tips by expanding the inset polygon with a circular brush.
    # Work in the same coordinates for both the catalogue and the item heading.
    points = [(11, 3), (13.3, 8), (18.5, 8), (14.6, 12), (15.5, 17),
              (11, 14.6), (6.5, 17), (7.4, 12), (3.5, 8), (8.7, 8)]
    edges = list(zip(points, points[1:] + points[:1]))
    zoom = size * 4 / 22

    def coverage(x, y):
        inside = False
        distance = 1000
        for (a, b), (c, d) in edges:
            if (b > y) != (d > y) and x < a + (y - b) * (c - a) / (d - b):
                inside = not inside
            dx, dy = c - a, d - b
            t = max(0, min(1, ((x - a) * dx + (y - b) * dy) / (dx * dx + dy * dy)))
            distance = min(distance, (x - a - t * dx)**2 + (y - b - t * dy)**2)
        return 2 if inside or distance <= 1.65**2 else 1 if distance <= 2.5**2 else 0

    # Mirror the left half and extend only the outline downwards for the shadow.
    width = size * 4
    mask = []
    for y in range(width):
        half = [coverage((x + .5) / zoom, (y + .5) / zoom) for x in range(width // 2)]
        mask.append(half + half[::-1])

    pixels = []
    for y in range(0, width, 4):
        for x in range(0, width, 4):
            face = shadow = 0
            for j in range(y, y + 4):
                for i in range(x, x + 4):
                    if mask[j][i] == 2:
                        face += 1
                    elif mask[j][i] or mask[max(0, j - round(2 * zoom))][i]:
                        shadow += 1
            pixels.append((face, shadow))

    def render(color, opacity):
        rows = bytearray()
        for index, (face, shadow) in enumerate(pixels):
            if index % size == 0:
                rows.append(0)
            alpha = face + shadow * opacity
            rows.extend(round(channel * face / alpha) if alpha else 0 for channel in color)
            rows.append(round(255 * alpha / 16))
        return rgba_image(master, size, size, rows)

    return (render(channels(SUNKEN), .12), render(channels(scale(SUNKEN, 1.2)), .18),
            render(channels(GOLD), .35))


def checkbox_images(master):
    # Recover the tick coverage from the original artwork, independently of its tint.
    source = tk.PhotoImage(master=master, file=ASSETS / "icons" / "case-cochee.png")
    low, high = source.get(2, 9)[0], source.get(4, 9)[0]
    mask = [(source.get(x, y)[0] - low) / (high - low)
            for y in range(3, 15) for x in range(3, 15)]

    def render(edge, tick, checked):
        image = rounded_image(master, 18, 18, 4, edge)
        image.put(SUNKEN, to=(2, 2, 16, 16))
        if checked:
            colors = [blend(SUNKEN, tick, max(0, min(1, alpha))) for alpha in mask]
            image.put([colors[i:i + 12] for i in range(0, len(colors), 12)], to=(3, 3))
        return image

    return tuple(render(edge, tick, checked)
                 for edge, tick in ((DIM, GOLD), (scale(DIM, .7), hsl(GOLD, .7, .7)), (CHECK_FOCUS, GOLD))
                 for checked in (False, True))
