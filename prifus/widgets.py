import tkinter as tk
from dataclasses import dataclass
from tkinter import font, ttk

from .controls import rounded_box
from .model import UNKNOWN, format_amount, relative_date
from .theme import BORDER, DIM, GOLD, MUTED, SELECTED, SUNKEN, TABLE_ROW, TEXT


class ReadingHint:
    def __init__(self, widget, caption=""):
        self.date = None
        self.popup = None
        self.caption = caption
        widget.bind("<Enter>", self.show)
        widget.bind("<Leave>", self.hide)
        widget.bind("<Unmap>", self.hide)
        widget.bind("<Destroy>", self.hide)

    def show(self, event):
        self.hide()
        widget = event.widget
        self.popup = tk.Toplevel(widget)
        self.popup.overrideredirect(True)
        self.popup.geometry(f"+{widget.winfo_rootx()}+{widget.winfo_rooty() + widget.winfo_height() + 4}")
        date = relative_date(self.date)
        text = f"{self.caption}, {date[0].lower()}{date[1:]}" if self.caption else date
        tk.Label(self.popup, text=text, background="#000000",
                 foreground="#ffffff", padx=8, pady=4).pack()

    def hide(self, _event=None):
        if self.popup:
            self.popup.destroy()
            self.popup = None


class MoneyLabel(ttk.Label):
    def __init__(self, parent, symbol, *, hint_caption="", **options):
        super().__init__(parent, compound="right", **options)
        self.symbol = symbol
        self.hint = ReadingHint(self, hint_caption)
        self.displayed_amount = None

    def show(self, amount, *, prefix="", empty=UNKNOWN, signed=False, date=None, style=None):
        if self.hint.date != date:
            self.hint.hide()
            self.hint.date = date
        display = amount, prefix, empty, signed, style
        if self.displayed_amount == display:
            return
        if amount is None:
            text, image = empty, ""
        else:
            sign = "+" if signed and amount > 0 else ""
            text, image = f"{prefix}{sign}{format_amount(amount)}\u2009", self.symbol
        if style is None:
            self.configure(text=text, image=image)
        else:
            self.configure(text=text, image=image, style=style)
        self.displayed_amount = display


@dataclass(frozen=True)
class Amount:
    value: object = None
    note: str = ""
    empty: str = UNKNOWN
    market: bool = False
    date: str | None = None


class TableScrollbar(tk.Canvas):
    def __init__(self, parent, move, *, top=0):
        super().__init__(parent, background=SUNKEN, highlightthickness=0, width=13, takefocus=False)
        self.move = move
        self.top = top
        self.first, self.last = 0.0, 1.0
        self.drag_origin = 0
        self.bind("<Configure>", self.draw)
        self.bind("<Button-1>", self.grab_thumb)
        self.bind("<B1-Motion>", self.drag_thumb)

    def set(self, first, last):
        limits = float(first), float(last)
        if (self.first, self.last) != limits:
            self.first, self.last = limits
            self.draw()

    def thumb(self):
        space = max(0, self.winfo_height() - self.top - 3)
        visible = self.last - self.first
        size = min(space, max(19, round(space * visible)))
        travel = space - size
        position = self.top + round(travel * self.first / max(1e-9, 1 - visible))
        return position, size, travel

    def grab_thumb(self, event):
        y, size, _ = self.thumb()
        self.drag_origin = event.y - y if y <= event.y <= y + size else size // 2
        self.drag_thumb(event)

    def drag_thumb(self, event):
        _, _, travel = self.thumb()
        if travel > 0:
            fraction = (event.y - self.top - self.drag_origin) / travel
            self.move(max(0, min(1, fraction)) * (1 - (self.last - self.first)))

    def draw(self, _event=None):
        self.delete("all")
        if self.last - self.first < 1:
            top, size, _ = self.thumb()
            if size > 6:
                self.create_rectangle(5, self.top, 11, self.winfo_height() - 3, fill="#282422", outline="")
                self.create_line(8, top + 3, 8, top + size - 3, fill="#96887e", width=5, capstyle="round")


