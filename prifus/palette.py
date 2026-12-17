"""Couleurs du thème Brâkmar et variantes communes à toute l’interface."""
import colorsys

WINE = "#943C4A"
SUNKEN = "#1E1D1E"
BACKGROUND = "#292829"
GOLD = "#FFD294"

TEXT = "#FFFFFF"
POSITIVE = "#a9d57d"
NEGATIVE = "#f48e85"


def channels(color):
    return bytes.fromhex(color[1:])


def scale(color, factor):
    return "#" + bytes(min(255, round(c * factor)) for c in channels(color)).hex()


def hsl(color, saturation, lightness):
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in channels(color)))
    rgb = colorsys.hls_to_rgb(h, min(1, l * lightness), min(1, s * saturation))
    return "#" + bytes(round(c * 255) for c in rgb).hex()


SURFACE = scale(BACKGROUND, .9)
# Per-channel ratios from Brâkmar's accent to its primary button (#B78645).
PRIMARY = "#" + bytes(round(c * ratio) for c, ratio in zip(
    channels(GOLD), (183 / 255, 134 / 210, 69 / 148)
)).hex()

DIM = MUTED = scale(BACKGROUND, 4)
BORDER = CONTROL = hsl(BACKGROUND, 1.25, 1.75)
RAISED = TABLE_ROW = hsl(BACKGROUND, 1.5, 1.25)
ROW_HOVER = scale(TABLE_ROW, 1.4)
CHECK_FOCUS = scale(DIM, 1.4)
FOCUS = scale(BORDER, 1.4)
HEADER_EDGE = hsl(WINE, .7, .6)
