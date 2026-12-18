import ctypes
import sys
from ctypes import wintypes


WM_SIZING = 0x0214
WM_EXITSIZEMOVE = 0x0232
WM_WINDOWPOSCHANGING = 0x0046
WM_WINDOWPOSCHANGED = 0x0047
SWP_NOREDRAW = 0x0008
RDW_INVALIDATE = 0x0001
RDW_ALLCHILDREN = 0x0080
WM_NCHITTEST = 0x0084
WM_NCCALCSIZE = 0x0083
WM_NCDESTROY = 0x0082
WM_NCACTIVATE = 0x0086
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SW_HIDE = 0
SW_SHOWMINIMIZED = 2
SW_SHOWMAXIMIZED = 3
WPF_RESTORETOMAXIMIZED = 0x0002


class WindowPos(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("after", wintypes.HWND),
                ("x", ctypes.c_int), ("y", ctypes.c_int),
                ("cx", ctypes.c_int), ("cy", ctypes.c_int), ("flags", wintypes.UINT)]


def clip_view(widget, bounds=None, radius=0):
    """Clip the entire child window, including all its native controls."""
    if sys.platform != "win32":
        return
    gdi = ctypes.windll.gdi32
    apply = ctypes.windll.user32.SetWindowRgn
    apply.argtypes = (wintypes.HWND, wintypes.HRGN, wintypes.BOOL)
    region = None
    if bounds is not None:
        create = gdi.CreateRoundRectRgn
        create.argtypes = (ctypes.c_int,) * 6
        create.restype = wintypes.HRGN
        left, top, right, bottom = bounds
        region = create(left, top, right + 1, bottom + 1, radius * 2, radius * 2)
    if not apply(widget.winfo_id(), region, True) and region:
        # Windows takes ownership only on success.
        gdi.DeleteObject(wintypes.HGDIOBJ(region))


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


def resize_hit(rect, x, y):
    # Win32 HTLEFT through HTBOTTOMRIGHT. Extend the grip along each
    # edge near a corner so the rounded cutout still leaves room to grab.
    x -= rect.left
    y -= rect.top
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if not (0 <= x < width and 0 <= y < height):
        return None
    if min(x, y, width - 1 - x, height - 1 - y) >= 5:
        return None
    if y < 14:
        return 13 if x < 14 else 14 if x >= width - 14 else 12
    if y >= height - 14:
        return 16 if x < 14 else 17 if x >= width - 14 else 15
    return 10 if x < 5 else 11


