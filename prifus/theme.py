import ctypes
import sys
import tkinter as tk
from ctypes import wintypes
from tkinter import font, ttk

from .assets import checkbox_images, register_fonts
from .palette import (
    BACKGROUND, BORDER, CONTROL, DIM, FOCUS, GOLD, MUTED, NEGATIVE, POSITIVE,
    RAISED, ROW_HOVER, SUNKEN, SURFACE, TABLE_ROW, TEXT, WINE, scale,
)


def configure_theme(window):
    window.configure(background=BACKGROUND)
    register_fonts()
    family = "Open Sans SemiBold"
    font.nametofont("TkDefaultFont", root=window).configure(family=family, size=10)
    font.nametofont("TkTextFont", root=window).configure(family=family, size=10)
    style = ttk.Style(window)
    style.theme_use("clam")
    style.configure(".", background=BACKGROUND, foreground=TEXT, font=(family, 10))
    style.configure("Surface.TFrame", background=SURFACE)
    style.configure("Inset.TFrame", background=SUNKEN)
    style.configure("Raised.TFrame", background=RAISED)
    style.configure("TSeparator", background=BORDER)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Surface.TLabel", background=SURFACE)
    style.configure("SurfaceMuted.TLabel", background=SURFACE, foreground=MUTED)
    style.configure("InsetMuted.TLabel", background=SUNKEN, foreground=MUTED)
    style.configure("ModalTitle.TLabel", background=WINE, foreground=TEXT, font=("Montserrat ExtraBold", -21))
    style.configure("DialogTitle.TLabel", background=RAISED, font=(family, 13))
    style.configure("Heading.TLabel", background=SURFACE, font=(family, 18))
    style.configure("Section.TLabel", background=SURFACE, font=(family, 11))
    style.configure("EmptyHeading.TLabel", background=SURFACE, font=(family, 15))
    style.configure("AmountLabel.TLabel", background=RAISED, foreground=MUTED, font=(family, 9))
    style.configure("Amount.TLabel", background=RAISED, foreground=TEXT, font=(family, 16))
    style.configure("Estimated.TLabel", background=RAISED, foreground=MUTED, font=(family, 15))
    style.configure("Savings.TLabel", background=RAISED, foreground=TEXT, font=(family, 15))
    style.configure("Positive.TLabel", background=RAISED, foreground=POSITIVE, font=(family, 15))
    style.configure("Negative.TLabel", background=RAISED, foreground=NEGATIVE, font=(family, 15))
    style.configure("Incomplete.TLabel", background=RAISED, foreground=MUTED, font=(family, 14))
    style.configure("DetailAmount.TLabel", background=SUNKEN, foreground=MUTED, font=(family, 10))
    style.configure("MarketAmount.TLabel", background=SUNKEN, foreground=TEXT, font=(family, 11))
    style.configure("ItemPrice.TLabel", background=SURFACE, foreground=TEXT, font=(family, 12))
    style.configure("ItemAverage.TLabel", background=SURFACE, foreground=MUTED, font=(family, 10))
    style.configure("Small.TLabel", background=SURFACE, foreground=MUTED, font=(family, 9))
    for role, background, size in (("Item", SURFACE, 12), ("Row", TABLE_ROW, 10), ("Card", RAISED, 16)):
        style.configure(f"{role}Market.TLabel", background=background, foreground=TEXT, font=(family, size))
        style.configure(f"{role}Estimate.TLabel", background=background, foreground=MUTED, font=(family, size))
    style.configure("TableRow.TFrame", background=TABLE_ROW)
    style.configure("TableRow.TLabel", background=TABLE_ROW)
    style.configure("TableSmall.TLabel", background=TABLE_ROW, foreground=MUTED, font=(family, 9))
    for role in ("TableRow.TLabel", "TableSmall.TLabel", "TableRow.TFrame", "RowMarket.TLabel", "RowEstimate.TLabel"):
        style.map(role, background=[("user1", ROW_HOVER)])
    style.configure("TableRow.TCheckbutton", background=TABLE_ROW)
    style.map("TableRow.TCheckbutton", background=[("user1", ROW_HOVER), ("active", TABLE_ROW)])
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
    for name, indicator in (("TableRow.TCheckbutton", "PrifusCheck.indicator"),
                            ("Pointer.TableRow.TCheckbutton", "PrifusPointerCheck.indicator")):
        style.layout(name, [
            ("Checkbutton.padding", {"sticky": "nswe", "children": [
                (indicator, {"side": "left", "sticky": ""}),
            ]}),
        ])

    selection = "SystemHighlight" if sys.platform == "win32" else "#0078D7"
    style.configure(
        "TEntry", selectbackground=selection, selectforeground=TEXT, background=SUNKEN, fieldbackground=SUNKEN, foreground=TEXT, bordercolor=BORDER,
        lightcolor=SUNKEN, darkcolor=SUNKEN, insertcolor=TEXT, padding=(8, 5),
    )
    style.map("TEntry", bordercolor=[("focus", FOCUS), ("active", scale(BORDER, 1.2))])
    style.configure(
        "TCombobox", background=CONTROL, fieldbackground=CONTROL, foreground=TEXT, bordercolor=BORDER,
        lightcolor=CONTROL, darkcolor=CONTROL, arrowcolor=MUTED, selectbackground=selection,
        selectforeground=TEXT, insertcolor=TEXT, padding=(8, 5),
    )
    style.map(
        "TCombobox",
        background=[("disabled", SURFACE), ("pressed", scale(CONTROL, 1.4)), ("active", scale(CONTROL, 1.2))],
        fieldbackground=[("disabled", SURFACE), ("focus", SUNKEN), ("readonly", CONTROL)],
        bordercolor=[("focus", GOLD), ("active", scale(BORDER, 1.2))],
        foreground=[("disabled", DIM)],
    )
    window.option_add("*TCombobox*Listbox.background", SUNKEN)
    window.option_add("*TCombobox*Listbox.foreground", TEXT)
    window.option_add("*TCombobox*Listbox.selectBackground", selection)
    window.option_add("*TCombobox*Listbox.selectForeground", TEXT)
    window.option_add("*TCombobox*Listbox.font", (family, 10))
    window.option_add("*TCombobox*Listbox.highlightColor", BORDER)
    window.option_add("*TCombobox*Listbox.highlightBackground", BORDER)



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
    window = tk.Toplevel(parent, background=SURFACE)
    window.withdraw()
    window.title(title)
    window.resizable(False, False)
    if parent.winfo_viewable():
        window.transient(parent)
    ttk.Label(
        window, text=title, style="DialogTitle.TLabel", padding=(16, 10),
    ).pack(fill="x")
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
