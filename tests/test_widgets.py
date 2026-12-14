import tkinter as tk
import unittest
from types import SimpleNamespace
from tkinter import ttk

from prifus.widgets import ViewportTable


class ViewportTableTest(unittest.TestCase):
    def create_root(self, width, height):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.addCleanup(root.destroy)
        root.geometry(f"{width}x{height}+10000+10000")
        return root

    def test_rapid_scroll_changes_content_without_moving_row_windows(self):
        root = self.create_root(360, 310)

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

    def test_favorite_columns_share_header_alignment_at_different_widths(self):
        root = self.create_root(520, 300)
        headings = ("", "Objet", "Prix", "Prix du craft", "Dernière lecture", "Exclure")

        def make_row(table, row):
            return [
                table.add(ttk.Label(table.body, wraplength=165 if column == 1 else 0), row, column, anchor)
                for column, anchor in enumerate(("w", "w", "e", "e", "", ""))
            ]

        def render_row(table, cells, values):
            table.set_title(cells[1], values[0])
            for cell, value in zip(cells[2:], values[1:]):
                cell.configure(text=value)

        table = ViewportTable(root, headings, make_row, render_row, fixed_columns=True)
        table.pack(fill="both", expand=True)
        table.set_rows([
            (title, price, "3 247 552 K", "Il y a 11 min", "☐")
            for title, price in (
                ("Anneau", "2 899 999 K"),
                ("Amulette de Shokkoth longue", "2 899 999 K"),
                ("Cape", "1 000 K"),
                ("Objet extrêmement long avec un sous-titre", "15 000 K"),
                ("Objet après défilement", "25 000 000 K"),
                ("Autre objet après défilement", "100 000 000 K"),
            )
        ])
        root.update()

        def verify_columns():
            headers = table.header.find_all()
            for slot in table.slots[:len(table.indices)]:
                for column, cell in enumerate(slot.cells[1:], 1):
                    edge = cell.winfo_x()
                    if column in (2, 3):
                        edge += cell.winfo_width()
                    elif column in (4, 5):
                        edge += cell.winfo_width() / 2
                    self.assertAlmostEqual(edge, table.header.coords(headers[column])[0], delta=1)

        verify_columns()
        table.track.move(1)
        root.update_idletasks()
        self.assertGreater(table.track.first, 0)
        verify_columns()
        root.geometry("700x360+10000+10000")
        root.update()
        verify_columns()


if __name__ == "__main__":
    unittest.main()
