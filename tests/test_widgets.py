import tkinter as tk
import unittest
from types import SimpleNamespace
from tkinter import ttk

from prifus.widgets import Amount, RowPrices, RowTitle, ViewportTable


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
        symbol = tk.PhotoImage(master=root, width=12, height=12)

        def make_row(table, row):
            cells = [
                ttk.Label(table.body), RowTitle(table.body, table.title_font, 165),
                RowPrices(table.body, symbol, table.title_font, table.text_font),
                RowPrices(table.body, symbol, table.title_font, table.text_font),
                ttk.Label(table.body), ttk.Label(table.body),
            ]
            return [table.add(cell, row, column, anchor)
                    for column, (cell, anchor) in enumerate(zip(cells, ("w", "w", "e", "e", "", "")))]

        def render_row(table, cells, values):
            cells[1].show(values[0])
            cells[2].show(Amount(values[1], market=True))
            cells[3].show(Amount(3_247_552, market=True))
            for cell, value in zip(cells[4:], values[2:]):
                cell.configure(text=value)

        table = ViewportTable(root, headings, make_row, render_row)
        table.pack(fill="both", expand=True)
        table.set_rows([
            (title, price, "Il y a 11 min", "☐")
            for title, price in (
                ("Anneau", 2_899_999),
                ("Amulette de Shokkoth longue", 2_899_999),
                ("Cape", 1_000),
                ("Objet extrêmement long avec un sous-titre", 15_000),
                ("Objet après défilement", 25_000_000),
                ("Autre objet après défilement", 100_000_000),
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

    def test_scrolling_replaces_the_title_and_both_amounts_on_the_same_canvas(self):
        root = self.create_root(520, 300)
        symbol = tk.PhotoImage(master=root, width=12, height=12)

        def make_row(table, row):
            table.add(ttk.Label(table.body), row, 0)
            title = table.add(RowTitle(table.body, table.title_font, 190), row, 1)
            price = table.add(RowPrices(table.body, symbol, table.title_font, table.text_font), row, 2, "e")
            return title, price

        def render_row(_table, controls, index):
            title, price = controls
            title.show("Peau de Trithon" if index % 2 else "Ingrédient avec un nom plus long sur deux lignes")
            alternative = None if index % 2 else Amount(130)
            price.show(Amount(125 + index), alternative)

        table = ViewportTable(root, ("", "Ingrédient", "Prix"), make_row, render_row)
        table.pack(fill="both", expand=True)
        table.set_rows(tuple(range(100)))
        root.update()

        title, price = table.slots[0].controls
        title_items, price_items = title.find_all(), price.find_all()
        price_geometry = price.winfo_geometry()
        self.assertEqual(len(title_items), 1)
        self.assertEqual(len(price_items), 4)
        self.assertEqual(price.itemcget(price_items[2], "text"), "130")
        self.assertEqual(price.itemcget(price_items[2], "state"), "normal")

        for offset in (10, 52, 4, 17):
            table.set_offset(offset)
        root.update_idletasks()
        self.assertEqual(title.find_all(), title_items)
        self.assertEqual(price.find_all(), price_items)
        self.assertEqual(price.winfo_geometry(), price_geometry)
        self.assertEqual(title.itemcget(title_items[0], "text"), "Peau de Trithon")
        self.assertEqual(price.itemcget(price_items[0], "text"), "142")
        self.assertEqual(price.coords(price_items[0])[1], price.winfo_height() / 2)
        self.assertEqual(price.itemcget(price_items[2], "state"), "hidden")
        self.assertEqual(price.itemcget(price_items[3], "state"), "hidden")

        table.set_offset(18)
        root.update_idletasks()
        self.assertEqual(price.find_all(), price_items)
        self.assertEqual(price.winfo_geometry(), price_geometry)
        self.assertEqual(price.itemcget(price_items[0], "text"), "143")
        self.assertEqual(price.itemcget(price_items[2], "text"), "130")
        self.assertEqual(price.itemcget(price_items[2], "state"), "normal")


if __name__ == "__main__":
    unittest.main()
