import tkinter as tk
from dataclasses import dataclass
from tkinter import font, ttk

from .model import format_amount
from .theme import BORDER, DIM, GOLD, MUTED, SELECTED, SUNKEN, TEXT


def kama_icon(root):
    image = tk.PhotoImage(master=root, width=14, height=14)
    pattern = (
        "..............",
        "..##.....##...",
        "..##....##....",
        "..##...##.....",
        ".##########...",
        "..#######.....",
        "..#####.......",
        ".##########...",
        "..##...##.....",
        "..##....##....",
        "..##.....##...",
        "..##......##..",
        "..............",
    )
    for y, row in enumerate(pattern):
        for x, pixel in enumerate(row):
            if pixel == "#":
                image.put("#ffd064" if y < 7 else "#e7a839", (x, y))
    return image


class MoneyLabel(ttk.Label):
    def __init__(self, parent, symbol, **options):
        super().__init__(parent, compound="right", **options)
        self.symbol = symbol

    def show(self, amount, *, prefix="", empty="—"):
        if amount is None:
            self.configure(text=empty, image="")
        else:
            self.configure(text=f"{prefix}{format_amount(amount)}  ", image=self.symbol)


@dataclass(frozen=True)
class Amount:
    value: object = None
    note: str = ""
    empty: str = "—"


@dataclass(frozen=True)
class Row:
    name: str
    icon: object
    cells: tuple
    badges: str = ""


