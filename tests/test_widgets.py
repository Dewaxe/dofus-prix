import tkinter as tk
import unittest
from types import SimpleNamespace
from tkinter import ttk

from prifus.widgets import ViewportTable


class ViewportTableTest(unittest.TestCase):
    def test_rapid_scroll_changes_content_without_moving_row_windows(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.addCleanup(root.destroy)
        root.geometry("360x310+10000+10000")

        def make_row(table, row):
            table.add(ttk.Label(table.body), row, 0)
            return table.add(ttk.Label(table.body), row, 1)

        def render_row(_table, label, value):
            label.configure(text=str(value))

        table = ViewportTable(root, ("", "Objet"), make_row, render_row)
        table.pack(fill="both", expand=True)
        table.set_rows(tuple(range(100)))
        root.update()
        slots = tuple(table.slots)
        positions = [table.canvas.coords(slot.window) for slot in slots]
        page = len(table.indices)
        self.assertGreater(page, 1)

        def verify_page(first):
            self.assertEqual(tuple(table.slots), slots)
            self.assertEqual(table.canvas.canvasy(0), 0)
            self.assertEqual([table.canvas.coords(slot.window) for slot in slots], positions)
            self.assertEqual(list(table.indices.values()), list(range(first, first + page)))
            self.assertEqual([int(slot.controls.cget("text")) for slot in slots], list(range(first, first + page)))

        for _ in range(12):
            table.wheel(SimpleNamespace(delta=-120))
        root.update_idletasks()
        verify_page(24)

        for fraction in (0.25, 0.8, 0.1, 1):
            table.track.move(fraction)
        root.update_idletasks()
        verify_page(100 - page)
        self.assertEqual(table.track.last, 1.0)


if __name__ == "__main__":
    unittest.main()
