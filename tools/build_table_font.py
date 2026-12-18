"""Rebuild the bundled table face with FontTools (build time only)."""
from pathlib import Path

from fontTools.ttLib import TTFont


def build():
    fonts = Path(__file__).resolve().parents[1] / "prifus" / "assets" / "fonts"
    font = TTFont(fonts / "Montserrat-SemiBold.ttf", recalcTimestamp=False)
    # Keep a 16 px Tk request. Changing the em scales outlines, bearings and
    # advances together. Discard grid fitting for the original pixel sizes.
    head = font["head"]
    head.unitsPerEm = round(head.unitsPerEm * 16 / 15)
    for glyph in font["glyf"].glyphs.values():
        glyph.removeHinting()
    for tag in ("fpgm", "prep", "cvt ", "hdmx", "VDMX", "LTSH", "DSIG"):
        if tag in font:
            del font[tag]

    family = "PrifusTable"
    full = family + "-Regular"
    names = {1: family, 2: "Regular", 3: full, 4: family, 6: full, 16: family, 17: "Regular"}
    for record in font["name"].names:
        if record.nameID in names:
            record.string = names[record.nameID].encode(record.getEncoding())
    font.save(fonts / "PrifusTable.ttf")


if __name__ == "__main__":
    build()