class ScrollTable(ttk.Frame):
    def __init__(self, parent, headings, *, stretch=1):
        super().__init__(parent, style="Inset.TFrame")
        self.headings = headings
        body_font = font.nametofont("TkDefaultFont", root=parent)
        self.text_font = font.Font(root=parent, family=body_font.actual("family"), size=9)
        self.header_height = body_font.metrics("linespace") + 16
        self.canvas = tk.Canvas(self, background=SUNKEN, highlightthickness=0, height=48, yscrollincrement=1)
        self.track = TableScrollbar(self, self.canvas.yview_moveto, top=self.header_height)
        self.canvas.configure(yscrollcommand=self.track.set)
        self.track.pack(side="right", fill="y")
        self.header = tk.Canvas(self, background=SUNKEN, highlightthickness=0, height=self.header_height)
        self.header.pack(fill="x")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = ttk.Frame(self.canvas, style="Inset.TFrame")
        self.content = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.canvas.bind("<Configure>", self.resize)
        self.body.bind("<Configure>", self.layout)
        for column, heading in enumerate(headings):
            self.body.columnconfigure(column, minsize=self.text_font.measure(heading) + 18)
        self.body.columnconfigure(0, minsize=42)
        self.body.columnconfigure(stretch, weight=1)
        self.rows = []
        self.backdrops = {}
        self.heading_job = None
        for widget in (self.canvas, self.track, self.header):
            widget.bind("<MouseWheel>", self.wheel)

    def resize(self, event):
        self.canvas.itemconfigure(self.content, width=event.width)
        self.queue_headings()

    def layout(self, _event):
        self.canvas.configure(scrollregion=self.canvas.bbox(self.content))
        self.queue_headings()

    def queue_headings(self):
        if self.heading_job is None:
            self.heading_job = self.after_idle(self.draw_headings)

    def draw_headings(self):
        self.heading_job = None
        self.header.delete("all")
        for column, heading in enumerate(self.headings):
            x, _, width, _ = self.body.grid_bbox(column, 0)
            align = "w" if column < 2 else "e" if heading in {"Requis", "Prix", "Prix du craft"} else "center"
            edge = x + 7 if align == "w" else x + width - 7 if align == "e" else x + width / 2
            self.header.create_text(edge, self.header_height // 2, text=heading, anchor=align,
                                    fill=MUTED, font=self.text_font)
        self.header.create_line(2, self.header_height - 1, self.header.winfo_width() - 3,
                                self.header_height - 1, fill=BORDER)

    def add(self, widget, row, column, sticky="w"):
        if row not in self.backdrops:
            backdrop = tk.Canvas(self.body, background=SUNKEN, highlightthickness=0, width=1, height=1)
            backdrop.grid(row=row, column=0, columnspan=len(self.headings), sticky="nsew", padx=(1, 2), pady=(1, 4))
            backdrop.tk.call("lower", backdrop._w)
            backdrop.bind("<Configure>", self.draw_backdrop)
            backdrop.bind("<MouseWheel>", self.wheel)
            self.backdrops[row] = backdrop
            self.body.rowconfigure(row, minsize=46)
        widget.grid(row=row, column=column, sticky=sticky, padx=7, pady=(5, 8))
        widget.bind("<Configure>", lambda _: self.queue_headings(), add="+")
        widget.bind("<MouseWheel>", self.wheel, add="+")
        self.rows.append(widget)
        return widget

    def draw_backdrop(self, event):
        event.widget.delete("all")
        rounded_box(event.widget, 0, 0, event.width, event.height, fill=TABLE_ROW)
        self.queue_headings()

    def clear(self):
        for widget in self.rows:
            widget.destroy()
        for row, backdrop in self.backdrops.items():
            backdrop.destroy()
            self.body.rowconfigure(row, minsize=0)
        self.rows.clear()
        self.backdrops.clear()
        self.canvas.yview_moveto(0)

    def wheel(self, event):
        self.canvas.yview_scroll(-round(event.delta / 120 * 92), "units")
        return "break"