class RowList(ttk.Frame):
    """Draw the visible rows only, including when the catalogue has thousands of objects."""

    def __init__(self, parent, columns, render, symbol, *, name_heading="Nom", open_item=None, select_item=None):
        super().__init__(parent, style="Inset.TFrame")
        self.columns = columns
        self.render = render
        self.symbol = symbol
        self.name_heading = name_heading
        self.open_item = open_item
        self.select_item = select_item
        self.rows = []
        self.selected = None
        self.hover = None
        self.offset = 0
        self.pending = False
        self.drag_origin = 0
        self.canvas = tk.Canvas(self, background=SUNKEN, highlightthickness=0, takefocus=True)
        self.track = tk.Canvas(self, background=SUNKEN, highlightthickness=0, width=13, takefocus=False)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.track.pack(side="right", fill="y")
        family = font.nametofont("TkDefaultFont", root=parent).actual("family")
        self.body_font = font.Font(root=parent, family=family, size=10)
        self.price_font = font.Font(root=parent, family=family, size=10, weight="bold")
        self.small_font = font.Font(root=parent, family=family, size=9)
        self.badge_font = font.Font(root=parent, family="Segoe UI Symbol", size=12)
        self.row_height = max(46, self.body_font.metrics("linespace") * 2 + 9)
        self.header_height = self.body_font.metrics("linespace") + 16
        self.canvas.bind("<Configure>", self.refresh)
        self.canvas.bind("<Map>", self.refresh)
        self.canvas.bind("<Motion>", self.move)
        self.canvas.bind("<Leave>", self.leave)
        self.canvas.bind("<Button-1>", self.click)
        self.canvas.bind("<Double-Button-1>", self.activate)
        self.canvas.bind("<Return>", self.activate)
        self.canvas.bind("<Up>", lambda _: self.step(-1))
        self.canvas.bind("<Down>", lambda _: self.step(1))
        self.canvas.bind("<Prior>", lambda _: self.step(-self.visible_count()))
        self.canvas.bind("<Next>", lambda _: self.step(self.visible_count()))
        self.canvas.bind("<Home>", lambda _: self.keyboard_select(0))
        self.canvas.bind("<End>", lambda _: self.keyboard_select(len(self.rows) - 1))
        self.canvas.bind("<FocusIn>", self.refresh)
        self.canvas.bind("<FocusOut>", self.refresh)
        self.track.bind("<Button-1>", self.grab_thumb)
        self.track.bind("<B1-Motion>", self.drag_thumb)
        for widget in (self.canvas, self.track):
            widget.bind("<MouseWheel>", self.wheel)

    def set_rows(self, rows, *, reset=False):
        self.rows = rows
        if reset:
            self.selected = None
            self.offset = 0
        elif self.selected not in rows:
            self.selected = None
        self.hover = None
        self.refresh()

    def select(self, row, *, reveal=False, notify=False):
        self.selected = row
        if reveal and row is not None:
            pixel = self.rows.index(row) * self.row_height
            if pixel < self.offset:
                self.offset = pixel
            elif pixel + self.row_height > self.offset + self.viewport():
                self.offset = pixel + self.row_height - self.viewport()
        if notify and self.select_item:
            self.select_item(row)
        self.refresh()

    def viewport(self):
        return max(1, self.canvas.winfo_height() - self.header_height)

    def visible_count(self):
        return max(1, self.viewport() // self.row_height)

    def max_offset(self):
        return max(0, len(self.rows) * self.row_height - self.viewport())

    def wheel(self, event):
        self.offset = max(0, self.offset - round(event.delta / 120 * self.row_height * 2))
        self.hover = None
        self.refresh()
        return "break"

    def row_at(self, y):
        if y >= self.header_height:
            index = (y - self.header_height + self.offset) // self.row_height
            if 0 <= index < len(self.rows):
                return self.rows[index]
        return None

    def move(self, event):
        row = self.row_at(event.y)
        if row != self.hover:
            self.hover = row
            self.canvas.configure(cursor="hand2" if row is not None else "")
            self.refresh()

    def leave(self, _event):
        self.hover = None
        self.refresh()

    def click(self, event):
        self.canvas.focus_set()
        row = self.row_at(event.y)
        if row is not None:
            self.select(row, notify=True)

    def activate(self, event):
        row = self.selected if event.type == tk.EventType.KeyPress else self.row_at(event.y)
        if row is not None and self.open_item:
            self.open_item(row)

    def step(self, delta):
        start = self.rows.index(self.selected) if self.selected in self.rows else -1
        self.keyboard_select(start + delta)
        return "break"

    def keyboard_select(self, index):
        if self.rows:
            self.select(self.rows[max(0, min(len(self.rows) - 1, index))], reveal=True, notify=True)
        return "break"

    def thumb(self):
        space = self.viewport() - 3
        total = len(self.rows) * self.row_height
        size = min(space, max(19, round(space * self.viewport() / max(1, total))))
        travel = space - size
        position = self.header_height + round(travel * self.offset / max(1, self.max_offset()))
        return position, size, travel

    def grab_thumb(self, event):
        y, size, _ = self.thumb()
        self.drag_origin = event.y - y if y <= event.y <= y + size else size // 2
        self.drag_thumb(event)

    def drag_thumb(self, event):
        _, _, travel = self.thumb()
        if travel > 0:
            fraction = (event.y - self.header_height - self.drag_origin) / travel
            self.offset = round(self.max_offset() * max(0, min(1, fraction)))
            self.refresh()

    def refresh(self, _event=None):
        if not self.pending:
            self.pending = True
            self.after_idle(self.draw)

    def fit(self, text, pixels, typeface):
        if typeface.measure(text) <= pixels:
            return text
        while text and typeface.measure(text + "…") > pixels:
            text = text[:-1]
        return text + "…"

    def draw(self):
        self.pending = False
        if not self.canvas.winfo_ismapped():
            return
        canvas = self.canvas
        canvas.delete("all")
        self.track.delete("all")
        self.offset = max(0, min(self.offset, self.max_offset()))
        width = canvas.winfo_width()
        y = self.header_height - self.offset % self.row_height
        start = self.offset // self.row_height
        edges = [width - 11]
        for _, column_width in reversed(self.columns):
            edges.append(edges[-1] - column_width)
        name_limit = edges[-1]
        for key in self.rows[start:start + self.visible_count() + 2]:
            row = self.render(key)
            center = y + (self.row_height - 5) // 2
            active = key == self.selected
            fill = SELECTED if active else "#49403a" if key == self.hover else "#353230"
            border = "#b88a55" if active else "#48423e"
            canvas.create_rectangle(1, y + 1, width - 2, y + self.row_height - 5, fill=fill, outline=border)
            if active and canvas.focus_get() == canvas:
                canvas.create_line(3, y + 4, 3, y + self.row_height - 8, fill=GOLD, width=2)
            if row.icon:
                canvas.create_image(24, center, image=row.icon)
            fore = GOLD if active else TEXT
            badge_width = self.badge_font.measure(row.badges) + 10 if row.badges else 0
            canvas.create_text(47, center, text=self.fit(row.name, name_limit - 56 - badge_width, self.body_font),
                               anchor="w", fill=fore, font=self.body_font)
            if row.badges:
                canvas.create_text(name_limit - 9, center, text=row.badges, anchor="e", fill=MUTED, font=self.badge_font)
            for value, edge in zip(row.cells, reversed(edges[:-1])):
                if isinstance(value, Amount):
                    self.draw_amount(value, edge, center)
                else:
                    canvas.create_text(edge, center, text=value, anchor="e", fill=MUTED, font=self.small_font)
            y += self.row_height

        canvas.create_rectangle(0, 0, width, self.header_height, fill=SUNKEN, outline="")
        canvas.create_text(13, self.header_height // 2, text=self.name_heading, anchor="w",
                           fill=MUTED, font=self.small_font)
        for (label, _), edge in zip(self.columns, reversed(edges[:-1])):
            canvas.create_text(edge, self.header_height // 2, text=label, anchor="e", fill=MUTED, font=self.small_font)
        canvas.create_line(2, self.header_height - 1, width - 3, self.header_height - 1, fill=BORDER)
        if self.max_offset():
            top, size, _ = self.thumb()
            self.track.create_rectangle(5, self.header_height, 11, self.track.winfo_height() - 3,
                                        fill="#282422", outline="")
            self.track.create_line(8, top + 3, 8, top + size - 3, fill="#96887e", width=5, capstyle="round")

    def draw_amount(self, amount, edge, y):
        canvas = self.canvas
        if amount.value is None:
            canvas.create_text(edge, y, text=amount.empty, anchor="e", fill=DIM, font=self.small_font)
            return
        baseline = y - 7 if amount.note else y
        canvas.create_image(edge - 7, baseline, image=self.symbol)
        canvas.create_text(edge - 18, baseline, text=format_amount(amount.value), anchor="e",
                           fill=TEXT, font=self.price_font)
        if amount.note:
            canvas.create_text(edge, y + 9, text=amount.note, anchor="e", fill=MUTED, font=self.small_font)
