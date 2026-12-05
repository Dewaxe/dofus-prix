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


def drag_window(window):
    user32 = ctypes.windll.user32
    pointer = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pointer))
    coordinates = (pointer.x & 0xFFFF) | ((pointer.y & 0xFFFF) << 16)
    user32.ReleaseCapture()
    send = user32.SendMessageW
    send.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    send.restype = wintypes.LPARAM
    send(window_handle(window), 0x00A1, 2, coordinates)  # WM_NCLBUTTONDOWN, HTCAPTION
