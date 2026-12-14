import ctypes
import sys
from ctypes import wintypes


WM_NCCALCSIZE = 0x0083
WM_NCDESTROY = 0x0082
WM_NCACTIVATE = 0x0086
DWMWA_BORDER_COLOR = 34
DWMWA_COLOR_NONE = 0xFFFFFFFE
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SW_HIDE = 0
SW_SHOWMINIMIZED = 2
SW_SHOWMAXIMIZED = 3
WPF_RESTORETOMAXIMIZED = 0x0002


class WindowPlacement(ctypes.Structure):
    _fields_ = (
        ("length", wintypes.UINT),
        ("flags", wintypes.UINT),
        ("show_command", wintypes.UINT),
        ("minimized_position", wintypes.POINT),
        ("maximized_position", wintypes.POINT),
        ("normal_position", wintypes.RECT),
    )


def set_app_id(app_id):
    set_id = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
    set_id.argtypes = (wintypes.LPCWSTR,)
    set_id(app_id)


def window_handle(window):
    ancestor = ctypes.windll.user32.GetAncestor
    ancestor.argtypes = (wintypes.HWND, wintypes.UINT)
    ancestor.restype = wintypes.HWND
    return ancestor(window.winfo_id(), 2)  # GA_ROOT


def set_window_pos(handle, x, y, flags, *, width=0, height=0):
    position = ctypes.windll.user32.SetWindowPos
    position.argtypes = (wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                         ctypes.c_int, ctypes.c_int, wintypes.UINT)
    return position(handle, None, x, y, width, height, flags)


def window_rect(handle):
    rect = wintypes.RECT()
    get_rect = ctypes.windll.user32.GetWindowRect
    get_rect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    get_rect(handle, ctypes.byref(rect))
    return rect


def _get_window_placement(handle):
    placement = WindowPlacement(length=ctypes.sizeof(WindowPlacement))
    get_placement = ctypes.windll.user32.GetWindowPlacement
    get_placement.argtypes = (wintypes.HWND, ctypes.POINTER(WindowPlacement))
    if get_placement(handle, ctypes.byref(placement)):
        return placement
    return None


def window_placement(window):
    placement = _get_window_placement(window_handle(window))
    if placement is None:
        return None
    rect = placement.normal_position
    maximized = placement.show_command == SW_SHOWMAXIMIZED or (
        placement.show_command == SW_SHOWMINIMIZED and bool(placement.flags & WPF_RESTORETOMAXIMIZED)
    )
    return rect.left, rect.top, rect.right, rect.bottom, maximized


def restore_window_placement(window, bounds):
    handle = window_handle(window)
    placement = _get_window_placement(handle)
    if placement is None:
        return False
    set_placement = ctypes.windll.user32.SetWindowPlacement
    set_placement.argtypes = (wintypes.HWND, ctypes.POINTER(WindowPlacement))
    left, top, right, bottom = bounds
    x, y = placement.normal_position.left, placement.normal_position.top
    placement.flags = 0
    placement.show_command = SW_HIDE
    placement.normal_position = wintypes.RECT(left, top, right, bottom)
    if not set_placement(handle, ctypes.byref(placement)):
        return False

    # Windows relocates fully off-screen windows. Also recover layouts that
    # leave too little of the title bar on any display to drag the window.
    rect = window_rect(handle)
    title = wintypes.RECT(rect.left + 64, rect.top + 5, rect.right - 64, rect.top + 24)
    monitor_from_rect = ctypes.windll.user32.MonitorFromRect
    monitor_from_rect.argtypes = (ctypes.POINTER(wintypes.RECT), wintypes.DWORD)
    monitor_from_rect.restype = wintypes.HANDLE
    if not monitor_from_rect(ctypes.byref(title), 0):
        placement.normal_position = wintypes.RECT(x, y, x + right - left, y + bottom - top)
        return bool(set_placement(handle, ctypes.byref(placement)))
    return True


def extend_client_to_top(window, handle):
    if getattr(window, "_caption_frame_handle", None) == handle:
        return True

    controls = ctypes.windll.comctl32
    procedure = ctypes.WINFUNCTYPE(
        wintypes.LPARAM, wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
        wintypes.LPARAM, wintypes.WPARAM, wintypes.WPARAM,
    )
    install = controls.SetWindowSubclass
    install.argtypes = (wintypes.HWND, procedure, wintypes.WPARAM, wintypes.WPARAM)
    remove = controls.RemoveWindowSubclass
    remove.argtypes = (wintypes.HWND, procedure, wintypes.WPARAM)
    default = controls.DefSubclassProc
    default.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    default.restype = wintypes.LPARAM
    is_zoomed = ctypes.windll.user32.IsZoomed
    is_zoomed.argtypes = (wintypes.HWND,)

    @procedure
    def frame(hwnd, message, wparam, lparam, subclass_id, _):
        if message == WM_NCCALCSIZE:
            rect = wintypes.RECT.from_address(lparam)
            left, top = rect.left, rect.top
            default(hwnd, message, wparam, lparam)
            # Keep the native side and bottom resize borders. The maximized frame
            # extends outside the work area, so its client still needs a top inset.
            rect.top = top + (rect.left - left if is_zoomed(hwnd) else 0)
            return 0
        if message == WM_NCACTIVATE:
            # The stock activation paint would cover the top of the custom header.
            return default(hwnd, message, wparam, -1)
        if message == WM_NCDESTROY:
            remove(hwnd, frame, subclass_id)
        return default(hwnd, message, wparam, lparam)

    if not install(handle, frame, 1, 0):
        return False
    window._caption_frame_handle = handle
    window._caption_frame_proc = frame  # Keep the ctypes callback alive while Windows can call it.
    return True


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
    if not style or not extend_client_to_top(window, handle):
        return False
    if style & caption:
        set_style(handle, -16, style & ~caption)
        set_window_pos(handle, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)
    return not bool(get_style(handle, -16) & caption)


