"""Run python -m tools.mesure_resize on Windows with a cached Prifus catalogue."""
import ctypes
import os
import tkinter as tk
from ctypes import wintypes
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

from prifus.app import App, Store, load_catalog
from prifus.chrome import window_handle
from prifus.overlay import position


class LocalApp(App):
    def update_catalog(self):
        pass

    def run_job(self, *args, **kwargs):
        pass


def main():
    path = Path(os.environ["LOCALAPPDATA"]) / "Prifus"
    catalog = load_catalog(path / "catalogue.json")
    store = Store(Path(":memory:"))
    items = list(catalog.recipes)[:30]
    for key in items:
        store.set_favorite(store.active_server(), key, catalog.items[key].name, False)
    root = tk.Tk()
    app = LocalApp(root, store, path)
    app.use_catalog(catalog)
    app.display(catalog.items[items[0]].name, items[0])
    handle = window_handle(root)
    post = ctypes.WinDLL("user32").PostMessageW
    post.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    send = ctypes.WinDLL('user32').SendMessageW
    send.argtypes = post.argtypes
    controls = ctypes.windll.comctl32

    # Dispatch sizing from Tk's native event loop, as Windows does during a drag.

    @type(root._caption_frame_proc)
    def step(hwnd, msg, wp, lp, ident, data):
        if msg == 0x8100:
            send(hwnd, 0x214, edge, ctypes.addressof(rect))
            position(hwnd, None, rect.left, rect.top, wp, lp, 0x14)
            return 0
        return controls.DefSubclassProc(hwnd, msg, wp, lp)

    if not controls.SetWindowSubclass(handle, step, 2, 0):
        raise RuntimeError("Impossible de simuler le redimensionnement")
    for page in app.pages:
        app.show_page(page)
        root.after(600, root.quit)
        root.mainloop()
        root.geometry("730x650+10+10")
        root.update()
        edge = 8  # WMSZ_BOTTOMRIGHT
        times = []
        post(handle, 0x231, 0, 0)  # WM_ENTERSIZEMOVE
        for i in range(1, 41):
            n = min(i, 50 - i)
            width, height = 730 + 16*n, 650 + 7*n
            rect = wintypes.RECT(10, 10, 10 + width, 10 + height)
            start = perf_counter()
            post(handle, 0x8100, width, height)
            root.update()
            times.append(1000 * (perf_counter() - start))
        start = perf_counter()
        post(handle, 0x232, 0, 0)  # WM_EXITSIZEMOVE
        root.update()
        elapsed = 1000 * (perf_counter() - start)
        assert (root.winfo_width(), root.winfo_height()) == (width, height), root.geometry()
        assert not getattr(root, '_resize_cover', None)
        assert app.pages[page].winfo_width() == app.page_frame.winfo_width()
        print(page, "ms median/p95/max/release", *(round(x, 2) for x in
              (median(times), quantiles(times, n=20, method="inclusive")[-1], max(times), elapsed)), flush=True)
    edge = 4  # WMSZ_TOPLEFT
    post(handle, 0x231, 0, 0)
    for delta in (45, 80, 0):
        rect = wintypes.RECT(10 + delta, 10 + delta, 10 + width, 10 + height)
        post(handle, 0x8100, width - delta, height - delta)
        root.update()
    post(handle, 0x232, 0, 0)
    root.update()
    assert root.geometry() == f"{width}x{height}+10+10", root.geometry()
    assert root._resize_cover is None
    controls.RemoveWindowSubclass(handle, step, 2)
    root.destroy()
    store.close()


if __name__ == "__main__":
    main()