def install_window_frame(window, handle):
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

    redraw = ctypes.windll.user32.RedrawWindow
    redraw.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT), wintypes.HRGN, wintypes.UINT)
    window._sizing = False
    previous = {}
    dirty = set()
    paint_pending = False
    layout_changed = False

    def invalidate(rect):
        dirty.add((rect.left, rect.top, rect.right, rect.bottom))

    def repaint():
        nonlocal paint_pending, layout_changed
        # A child geometry manager may have queued another layout pass.
        if layout_changed:
            layout_changed = False
            window.after_idle(repaint)
            return
        paint_pending = False
        bounds = window_rect(handle)
        while dirty:
            left, top, right, bottom = dirty.pop()
            rect = wintypes.RECT(left - bounds.left, top - bounds.top,
                                 right - bounds.left, bottom - bounds.top)
            redraw(handle, ctypes.byref(rect), None, RDW_INVALIDATE | RDW_ALLCHILDREN)

    def geometry_changed(event):
        nonlocal paint_pending, layout_changed
        if window._sizing:
            if paint_pending:
                layout_changed = True
            else:
                paint_pending = True
                window.after_idle(repaint)

    window.bind("<Configure>", geometry_changed, add="+")

    @procedure
    def frame(hwnd, message, wparam, lparam, subclass_id, _):
        # Leave every geometry notification to Tk. Avoid Windows copying and
        # repainting intermediate positions for each individual child HWND.
        if hwnd == handle and message == WM_SIZING:
            window._sizing = True
        elif window._sizing:
            if message == WM_WINDOWPOSCHANGING:
                WindowPos.from_address(lparam).flags |= SWP_NOREDRAW
                previous[hwnd] = window_rect(hwnd)
            elif message == WM_WINDOWPOSCHANGED and hwnd in previous:
                before = previous.pop(hwnd)
                after = window_rect(hwnd)
                if (before.left, before.top) != (after.left, after.top):
                    invalidate(before)
                    invalidate(after)
                else:
                    # Tk redraws resized canvases. Invalidate newly exposed
                    # strips as well, including margins between siblings.
                    if before.right != after.right:
                        left, right = sorted((before.right, after.right))
                        dirty.add((left, before.top, right, max(before.bottom, after.bottom)))
                    if before.bottom != after.bottom:
                        top, bottom = sorted((before.bottom, after.bottom))
                        dirty.add((before.left, top, max(before.right, after.right), bottom))
            elif hwnd == handle and message == WM_EXITSIZEMOVE:
                window._sizing = False
                previous.clear()
                dirty.clear()
                redraw(handle, None, None, RDW_INVALIDATE | RDW_ALLCHILDREN)
        if message == WM_NCHITTEST and not is_zoomed(handle):
            x = ctypes.c_short(lparam).value
            y = ctypes.c_short(lparam >> 16).value
            hit = resize_hit(window_rect(handle), x, y)
            if hit is not None:
                # Pass hits through Tk child windows (HTTRANSPARENT) so
                # Windows starts the sizing loop on the outer window.
                return hit if hwnd == handle else -1
        if message == WM_NCDESTROY:
            remove(hwnd, frame, subclass_id)
        if hwnd != handle:
            return default(hwnd, message, wparam, lparam)
        if message == WM_NCCALCSIZE:
            # Keep WS_THICKFRAME for system resizing, but give the entire
            # restored window to Tk, leaving no native frame to paint.
            if not is_zoomed(hwnd):
                return 0
            rect = wintypes.RECT.from_address(lparam)
            left, top = rect.left, rect.top
            default(hwnd, message, wparam, lparam)
            # The maximized frame extends outside the work area.
            rect.top = top + rect.left - left
            return 0
        if message == WM_NCACTIVATE:
            # The stock activation paint would cover the top of the custom header.
            return default(hwnd, message, wparam, -1)
        return default(hwnd, message, wparam, lparam)

    if not install(handle, frame, 1, 0):
        return False
    def include_widget(event):
        widget = event.widget
        if hasattr(widget, "winfo_toplevel") and widget.winfo_toplevel() == window:
            install(widget.winfo_id(), frame, 1, 0)

    window.bind("<Map>", include_widget, add="+")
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
    if not style or not install_window_frame(window, handle):
        return False
    if style & caption:
        set_style(handle, -16, style & ~caption)
        set_window_pos(handle, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)
    return not bool(get_style(handle, -16) & caption)


def bind_window_rounding(window, *, radius):
    handle = window_handle(window)
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    create_region = gdi32.CreateRoundRectRgn
    create_region.argtypes = (ctypes.c_int,) * 6
    create_region.restype = wintypes.HRGN
    set_region = user32.SetWindowRgn
    set_region.argtypes = (wintypes.HWND, wintypes.HRGN, wintypes.BOOL)
    delete_region = gdi32.DeleteObject
    delete_region.argtypes = (wintypes.HGDIOBJ,)
    applied_shape = None

    def update():
        nonlocal applied_shape
        state = window.state()
        if state not in ("normal", "zoomed"):
            return
        shape = ()
        if state == "normal":
            outer = window_rect(handle)
            shape = (outer.right - outer.left, outer.bottom - outer.top)
        if shape == applied_shape:
            return
        region = None
        if shape:
            width, height = shape
            region = create_region(0, 0, width + 1, height + 1, radius * 2, radius * 2)
            if not region:
                return
        if set_region(handle, region, not getattr(window, "_sizing", False)):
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
