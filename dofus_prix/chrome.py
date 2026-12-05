import ctypes
import sys
from ctypes import wintypes


def window_handle(window):
    ancestor = ctypes.windll.user32.GetAncestor
    ancestor.argtypes = (wintypes.HWND, wintypes.UINT)
    ancestor.restype = wintypes.HWND
    return ancestor(window.winfo_id(), 2)  # GA_ROOT


def remove_native_caption(window):
    if sys.platform != "win32":
        return False
    user32 = ctypes.windll.user32
    handle = window_handle(window)
    get_style = user32.GetWindowLongW
    get_style.argtypes = (wintypes.HWND, ctypes.c_int)
    set_style = user32.SetWindowLongW
    set_style.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.LONG)
    caption = 0x00C00000
    style = get_style(handle, -16)
    if not style:
        return False
    if style & caption:
        set_style(handle, -16, style & ~caption)
        frame = user32.SetWindowPos
        frame.argtypes = (wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                          ctypes.c_int, ctypes.c_int, wintypes.UINT)
        frame(handle, None, 0, 0, 0, 0, 0x0037)  # Refresh the non-client area without moving or resizing.
    return not bool(get_style(handle, -16) & caption)


def bind_window_drag(window, *handles):
    offset = None

    def start(event):
        nonlocal offset
        offset = event.x_root - window.winfo_x(), event.y_root - window.winfo_y()

    def move(event):
        nonlocal offset
        if offset is None:
            return
        if window.state() == "zoomed":
            fraction = offset[0] / window.winfo_width()
            window.state("normal")
            offset = round(window.winfo_width() * fraction), offset[1]
        x, y = event.x_root - offset[0], event.y_root - offset[1]
        # A leading plus tells Tk to use the desktop origin, including on monitors to its left.
        window.geometry(f"+{x}+{y}")

    def stop(_event):
        nonlocal offset
        offset = None

    for handle in handles:
        handle.bind("<ButtonPress-1>", start)
        handle.bind("<B1-Motion>", move)
        handle.bind("<ButtonRelease-1>", stop)
