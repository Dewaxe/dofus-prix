"""Palettes de Prifus, dans l’ordre du sélecteur de Dofus."""
import colorsys

DEFAULT_THEME = "Brakmar"
# Bandeau, creux, fond de référence, accent.
THEMES = {
    "Standard":      ("#6B6B94", "#262931", "#393C58", "#EFFF4F"),
    "Bonta":         ("#60759C", "#262931", "#3C3E44", "#FFD294"),
    "Brakmar":       ("#943C4A", "#1E1D1E", "#292829", "#FFD294"),
    "Tribute":       ("#707170", "#262931", "#393C34", "#C8EE6E"),
    "Gold and Steel": ("#947658", "#262931", "#343334", "#FFD294"),
    "Belladone":     ("#816B89", "#262931", "#393342", "#DEEE6E"),
    "Unicorn":       ("#8F5A86", "#262931", "#393434", "#FFACEC"),
    "Emerald Mine":  ("#588284", "#262931", "#262D39", "#97F8D6"),
    "Sufokia":       ("#4D8A86", "#262931", "#3C3E44", "#FFF294"),
    "Pandala":       ("#819B58", "#262931", "#343334", "#FFF294"),
    "Wabbit":        ("#E17D47", "#262931", "#3C3834", "#C8EE6E"),
}


def channels(color):
    return bytes.fromhex(color[1:])


def scale(color, factor):
    return "#" + bytes(min(255, round(c * factor)) for c in channels(color)).hex()


def hsl(color, saturation, lightness):
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in channels(color)))
    rgb = colorsys.hls_to_rgb(h, min(1, l * lightness), min(1, s * saturation))
    return "#" + bytes(round(c * 255) for c in rgb).hex()


def blend(start, end, ratio):
    first = bytes.fromhex(start[1:])
    last = bytes.fromhex(end[1:])
    return "#" + bytes(round(a + (b - a) * ratio) for a, b in zip(first, last)).hex()


def button_colors(base, *, primary=False):
    states = {
        "normal": base, "hover": scale(base, 1.2),
        "pressed": scale(base, 1.4), "disabled": hsl(base, .7, .7),
    }
    return {
        state: (scale(color, 1.06), color, scale(color, .88),
                scale(color, .65 if primary else 1.4))
        for state, color in states.items()
    }


class Palette:
    def __init__(self):
        self.use(DEFAULT_THEME)

    def use(self, name):
        self.name = name if name in THEMES else DEFAULT_THEME
        self.WINE, self.SUNKEN, self.BACKGROUND, self.GOLD = THEMES[self.name]
        self.TEXT = "#FFFFFF"
        self.POSITIVE = "#a9d57d"
        self.NEGATIVE = "#f48e85"

        self.SURFACE = scale(self.BACKGROUND, .9)
        # Per-channel ratios from Brâkmar's accent to its primary button (#B78645).
        self.PRIMARY = "#" + bytes(round(c * ratio) for c, ratio in zip(
            channels(self.GOLD), (183 / 255, 134 / 210, 69 / 148)
        )).hex()

        self.DIM = self.MUTED = scale(self.BACKGROUND, 4)
        self.BORDER = self.CONTROL = hsl(self.BACKGROUND, 1.25, 1.75)
        self.RAISED = self.TABLE_ROW = hsl(self.BACKGROUND, 1.5, 1.25)
        self.ROW_HOVER = scale(self.TABLE_ROW, 1.4)
        self.CHECK_FOCUS = scale(self.DIM, 1.4)
        self.FOCUS = scale(self.BORDER, 1.4)
        self.HEADER_EDGE = hsl(self.WINE, .7, .6)
        self.HEADER_STOPS = tuple(
            (position, blend(self.HEADER_EDGE, self.WINE, weight))
            for position, weight in ((0, 0), (.1, .09), (.25, .46), (.4, .79), (.5, 1))
        )
        self.HEADER_TOP = ((0, blend(self.HEADER_EDGE, self.TEXT, .17)), (.5, blend(self.WINE, self.TEXT, .2)))
        self.HEADER_BOTTOM = ((0, blend(self.HEADER_EDGE, self.WINE, .65)), (.5, scale(self.WINE, 1.12)))

        self.PRIMARY_BUTTON_COLORS = button_colors(self.PRIMARY, primary=True)
        self.GRAY_BUTTON_COLORS = button_colors(self.CONTROL)

        self.TAB_BACKGROUND = self.SURFACE
        self.TAB_TEXT = {"active": self.GOLD, "inactive": self.MUTED, "hover": self.TEXT}
        self.TAB_UNDERLINES = {
            "active": (self.GOLD, blend(self.SURFACE, self.GOLD, .32)),
            "inactive": (self.TAB_TEXT["inactive"],) * 2,
            "hover": (self.TEXT, self.TEXT),
        }
        self.TAB_GLOWS = {
            "active": (.13, .22, channels(self.GOLD)),
            "hover": (.10, .16, (255, 255, 255)),
        }


colors = Palette()
