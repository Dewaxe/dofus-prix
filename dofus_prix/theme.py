import ctypes
import sys
import tkinter as tk
from ctypes import wintypes
from tkinter import font, ttk


BACKGROUND = "#1c1b1a"
SURFACE = "#252321"
SUNKEN = "#191817"
RAISED = "#302c29"
CONTROL = "#3e3936"
BORDER = "#524b45"
WINE = "#763945"
WINE_EDGE = "#9c5260"
TEXT = "#f4ede6"
MUTED = "#c5b9b0"
DIM = "#a99c92"
GOLD = "#f4c985"
GOLD_BUTTON = "#9b6b3b"
SELECTED = "#534031"


def configure_theme(window):
    window.configure(background=BACKGROUND)
    family = "Century Gothic" if "Century Gothic" in font.families(window) else "Segoe UI"
    font.nametofont("TkDefaultFont", root=window).configure(family=family, size=10)
    font.nametofont("TkTextFont", root=window).configure(family=family, size=10)
    style = ttk.Style(window)
    style.theme_use("clam")
    style.configure(".", background=BACKGROUND, foreground=TEXT, font=(family, 10))
    style.configure("Surface.TFrame", background=SURFACE)
    style.configure("Inset.TFrame", background=SUNKEN)
    style.configure("Wine.TFrame", background=WINE)
    style.configure("Raised.TFrame", background=RAISED)
    style.configure("TSeparator", background=BORDER)
    style.configure("Wine.TSeparator", background=WINE_EDGE)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Surface.TLabel", background=SURFACE)
    style.configure("SurfaceMuted.TLabel", background=SURFACE, foreground=MUTED)
    style.configure("InsetMuted.TLabel", background=SUNKEN, foreground=MUTED)
    style.configure("Wine.TLabel", background=WINE, foreground=TEXT, font=(family, 17, "bold"))
    style.configure("Version.TLabel", background=WINE, foreground="#f2d5d9", font=(family, 9))
    style.configure("DialogTitle.TLabel", background=RAISED, font=(family, 13, "bold"))
    style.configure("Heading.TLabel", background=SURFACE, font=(family, 18, "bold"))
    style.configure("Section.TLabel", background=SURFACE, font=(family, 11, "bold"))
    style.configure("EmptyHeading.TLabel", background=SURFACE, font=(family, 15, "bold"))
    style.configure("AmountLabel.TLabel", background=RAISED, foreground=MUTED, font=(family, 9))
    style.configure("Amount.TLabel", background=RAISED, foreground=GOLD, font=(family, 18, "bold"))
    style.configure("Incomplete.TLabel", background=RAISED, foreground=MUTED, font=(family, 14, "bold"))
    style.configure("DetailTitle.TLabel", background=SUNKEN, font=(family, 10, "bold"))
    style.configure("DetailAmount.TLabel", background=SUNKEN, foreground=TEXT, font=(family, 10, "bold"))
    style.configure("ItemPrice.TLabel", background=SURFACE, foreground=GOLD, font=(family, 11, "bold"))
    style.configure("Small.TLabel", background=SURFACE, foreground=MUTED, font=(family, 9))

    style.configure(
        "TButton", background=CONTROL, foreground=TEXT, bordercolor=BORDER,
        lightcolor=CONTROL, darkcolor=CONTROL, focuscolor=GOLD, padding=(12, 6),
        font=(family, 10, "bold"),
    )
    style.map(
        "TButton",
        background=[("disabled", SURFACE), ("pressed", SUNKEN), ("active", "#514944")],
        bordercolor=[("focus", GOLD), ("active", "#817267")],
        foreground=[("disabled", DIM)],
    )
    style.configure(
        "Accent.TButton", background=GOLD_BUTTON, foreground="#fff8ed", bordercolor="#b08350",
        lightcolor=GOLD_BUTTON, darkcolor=GOLD_BUTTON, padding=(16, 7),
    )
    style.map(
        "Accent.TButton",
        background=[("disabled", CONTROL), ("pressed", "#79512d"), ("active", "#ae7a45")],
        foreground=[("disabled", DIM)],
        bordercolor=[("disabled", BORDER), ("focus", GOLD), ("active", GOLD)],
    )
    style.configure(
        "Tab.TButton", background=SURFACE, foreground=MUTED, bordercolor=SURFACE, lightcolor=SURFACE,
        darkcolor=SURFACE, borderwidth=0, padding=(22, 9), font=(family, 10, "bold"),
    )
    style.map(
        "Tab.TButton", background=[("pressed", SUNKEN), ("active", RAISED)],
        foreground=[("active", GOLD)], bordercolor=[("focus", GOLD)],
    )
    style.configure("Active.Tab.TButton", foreground=GOLD)
    style.configure(
        "Settings.TButton", background=WINE, foreground=TEXT, lightcolor=WINE, darkcolor=WINE,
        bordercolor=WINE, padding=(8, 3), font=("Segoe UI Symbol", 14),
    )
    style.map("Settings.TButton", background=[("disabled", WINE), ("active", "#854b52")])
    style.configure(
        "TEntry", background=SUNKEN, fieldbackground=SUNKEN, foreground=TEXT, bordercolor=BORDER,
        lightcolor=SUNKEN, darkcolor=SUNKEN, insertcolor=TEXT, padding=(8, 5),
    )
    style.map("TEntry", bordercolor=[("focus", "#c5ada0"), ("active", "#8d7a70")])
    style.configure(
        "TCombobox", background=CONTROL, fieldbackground=CONTROL, foreground=TEXT, bordercolor=BORDER,
        lightcolor=CONTROL, darkcolor=CONTROL, arrowcolor=MUTED, selectbackground=SELECTED,
        selectforeground=GOLD, insertcolor=GOLD, padding=(8, 5),
    )
    style.map(
        "TCombobox",
        background=[("disabled", SURFACE), ("pressed", SUNKEN), ("active", "#514944")],
        fieldbackground=[("disabled", SURFACE), ("focus", SUNKEN), ("readonly", CONTROL)],
        bordercolor=[("focus", GOLD), ("active", "#817267")],
        foreground=[("disabled", DIM)],
    )
    window.option_add("*TCombobox*Listbox.background", SUNKEN)
    window.option_add("*TCombobox*Listbox.foreground", TEXT)
    window.option_add("*TCombobox*Listbox.selectBackground", SELECTED)
    window.option_add("*TCombobox*Listbox.selectForeground", GOLD)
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
