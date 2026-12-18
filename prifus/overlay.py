"""Short-lived, non-activating Win32 overlay of the outgoing Prifus view."""
import ctypes as c
import sys
from ctypes import wintypes as w

from .chrome import window_handle, window_rect


def bind(dll, name, result, *args):
    function = getattr(dll, name)
    function.argtypes = args
    function.restype = result
    return function


if sys.platform == "win32":
    user = c.WinDLL("user32")
    gdi = c.WinDLL("gdi32")
    I, H, P = c.c_int, w.HANDLE, c.c_void_p
    get_dc = bind(user, "GetDCEx", H, H, H, w.DWORD)
    position = bind(user, "SetWindowPos", I, H, H, I, I, I, I, w.UINT)
    release = bind(user, "ReleaseDC", I, H, H)
    pixel = bind(gdi, "GetPixel", w.DWORD, H, I, I)
    memory_dc = bind(gdi, "CreateCompatibleDC", H, H)
    bitmap = bind(gdi, "CreateCompatibleBitmap", H, H, I, I)
    select = bind(gdi, "SelectObject", H, H, H)
    copy = bind(gdi, "BitBlt", I, H, I, I, I, I, H, I, I, w.DWORD)
    stretch = bind(gdi, "StretchBlt", I, H, I, I, I, I, H, I, I, I, I, w.DWORD)
    stretch_mode = bind(gdi, "SetStretchBltMode", I, H, I)
    delete = bind(gdi, "DeleteObject", I, H)
    delete_dc = bind(gdi, "DeleteDC", I, H)
    create = bind(user, "CreateWindowExW", H, w.DWORD, w.LPCWSTR, w.LPCWSTR,
                  w.DWORD, I, I, I, I, H, H, H, P)
    destroy = bind(user, "DestroyWindow", I, H)
    show = bind(user, "ShowWindow", I, H, I)
    update = bind(user, "UpdateLayeredWindow", I, H, H, P, P, H, P, w.DWORD, P, w.DWORD)
    rounded = bind(gdi, "CreateRoundRectRgn", H, I, I, I, I, I, I)
    combine = bind(gdi, "CombineRgn", I, H, H, H, I)
    set_region = bind(user, "SetWindowRgn", I, H, H, I)


