"""Palettes de Prifus, dans lâ€™ordre du sÃ©lecteur de Dofus."""
import colorsys

DEFAULT_THEME = "Brakmar"
# Bandeau, creux, fond de rÃ©fÃ©rence, accent, bouton principal.
THEMES = {
    "Standard":      ("#6B6B94", "#262931", "#393C58", "#EFFF4F", "#88a301"),
    "Bonta":         ("#60759C", "#262931", "#3C3E44", "#FFD294", "#a77a46"),
    "Brakmar":       ("#943C4A", "#1E1D1E", "#292829", "#FFD294", "#a37641"),
    "Tribute":       ("#707170", "#262931", "#393C34", "#C8EE6E", "#7da427"),
    "Gold and Steel": ("#947658", "#262931", "#343334", "#FFD294", "#9e6d3c"),
    "Belladone":     ("#816B89", "#262931", "#393342", "#DEEE6E", "#92a22a"),
    "Unicorn":       ("#8F5A86", "#262931", "#393434", "#FFACEC", "#ad5da7"),
    "Emerald Mine":  ("#588284", "#262931", "#262D39", "#97F8D6", "#2a9279"),
    "Sufokia":       ("#4D8A86", "#262931", "#3C3E44", "#FFF294", "#ad8e3d"),
    "Pandala":       ("#819B58", "#262931", "#343334", "#FFF294", "#7aa127"),
    "Wabbit":        ("#E17D47", "#262931", "#3C3834", "#C8EE6E", "#7ca327"),
}


# Couleurs opaques relevées sur les captures Zaapi et Voyageur.
# Fond, ligne, champ, bouton secondaire, bord du bandeau, onglets haut/bas,
# fond de fiche, halo, bandeau de fiche, texte secondaire.
PANEL_COLORS = {
    "Standard":       ("#212437", "#2a2d4c", "#121421", "#39394d", "#414159", "#26283d", "#353954", "#1c1f32", "#536657", "#525371", "#adb0c4"),
    "Bonta":          ("#303136", "#434b56", "#1c1d21", "#484f57", "#394d70", "#323338", "#3b3c41", "#292c33", "#506e88", "#5f6571", "#b8bcc5"),
    "Brakmar":        ("#252523", "#383637", "#151515", "#3e3d3b", "#512c32", "#232321", "#282828", "#202020", "#865e4b", "#555150", "#ada9a9"),
    "Tribute":        ("#282921", "#383b30", "#171813", "#43443e", "#43463d", "#2b2c26", "#383933", "#23261f", "#69763f", "#585b50", "#b4b6a9"),
    "Gold and Steel": ("#282725", "#3c3731", "#161616", "#504d48", "#4d3126", "#2a2a28", "#343432", "#222222", "#796c38", "#6f6860", "#b8b2aa"),
    "Belladone":      ("#2b2531", "#433e54", "#18151e", "#453f4b", "#4a4152", "#2e2834", "#37313d", "#27212f", "#755e80", "#62566e", "#beb3c6"),
    "Unicorn":        ("#2d2825", "#4a4049", "#181715", "#51464e", "#4e394c", "#2f2a27", "#383433", "#272322", "#885964", "#63565f", "#c3b4ba"),
    "Emerald Mine":   ("#262c2a", "#2a3531", "#151918", "#454b4b", "#3a4e4d", "#24292c", "#272e34", "#212727", "#537e70", "#546464", "#aebbb9"),
    "Sufokia":        ("#2a2d36", "#434b56", "#1c1d21", "#484f57", "#374d58", "#323338", "#3b3c41", "#292c33", "#496e79", "#5f6571", "#b8bcc5"),
    "Pandala":        ("#282725", "#3c3731", "#171614", "#504d48", "#31461d", "#292826", "#343434", "#222222", "#738044", "#6f6860", "#b8b2aa"),
    "Wabbit":         ("#2b2821", "#383b30", "#181713", "#4a473e", "#8d321f", "#2b2a25", "#383934", "#24231f", "#666738", "#5b574c", "#bbb6a9"),
}


