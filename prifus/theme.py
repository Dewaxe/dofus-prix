import ctypes
import sys
import tkinter as tk
from ctypes import wintypes
from tkinter import font, ttk

from .assets import CAPTION_FONT, NOTE_FONT, PRICE_FONT, TABLE_FONT, checkbox_images, register_fonts, rounded_image
from .controls import DialogHeader
from .palette import colors, scale


def configure_stock_field(window, style):
    # Keep the image names registered with ttk when switching themes.
    # ttk tiles the centre of image elements. Cover a complete stock entry
    # with a single tile, even on a high-DPI screen.
    width, height = 128, 64
    faces = []
    for edge in (colors.BORDER, scale(colors.BORDER, 1.2), colors.FOCUS):
        face = rounded_image(window, width, height, 5, edge)
        inner = rounded_image(window, width - 2, height - 2, 4, colors.SUNKEN)
        window.tk.call(face, "copy", inner, "-to", 1, 1)
        faces.append(face)
    if "Stock.field" not in style.element_names():
        window.stock_faces = faces
        normal, hover, focus = faces
        style.element_create("Stock.field", "image", normal, ("focus", focus), ("active", hover),
                             width=14, height=14, border=5, sticky="nswe")
        style.layout("Stock.TEntry", [
            ("Stock.field", {"sticky": "nswe", "children": [
                ("Entry.padding", {"sticky": "nswe", "children": [
                    ("Entry.textarea", {"sticky": "nswe"}),
                ]}),
            ]}),
        ])
    else:
        for target, source in zip(window.stock_faces, faces):
            window.tk.call(target, "copy", source, "-compositingrule", "set")
    style.configure("Stock.TEntry", padding=(1, 0), background=colors.TABLE_ROW)
    style.map("Stock.TEntry", background=[("user1", colors.ROW_HOVER)])