class Overlay:
    hwnd = dc = image = buffer = surface = None
    hidden = False

    @classmethod
    def capture(cls, widget, *, visible=True):
        if sys.platform != "win32" or not widget.winfo_viewable():
            return None
        layer = cls()
        if layer.prepare(widget, visible):
            return layer
        layer.close()
        return None

    def aligned(self):
        view = self.widget
        return (view.winfo_viewable() and view.winfo_rootx() == self.x and view.winfo_rooty() == self.y
                and view.winfo_width() == self.width and view.winfo_height() == self.height)

    def prepare(self, widget, visible):
        self.widget = widget
        self.width, self.height = widget.winfo_width(), widget.winfo_height()
        self.x, self.y = widget.winfo_rootx(), widget.winfo_rooty()
        root = widget.winfo_toplevel()
        # DCX_CACHE without CLIPCHILDREN reads our composited client, never the desktop.
        self.pinned = bool(root.attributes("-topmost"))
        return self.capture_client(root.winfo_id(), window_handle(root), visible,
                                   self.x - root.winfo_rootx(), self.y - root.winfo_rooty())

    def prepare_resize(self, client, owner):
        # No Tk calls from a Win32 subclass callback during the modal sizing loop.
        bounds = window_rect(client)
        self.x, self.y = bounds.left, bounds.top
        self.width, self.height = bounds.right - self.x, bounds.bottom - self.y
        self.pinned = bool(user.GetWindowLongW(w.HWND(owner), -20) & 8)
        return self.capture_client(client, owner, False, 0, 0)

    def capture_client(self, client, owner, visible, dx, dy):
        source = get_dc(client, None, 2)
        if not source:
            return False
        try:
            self.dc = memory_dc(source)
            self.image = bitmap(source, self.width, self.height)
            if not self.dc or not self.image or not select(self.dc, self.image):
                return False
            if not copy(self.dc, 0, 0, self.width, self.height, source,
                        dx, dy, 0x00CC0020):
                return False
        finally:
            release(client, source)
        # LAYERED | TRANSPARENT | NOACTIVATE | TOOLWINDOW, owned WS_POPUP.
        self.hwnd = create(0x080800A0, "STATIC", None, 0x80000000,
                           self.x, self.y, self.width, self.height, owner, None, None, None)
        if not self.hwnd:
            return False
        self.hidden = not visible
        return not visible or self.paint(self.dc, self.x, self.y, self.width, self.height)

    def allocate(self, width, height=None):
        self.buffer = memory_dc(self.dc)
        self.surface = bitmap(self.dc, width, height or self.height)
        return self.buffer and self.surface and select(self.buffer, self.surface)

    def resize(self, rect):
        width, height = rect.right - rect.left, rect.bottom - rect.top
        if width <= 0 or height <= 0:
            return False
        if not self.buffer or width > self.capacity[0] or height > self.capacity[1]:
            if self.buffer:
                delete_dc(self.buffer)
                delete(self.surface)
            self.capacity = max(self.width, width) + 384, max(self.height, height) + 256
            if not self.allocate(*self.capacity):
                return False
            stretch_mode(self.buffer, 3)  # COLORONCOLOR for interactive sizing
        if not stretch(self.buffer, 0, 0, width, height, self.dc, 0, 0,
                       self.width, self.height, 0x00CC0020):
            return False
        return self.paint(self.buffer, rect.left, rect.top, width, height)

    def load_pages(self, direction):
        if not self.allocate(self.width * 2):
            return False
        self.origin = self.width if direction > 0 else 0
        if not copy(self.buffer, self.origin, 0, self.width, self.height, self.dc, 0, 0, 0x00CC0020):
            return False
        root = self.widget.winfo_toplevel()
        source = get_dc(root.winfo_id(), None, 2)
        if not source:
            return False
        try:
            return copy(self.buffer, self.width - self.origin, 0, self.width, self.height, source,
                        self.x - root.winfo_rootx(), self.y - root.winfo_rooty(), 0x00CC0020)
        finally:
            release(root.winfo_id(), source)

    def scroll(self, offset):
        self.paint(self.buffer, self.x, self.y, self.width, self.height, self.origin - offset)

    def zoom(self, progress, center):
        if not self.buffer:
            if not self.allocate(self.width):
                return False
            stretch_mode(self.buffer, 4)  # HALFTONE
        scale = .12 + .88 * progress
        width, height = round(self.width * scale), round(self.height * scale)
        left = round((center[0] - width / 2) * (1 - progress) + self.x * progress)
        top = round((center[1] - height / 2) * (1 - progress) + self.y * progress)
        if not stretch(self.buffer, 0, 0, width, height, self.dc, 0, 0, self.width, self.height, 0x00CC0020):
            return False
        return self.paint(self.buffer, left, top, width, height)

    def background_ready(self):
        # A Tk idle callback can precede WM_PAINT. Check the client surface,
        # not the desktop or the transparent overlay that is covering it.
        hwnd = self.widget.winfo_id()
        source = get_dc(hwnd, None, 2)
        if not source:
            return True
        try:
            probes = ((self.width // 3, 18), (self.width // 2, 67),
                      (self.width // 2, self.height - 18), (self.width // 2, self.height // 2))
            return all(pixel(source, x, y) == pixel(self.dc, x, y) for x, y in probes)
        finally:
            release(hwnd, source)

    def paint(self, dc, x, y, width, height, offset=0):
        size = w.SIZE(width, height)
        dest = w.POINT(x, y)
        src = w.POINT(offset, 0)
        blend = (c.c_ubyte * 4)(0, 0, 255, 0)
        if not update(self.hwnd, None, c.byref(dest), c.byref(size), dc, c.byref(src), 0, blend, 2):
            return False
        if self.hidden or not getattr(self, "shown", False):
            show(self.hwnd, 4)  # SW_SHOWNOACTIVATE
            position(self.hwnd, -1 if self.pinned else 0, 0, 0, 0, 0, 0x13)
            self.shown = True
        self.hidden = False
        return True

    def hide(self):
        if not self.hidden:
            show(self.hwnd, 0)
            self.hidden = True

    def mask(self, bounds, radius, invert):
        if not self.hwnd:
            return
        left, top, right, bottom = bounds
        region = rounded(left, top, right + 1, bottom + 1, radius * 2, radius * 2)
        if not region:
            return
        if invert:
            outer = rounded(0, 0, self.width + 1, self.height + 1, 0, 0)
            if not outer or not combine(outer, outer, region, 4):  # RGN_DIFF
                delete(region)
                if outer:
                    delete(outer)
                return
            delete(region)
            region = outer
        if not set_region(self.hwnd, region, True):
            delete(region)
        elif self.hidden:
            show(self.hwnd, 4)
            self.hidden = False

    def close(self):
        if self.hwnd:
            destroy(self.hwnd)
        if self.buffer:
            delete_dc(self.buffer)
        if self.surface:
            delete(self.surface)
        self.buffer = self.surface = None
        if self.dc:
            delete_dc(self.dc)
        if self.image:
            delete(self.image)
        self.hwnd = self.dc = self.image = None
        self.widget = None