# Remplissage et ombre de l'engrenage sur les fiches Voyageur.
GEAR_COLORS = {
    "Standard":       ("#a3a0cb", "#3e3e5d"),
    "Bonta":          ("#b1bccb", "#454d58"),
    "Brakmar":        ("#9d9998", "#403b3a"),
    "Tribute":        ("#a6aa9c", "#41443b"),
    "Gold and Steel": ("#dbccc0", "#554e47"),
    "Belladone":      ("#baa4cc", "#4c3e59"),
    "Unicorn":        ("#b8a3b5", "#4a3e48"),
    "Emerald Mine":   ("#a3bec0", "#3d4c4d"),
    "Sufokia":        ("#b0bdcd", "#434c58"),
    "Pandala":        ("#dad0c5", "#544c45"),
    "Wabbit":         ("#aca394", "#464238"),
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
        state: (scale(color, .90), color, scale(color, .89),
                blend(color, "#ffffff", .25 if primary else .21))
        for state, color in states.items()
    }


class Palette:
    def __init__(self):
        self.use(DEFAULT_THEME)

    def use(self, name):
        self.name = name if name in THEMES else DEFAULT_THEME
        self.WINE, _, self.BACKGROUND, self.GOLD, self.PRIMARY = THEMES[self.name]
        self.TEXT = "#FFFFFF"
        self.POSITIVE = "#a9d57d"
        self.NEGATIVE = "#f48e85"

        (self.SURFACE, self.TABLE_ROW, self.SUNKEN, self.CONTROL, self.HEADER_EDGE,
         self.TAB_BACKGROUND, self.TAB_BOTTOM, self.ITEM_BASE, self.ITEM_LIGHT,
         self.ITEM_HEADER, self.MUTED) = PANEL_COLORS[self.name]
        self.STAR = scale(self.TABLE_ROW, .65)
        self.GEAR, self.GEAR_SHADOW = GEAR_COLORS[self.name]
        self.WINDOW_ICON = blend(self.HEADER_EDGE, self.TEXT, .48)
        self.RAISED = self.TABLE_ROW
        self.DIM = self.MUTED
        self.BORDER = blend(self.SURFACE, self.MUTED, .24)
        self.ROW_HOVER = scale(self.TABLE_ROW, 1.4)
        self.CHECK_FOCUS = scale(self.DIM, 1.4)
        self.FOCUS = scale(self.BORDER, 1.6)
        self.HEADER_STOPS = tuple(
            (position, blend(self.HEADER_EDGE, self.WINE, weight))
            for position, weight in ((0, 0), (.1, .09), (.25, .46), (.4, .79), (.5, 1))
        )
        self.HEADER_TOP = ((0, blend(self.HEADER_EDGE, self.TEXT, .17)), (.5, blend(self.WINE, self.TEXT, .2)))
        self.HEADER_BOTTOM = ((0, blend(self.HEADER_EDGE, self.WINE, .65)), (.5, scale(self.WINE, 1.12)))

        self.PRIMARY_BUTTON_COLORS = button_colors(self.PRIMARY, primary=True)
        self.GRAY_BUTTON_COLORS = button_colors(self.CONTROL)

        self.TAB_TEXT = {"active": self.GOLD, "inactive": self.MUTED, "hover": self.TEXT}
        self.TAB_INACTIVE_EDGE = blend(self.TAB_BOTTOM, self.MUTED, .64)
        self.TAB_UNDERLINES = {
            "active": (self.GOLD, blend(self.TAB_BOTTOM, self.GOLD, .24)),
            "inactive": (blend(self.TAB_BOTTOM, self.MUTED, .50),) * 2,
            "hover": (self.TEXT, self.TEXT),
        }
        self.TAB_GLOWS = {
            "active": (.10, .18, channels(self.GOLD)),
            "hover": (.10, .16, (255, 255, 255)),
        }


colors = Palette()