def configure_theme(window):
    window.configure(background=colors.SURFACE)
    register_fonts()
    family = "Open Sans SemiBold"
    for name in ("TkDefaultFont", "TkTextFont"):
        face = font.nametofont(name, root=window)
        if face["family"] != family or face["size"] != 10:
            face.configure(family=family, size=10)
    style = ttk.Style(window)
    if style.theme_use() != "clam":
        style.theme_use("clam")
    style.configure(".", background=colors.SURFACE, foreground=colors.TEXT, font=(family, 10))
    style.configure("Surface.TFrame", background=colors.SURFACE)
    style.configure("Footer.TFrame", background=colors.BACKGROUND)
    style.configure("Footer.TLabel", font=("Montserrat Medium", -14), background=colors.BACKGROUND, foreground=colors.MUTED)
    style.configure("Footer.Small.TLabel", background=colors.BACKGROUND)
    style.configure("Inset.TFrame", background=colors.SUNKEN)
    style.configure("Raised.TFrame", background=colors.RAISED)
    style.configure("TSeparator", background=colors.BORDER)
    style.configure("Muted.TLabel", foreground=colors.MUTED)
    style.configure("Surface.TLabel", background=colors.SURFACE)
    style.configure("SurfaceMuted.TLabel", background=colors.SURFACE, foreground=colors.MUTED)
    style.configure("InsetMuted.TLabel", background=colors.SUNKEN, foreground=colors.MUTED)
    style.configure("Heading.TLabel", background=colors.ITEM_BASE, font=("Montserrat ExtraBold", -18))
    style.configure("Section.TLabel", background=colors.SURFACE, font=(family, 11))
    style.configure("EmptyHeading.TLabel", background=colors.SURFACE, font=(family, 15))
    style.configure("AmountLabel.TLabel", background=colors.RAISED, foreground=colors.MUTED, font=(family, 9))
    style.configure("Amount.TLabel", background=colors.RAISED, foreground=colors.TEXT, font=(family, 16))
    style.configure("Estimated.TLabel", background=colors.RAISED, foreground=colors.MUTED, font=(family, 15))
    style.configure("Savings.TLabel", background=colors.SURFACE, foreground=colors.TEXT, font=(family, 10))
    style.configure("Positive.TLabel", background=colors.SURFACE, foreground=colors.POSITIVE, font=(family, 10))
    style.configure("Negative.TLabel", background=colors.SURFACE, foreground=colors.NEGATIVE, font=(family, 10))
    style.configure("Incomplete.TLabel", background=colors.RAISED, foreground=colors.MUTED, font=(family, 14))
    style.configure("DetailAmount.TLabel", background=colors.SUNKEN, foreground=colors.MUTED, font=(family, 10))
    style.configure("MarketAmount.TLabel", background=colors.SUNKEN, foreground=colors.TEXT, font=(family, 11))
    style.configure("ItemPrice.TLabel", background=colors.SURFACE, foreground=colors.TEXT, font=(family, 12))
    style.configure("ItemAverage.TLabel", background=colors.SURFACE, foreground=colors.MUTED, font=(family, 10))
    style.configure("Small.TLabel", background=colors.SURFACE, foreground=colors.MUTED, font=(family, 9))
    style.configure("PriceCaption.TLabel", background=colors.SURFACE, foreground=colors.MUTED, font=CAPTION_FONT)
    style.configure("PriceNote.TLabel", background=colors.SURFACE, foreground=colors.MUTED, font=NOTE_FONT)
    for role, background, face in (("Item", colors.SURFACE, PRICE_FONT), ("Row", colors.TABLE_ROW, TABLE_FONT),
                                   ("Card", colors.RAISED, (family, 16))):
        style.configure(f"{role}Market.TLabel", background=background, foreground=colors.TEXT, font=face)
        style.configure(f"{role}Estimate.TLabel", background=background, foreground=colors.MUTED, font=face)
    style.configure("TableRow.TFrame", background=colors.TABLE_ROW)
    style.configure("TableRow.TLabel", background=colors.TABLE_ROW, font=TABLE_FONT)
    style.configure("TableSmall.TLabel", background=colors.TABLE_ROW, foreground=colors.MUTED, font=("Montserrat Medium", -14))
    for role in ("TableRow.TLabel", "TableSmall.TLabel", "TableRow.TFrame", "RowMarket.TLabel", "RowEstimate.TLabel"):
        style.map(role, background=[("user1", colors.ROW_HOVER)])
    style.configure("TableRow.TCheckbutton", background=colors.TABLE_ROW)
    style.map("TableRow.TCheckbutton", background=[("user1", colors.ROW_HOVER), ("active", colors.TABLE_ROW)])
    if "PrifusCheck.indicator" not in style.element_names():
        window.checkbox_images = checkbox_images(window)
        unchecked, checked, disabled, disabled_checked, focused, focused_checked = window.checkbox_images
        disabled_images = (("disabled", "selected", disabled_checked), ("disabled", disabled))
        style.element_create(
            "PrifusCheck.indicator", "image", unchecked, *disabled_images,
            ("focus", "selected", focused_checked), ("focus", focused), ("selected", checked),
        )
        style.element_create("PrifusPointerCheck.indicator", "image", unchecked, *disabled_images,
                             ("selected", checked))
    else:
        # Tk keeps the image names registered with the indicator elements.
        for target, source in zip(window.checkbox_images, checkbox_images(window)):
            window.tk.call(target, "copy", source, "-compositingrule", "set")
    for name, indicator in (("TableRow.TCheckbutton", "PrifusCheck.indicator"),
                            ("Pointer.TableRow.TCheckbutton", "PrifusPointerCheck.indicator")):
        style.layout(name, [
            ("Checkbutton.padding", {"sticky": "nswe", "children": [
                (indicator, {"side": "left", "sticky": ""}),
            ]}),
        ])

    for prefix in ("", "Pointer."):
        name = prefix + "Surface.TCheckbutton"
        style.layout(name, style.layout(prefix + "TableRow.TCheckbutton"))
        style.configure(name, background=colors.SURFACE)
        style.map(name, background=[("active", colors.SURFACE)])

    selection = "SystemHighlight" if sys.platform == "win32" else "#0078D7"
    style.configure(
        "TEntry", selectbackground=selection, selectforeground=colors.TEXT, background=colors.SUNKEN, fieldbackground=colors.SUNKEN, foreground=colors.TEXT, bordercolor=colors.BORDER,
        lightcolor=colors.SUNKEN, darkcolor=colors.SUNKEN, insertcolor=colors.TEXT, padding=(8, 5),
    )
    configure_stock_field(window, style)
    style.map("TEntry", bordercolor=[("focus", colors.FOCUS), ("active", scale(colors.BORDER, 1.2))])
    style.configure(
        "TCombobox", background=colors.CONTROL, fieldbackground=colors.CONTROL, foreground=colors.TEXT, bordercolor=colors.BORDER,
        lightcolor=colors.CONTROL, darkcolor=colors.CONTROL, arrowcolor=colors.MUTED, selectbackground=selection,
        selectforeground=colors.TEXT, insertcolor=colors.TEXT, padding=(8, 5),
    )
    style.map(
        "TCombobox",
        background=[("disabled", colors.SURFACE), ("pressed", scale(colors.CONTROL, 1.4)), ("active", scale(colors.CONTROL, 1.2))],
        fieldbackground=[("disabled", colors.SURFACE), ("focus", colors.SUNKEN), ("readonly", colors.CONTROL)],
        bordercolor=[("focus", colors.GOLD), ("active", scale(colors.BORDER, 1.2))],
        foreground=[("disabled", colors.DIM)],
    )
    window.option_add("*TCombobox*Listbox.background", colors.SUNKEN)
    window.option_add("*TCombobox*Listbox.foreground", colors.TEXT)
    window.option_add("*TCombobox*Listbox.selectBackground", selection)
    window.option_add("*TCombobox*Listbox.selectForeground", colors.TEXT)
    window.option_add("*TCombobox*Listbox.font", (family, 10))
    window.option_add("*TCombobox*Listbox.highlightColor", colors.BORDER)
    window.option_add("*TCombobox*Listbox.highlightBackground", colors.BORDER)



