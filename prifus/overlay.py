"""Short-lived, non-activating Win32 overlay of the outgoing Prifus view."""
import ctypes as c
import sys
from ctypes import wintypes as w

from .chrome import window_handle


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
    release = bind(user, "ReleaseDC", I, H, H)
    pixel = bind(gdi, "GetPixel", w.DWORD, H, I, I)
    memory_dc = bind(gdi, "CreateCompatibleDC", H, H)
    bitmap = bind(gdi, "CreateCompatibleBitmap", H, H, I, I)
    select = bind(gdi, "SelectObject", H, H, H)
    copy = bind(gdi, "BitBlt", I, H, I, I, I, I, H, I, I, w.DWORD)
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
    hwnd = dc = image = None
    hidden = False

    @classmethod
    def capture(cls, widget):
        if sys.platform != "win32" or not widget.winfo_viewable():
            return None
        layer = cls()
        if layer.prepare(widget):
            return layer
        layer.close()
        return None

    def aligned(self):
        view = self.widget
        return (view.winfo_viewable() and view.winfo_rootx() == self.x and view.winfo_rooty() == self.y
                and view.winfo_width() == self.width and view.winfo_height() == self.height)

    def prepare(self, widget):
        self.widget = widget
        self.width, self.height = widget.winfo_width(), widget.winfo_height()
        self.x, self.y = widget.winfo_rootx(), widget.winfo_rooty()
        root = widget.winfo_toplevel()
        # DCX_CACHE without CLIPCHILDREN reads our composited client, never the desktop.
        client = root.winfo_id()
        source = get_dc(client, None, 2)
        if not source:
            return False
        try:
            self.dc = memory_dc(source)
            self.image = bitmap(source, self.width, self.height)
            if not self.dc or not self.image or not select(self.dc, self.image):
                return False
            if not copy(self.dc, 0, 0, self.width, self.height, source,
                        self.x - root.winfo_rootx(), self.y - root.winfo_rooty(), 0x00CC0020):
                return False
        finally:
            release(client, source)
        # LAYERED | TRANSPARENT | NOACTIVATE | TOOLWINDOW, owned WS_POPUP.
        self.hwnd = create(0x080800A0, "STATIC", None, 0x80000000,
                           self.x, self.y, self.width, self.height, window_handle(root), None, None, None)
        if not self.hwnd or not self.paint():
            return False
        show(self.hwnd, 4)  # SW_SHOWNOACTIVATE
        return True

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

    def paint(self):
        size = w.SIZE(self.width, self.height)
        dest = w.POINT(self.x, self.y)
        src = w.POINT(0, 0)
        blend = (c.c_ubyte * 4)(0, 0, 255, 0)
        return update(self.hwnd, None, c.byref(dest), c.byref(size), self.dc,
                      c.byref(src), 0, blend, 2)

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
        if self.dc:
            delete_dc(self.dc)
        if self.image:
            delete(self.image)
        self.hwnd = self.dc = self.image = None
        self.widget = None
