import ctypes
import sys
import tkinter as tk
from ctypes import wintypes
from tkinter import ttk


BACKGROUND = "#1c1b1a"
SURFACE = "#252321"
SUNKEN = "#191817"
RAISED = "#302c29"
CONTROL = "#3e3936"
BORDER = "#524b45"
WINE = "#70333f"
WINE_EDGE = "#9c5260"
TEXT = "#f4ede6"
MUTED = "#c5b9b0"
DIM = "#a99c92"
GOLD = "#f4c985"
GOLD_BUTTON = "#9b6b3b"
SELECTED = "#503e2e"


def configure_theme(window):
    window.configure(background=BACKGROUND)
    style = ttk.Style(window)
    style.theme_use("clam")
    style.configure(".", background=BACKGROUND, foreground=TEXT, font=("Segoe UI", 10))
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
    style.configure("Wine.TLabel", background=WINE, foreground=TEXT, font=("Segoe UI Semibold", 18))
    style.configure("Version.TLabel", background=WINE, foreground="#f2d5d9", font=("Segoe UI", 9))
    style.configure("DialogTitle.TLabel", background=RAISED, font=("Segoe UI Semibold", 13))
    style.configure("Heading.TLabel", background=SURFACE, font=("Segoe UI Semibold", 19))
    style.configure("Section.TLabel", background=SURFACE, font=("Segoe UI Semibold", 11))
    style.configure("EmptyHeading.TLabel", background=SURFACE, font=("Segoe UI Semibold", 15))
    style.configure("AmountLabel.TLabel", background=RAISED, foreground=MUTED, font=("Segoe UI", 9))
    style.configure("Amount.TLabel", background=RAISED, foreground=GOLD, font=("Segoe UI Semibold", 18))
    style.configure("Incomplete.TLabel", background=RAISED, foreground=MUTED, font=("Segoe UI Semibold", 15))
    style.configure("DetailTitle.TLabel", background=SUNKEN, font=("Segoe UI Semibold", 10))
    style.configure("DetailAmount.TLabel", background=SUNKEN, foreground=GOLD, font=("Segoe UI Semibold", 10))

    style.configure(
        "TButton", background=CONTROL, foreground=TEXT, bordercolor=BORDER,
        lightcolor=CONTROL, darkcolor=CONTROL, focuscolor=GOLD, padding=(12, 6),
        font=("Segoe UI Semibold", 10),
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
    window.option_add("*TCombobox*Listbox.font", ("Segoe UI", 10))
    window.option_add("*TCombobox*Listbox.highlightColor", BORDER)
    window.option_add("*TCombobox*Listbox.highlightBackground", BORDER)

    style.configure(
        "Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT, rowheight=36,
        bordercolor=BORDER, lightcolor=SURFACE, darkcolor=SURFACE, borderwidth=0, relief="flat",
    )
    style.map("Treeview", background=[("selected", SELECTED)], foreground=[("selected", GOLD)])
    style.configure("History.Treeview", background=SUNKEN, fieldbackground=SUNKEN, rowheight=40, indent=6)
    style.configure(
        "Treeview.Heading", background=RAISED, foreground=MUTED, bordercolor=RAISED,
        lightcolor=RAISED, darkcolor=RAISED, font=("Segoe UI Semibold", 9), padding=(7, 7),
    )
    style.map("Treeview.Heading", background=[("active", RAISED), ("pressed", RAISED)])
    style.configure(
        "Vertical.TScrollbar", background="#6c6057", troughcolor=SUNKEN, bordercolor=SUNKEN,
        lightcolor="#6c6057", darkcolor="#6c6057", arrowcolor=MUTED, arrowsize=9, gripcount=0,
    )
    style.map("Vertical.TScrollbar", background=[("pressed", "#ac9481"), ("active", "#897668")])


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