def bind_window_rounding(window, *, radius):
    handle = window_handle(window)
    dwm = ctypes.windll.dwmapi
    set_attribute = dwm.DwmSetWindowAttribute
    set_attribute.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
    # Windows 11 can hide the native outline while keeping the resize frame.
    border = wintypes.COLORREF(DWMWA_COLOR_NONE)
    set_attribute(handle, DWMWA_BORDER_COLOR, ctypes.byref(border), ctypes.sizeof(border))

    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    create_region = gdi32.CreateRoundRectRgn
    create_region.argtypes = (ctypes.c_int,) * 6
    create_region.restype = wintypes.HRGN
    create_rect = gdi32.CreateRectRgn
    create_rect.argtypes = (ctypes.c_int,) * 4
    create_rect.restype = wintypes.HRGN
    combine_regions = gdi32.CombineRgn
    combine_regions.argtypes = (wintypes.HRGN, wintypes.HRGN, wintypes.HRGN, ctypes.c_int)
    set_region = user32.SetWindowRgn
    set_region.argtypes = (wintypes.HWND, wintypes.HRGN, wintypes.BOOL)
    delete_region = gdi32.DeleteObject
    delete_region.argtypes = (wintypes.HGDIOBJ,)
    get_frame_bounds = dwm.DwmGetWindowAttribute
    get_frame_bounds.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
    applied_shape = None

    def update():
        nonlocal applied_shape
        state = window.state()
        if state not in ("normal", "zoomed"):
            return
        shape = ()
        if state == "normal":
            outer = window_rect(handle)
            visible = wintypes.RECT()
            if get_frame_bounds(handle, 9, ctypes.byref(visible), ctypes.sizeof(visible)) != 0:
                visible = outer  # DWMWA_EXTENDED_FRAME_BOUNDS may be unavailable while hidden.
            shape = (outer.right - outer.left, outer.bottom - outer.top, visible.left - outer.left,
                     visible.right - outer.left, visible.bottom - outer.top)
        if shape == applied_shape:
            return
        region = None
        if shape:
            width, height, left, right, bottom = shape
            region = create_region(left, 0, right, bottom, radius * 2, radius * 2)
            if not region:
                return
            # Keep the invisible native resize borders along the straight edges.
            for bounds in ((0, radius, width, bottom - radius), (left + radius, bottom, right - radius, height)):
                resize_strip = create_rect(*bounds)
                if resize_strip:
                    combine_regions(region, region, resize_strip, 2)  # RGN_OR
                    delete_region(resize_strip)
        if set_region(handle, region, True):
            applied_shape = shape
        elif region:
            delete_region(region)

    def schedule(event):
        if event.widget == window:
            window.after_idle(update)

    window.bind("<Configure>", schedule, add="+")
    window.bind("<Map>", schedule, add="+")
    update()


def bind_window_drag(window, *handles):
    handle = window_handle(window)
    offset = None
    restore_fraction = None

    def start(event):
        nonlocal offset, restore_fraction
        rect = window_rect(handle)
        offset = event.x_root - rect.left, event.y_root - rect.top
        restore_fraction = None
        if window.state() == "zoomed":
            restore_fraction = offset[0] / (rect.right - rect.left)
            offset = offset[0], event.y_root - window.winfo_rooty()

    def move(event):
        nonlocal offset, restore_fraction
        if offset is None:
            return
        if restore_fraction is not None:
            window.state("normal")
            rect = window_rect(handle)
            offset = round((rect.right - rect.left) * restore_fraction), offset[1]
            restore_fraction = None
        x, y = event.x_root - offset[0], event.y_root - offset[1]
        set_window_pos(handle, x, y, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)

    def stop(_event):
        nonlocal offset
        offset = None

    for widget in handles:
        widget.bind("<ButtonPress-1>", start)
        widget.bind("<B1-Motion>", move)
        widget.bind("<ButtonRelease-1>", stop)


def bind_top_resize(window, grip):
    handle = window_handle(window)
    initial_rect = None
    pointer_offset = 0
    minimum_height = 0

    def start(event):
        nonlocal initial_rect, pointer_offset, minimum_height
        initial_rect = window_rect(handle)
        pointer_offset = event.y_root - initial_rect.top
        frame_height = initial_rect.bottom - initial_rect.top - window.winfo_height()
        minimum_height = window.minsize()[1] + frame_height

    def resize(event):
        if initial_rect is None:
            return
        top = min(event.y_root - pointer_offset, initial_rect.bottom - minimum_height)
        set_window_pos(
            handle, initial_rect.left, top, SWP_NOZORDER | SWP_NOACTIVATE,
            width=initial_rect.right - initial_rect.left, height=initial_rect.bottom - top,
        )

    def stop(_event):
        nonlocal initial_rect
        initial_rect = None

    grip.bind("<ButtonPress-1>", start)
    grip.bind("<B1-Motion>", resize)
    grip.bind("<ButtonRelease-1>", stop)