def dark_caption(window):
    if sys.platform != "win32" or not window.winfo_exists():
        return
    user32 = ctypes.windll.user32
    window_handle = user32.GetAncestor
    window_handle.argtypes = (wintypes.HWND, wintypes.UINT)
    window_handle.restype = wintypes.HWND
    handle = window_handle(window.winfo_id(), 2)
    enabled = ctypes.c_int(1)
    dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute
    dwm.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
    if dwm(handle, 20, ctypes.byref(enabled), ctypes.sizeof(enabled)) != 0:
        dwm(handle, 19, ctypes.byref(enabled), ctypes.sizeof(enabled))


def dialog_shell(parent, title):
    window = tk.Toplevel(parent, background=colors.SURFACE)
    window.withdraw()
    window.title(title)
    window.resizable(False, False)
    if parent.winfo_viewable():
        window.transient(parent)
    DialogHeader(window, title).pack(fill="x")
    body = ttk.Frame(window, style="Surface.TFrame", padding=(16, 14))
    body.pack(fill="both", expand=True)
    ttk.Separator(window).pack(fill="x")
    actions = ttk.Frame(window, style="Surface.TFrame", padding=(16, 10))
    actions.pack(fill="x")
    return window, body, actions


def show_dialog(window, parent, focus):
    window.update_idletasks()
    width, height = window.winfo_reqwidth(), window.winfo_reqheight()
    if parent.winfo_viewable():
        x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
    else:
        x = (window.winfo_screenwidth() - width) // 2
        y = (window.winfo_screenheight() - height) // 2
    window.geometry(f"{x:+d}{y:+d}")
    dark_caption(window)
    window.deiconify()
    window.grab_set()
    focus.focus_set()