@dataclass(frozen=True)
class Row:
    name: str
    icon: object
    cells: tuple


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
        self.pointer = None
        self.badge_regions = []
        self.price_regions = []
        self.offset = 0
        self.pending = False
        self.canvas = tk.Canvas(self, background=SUNKEN, highlightthickness=0, takefocus=True)
        family = font.nametofont("TkDefaultFont", root=parent).actual("family")
        self.body_font = font.Font(root=parent, family=family, size=10)
        self.price_font = font.Font(root=parent, family=family, size=10)
        self.market_font = font.Font(root=parent, family=family, size=11)
        self.small_font = font.Font(root=parent, family=family, size=9)
        self.row_height = max(46, self.body_font.metrics("linespace") * 2 + 9)
        self.header_height = self.body_font.metrics("linespace") + 16
        self.track = TableScrollbar(self, self.scroll_to, top=self.header_height)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.track.pack(side="right", fill="y")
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
        self.pointer = event.x, event.y
        row = self.row_at(event.y)
        if row != self.hover:
            self.hover = row
            self.canvas.configure(cursor="hand2" if row is not None else "")
            self.refresh()
        self.draw_tooltip()

    def leave(self, _event):
        self.hover = None
        self.pointer = None
        self.canvas.delete("tooltip")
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

    def scroll_to(self, fraction):
        self.offset = round(len(self.rows) * self.row_height * fraction)
        self.hover = None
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
        self.badge_regions.clear()
        self.price_regions.clear()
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
            fill = SELECTED if active else "#49403a" if key == self.hover else TABLE_ROW
            rounded_box(canvas, 1, y + 1, width - 2, y + self.row_height - 5, fill=fill)
            if row.icon:
                canvas.create_image(24, center, image=row.icon)
            fore = GOLD if active else TEXT
            canvas.create_text(47, center, text=self.fit(row.name, name_limit - 56, self.body_font),
                               anchor="w", fill=fore, font=self.body_font)
            for value, edge, left in zip(row.cells, reversed(edges[:-1]), reversed(edges[1:])):
                if isinstance(value, Amount):
                    self.draw_amount(value, edge, center)
                    self.price_regions.append((left, edge, y, y + self.row_height - 5, value.date, True))
                elif isinstance(value, tuple):
                    for index, (caption, badge) in enumerate(reversed(value)):
                        x = edge - 11 - 25 * index
                        canvas.create_image(x, center, image=badge)
                        self.badge_regions.append((x - 11, x + 11, center - 11, center + 11, caption, False))
                else:
                    canvas.create_text(edge, center, text=value, anchor="e", fill=MUTED, font=self.small_font)
            y += self.row_height

        canvas.create_rectangle(0, 0, width, self.header_height, fill=SUNKEN, outline="")
        canvas.create_text(13, self.header_height // 2, text=self.name_heading, anchor="w",
                           fill=MUTED, font=self.small_font)
        for (label, _), edge in zip(self.columns, reversed(edges[:-1])):
            canvas.create_text(edge, self.header_height // 2, text=label, anchor="e", fill=MUTED, font=self.small_font)
        canvas.create_line(2, self.header_height - 1, width - 3, self.header_height - 1, fill=BORDER)
        total = max(1, len(self.rows) * self.row_height)
        self.track.set(self.offset / total, min(1, (self.offset + self.viewport()) / total))
        self.draw_tooltip()

    def draw_tooltip(self):
        canvas = self.canvas
        canvas.delete("tooltip")
        if not self.pointer:
            return
        x, y = self.pointer
        if y < self.header_height:
            return
        for left, right, top, bottom, value, is_price in (*self.badge_regions, *self.price_regions):
            if left <= x <= right and top <= y <= bottom:
                caption = relative_date(value) if is_price else value
                width = self.body_font.measure(caption) + 18
                anchor = min(max((left + right - width) / 2, 1), canvas.winfo_width() - width - 1)
                height = self.body_font.metrics("linespace") + 12
                y = max(1, top - height - 4)
                rounded_box(canvas, anchor, y, anchor + width, y + height, radius=5, fill="#000000", tags="tooltip")
                canvas.create_text(anchor + 9, y + height / 2, text=caption, font=self.body_font,
                                   anchor="w", fill="#ffffff", tags="tooltip")
                return

    def draw_amount(self, amount, edge, y):
        canvas = self.canvas
        if amount.value is None:
            canvas.create_text(edge, y, text=amount.empty, anchor="e", fill=DIM, font=self.small_font)
            return
        baseline = y - 7 if amount.note else y
        width = self.symbol.width()
        canvas.create_image(edge - width / 2, baseline + 1, image=self.symbol)
        canvas.create_text(edge - width - 3, baseline, text=format_amount(amount.value), anchor="e",
                           fill=GOLD if amount.market else "#b7b7b7",
                           font=self.market_font if amount.market else self.price_font)
        if amount.note:
            canvas.create_text(edge, y + 9, text=amount.note, anchor="e", fill=MUTED, font=self.small_font)
