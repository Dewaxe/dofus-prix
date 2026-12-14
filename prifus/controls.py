import tkinter as tk
from tkinter import font, ttk

from .assets import blend, rounded_image
from .theme import BORDER, DIM, MUTED, SUNKEN, SURFACE, TEXT, WINE


HEADER_STOPS = (
    (0, "#522C31"), (.1, "#592E35"), (.25, "#783640"), (.4, "#933B49"),
    (.5, "#A4404F"),
)
HEADER_TOP = ((0, "#75575B"), (.5, "#B76672"))
HEADER_BOTTOM = ((0, "#893945"), (.5, "#B84456"))


def header_gradient(master, width, height):
    def row(stops):
        colors = []
        index = 0
        for x in range((width + 1) // 2):
            position = x / (width - 1)
            while position > stops[index + 1][0]:
                index += 1
            left, start = stops[index]
            right, end = stops[index + 1]
            colors.append(blend(start, end, (position - left) / (right - left)))
        return "{" + " ".join(colors + colors[:width // 2][::-1]) + "}"

    image = tk.PhotoImage(master=master, width=width, height=height)
    image.put(f"{row(HEADER_TOP)} {row(HEADER_STOPS)}")
    image.tk.call(image, "copy", image, "-from", 0, 1, width, 2, "-to", 0, 1, width, height - 1)
    image.put(row(HEADER_BOTTOM), to=(0, height - 1))
    return image


def rounded_box(canvas, left, top, right, bottom, radius=3, **options):
    radius = max(0, min(radius, (right - left) / 2, (bottom - top) / 2))
    options.setdefault("outline", "")
    return canvas.create_polygon(
        left, top + radius, left, top + radius, left, top, left + radius, top,
        left + radius, top, right - radius, top, right - radius, top, right, top,
        right, top + radius, right, top + radius, right, bottom - radius, right, bottom - radius,
        right, bottom, right - radius, bottom, right - radius, bottom,
        left + radius, bottom, left + radius, bottom, left, bottom, left, bottom - radius,
        left, bottom - radius, smooth=True, splinesteps=8, **options,
    )


def tracked_width(typeface, text, spacing):
    return sum(typeface.measure(letter) for letter in text) + max(0, len(text) - 1) * spacing


def tracked_text(canvas, x, y, text, typeface, spacing, color):
    for letter in text:
        canvas.create_text(x, y, text=letter, font=typeface, anchor="w", fill=color)
        x += typeface.measure(letter) + spacing


class GameButton(tk.Canvas):
    def __init__(self, parent, text, command, *, primary=False, image=None, background=SURFACE,
                 width=None, flat=False, icon_offset=0):
        if width is None:
            width = image.width() + 13 if image else 32
        super().__init__(parent, width=width, height=35 if flat else 32, background=background,
                         borderwidth=0, highlightthickness=0, takefocus=True)
        self.command = command
        self.primary = primary
        self.image = image
        self.flat = flat
        self.icon_offset = icon_offset
        self.font = font.Font(root=parent, family="Montserrat ExtraBold", size=-11)
        self.enabled = True
        self.hover = False
        self.pressed = False
        self.surface_key = None
        self.backdrop = None
        self.set_label(text)
        self.bind("<Configure>", self.draw)
        self.bind("<FocusIn>", self.draw)
        self.bind("<FocusOut>", self.draw)
        self.bind("<Enter>", self.enter)
        self.bind("<Leave>", self.leave)
        self.bind("<ButtonPress-1>", self.press)
        self.bind("<ButtonRelease-1>", self.release)
        self.bind("<Return>", self.keyboard)
        self.bind("<space>", self.keyboard)

    def set_label(self, text, *, primary=None):
        self.text = text.upper()
        if primary is not None:
            self.primary = primary
        self.label_width = tracked_width(self.font, self.text, 0)
        if not self.flat:
            icon_width = self.image.width() + (7 if self.text else 0) if self.image else 0
            self.configure(width=self.label_width + icon_width + 44)
        self.draw()

    def set_enabled(self, enabled):
        self.enabled = enabled
        if not enabled:
            self.pressed = False
        self.configure(cursor="hand2" if enabled else "", takefocus=enabled)
        self.draw()

    def enter(self, _event):
        self.hover = True
        self.configure(cursor="hand2" if self.enabled else "")
        self.draw()

    def leave(self, _event):
        self.hover = False
        self.draw()

    def press(self, _event):
        if self.enabled:
            self.pressed = True
            self.focus_set()
            self.draw()

    def release(self, event):
        pressed = self.pressed
        self.pressed = False
        self.draw()
        if pressed and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            return self.invoke()

    def keyboard(self, _event):
        self.invoke()
        return "break"

    def invoke(self):
        if self.enabled:
            return self.command()

    def draw(self, _event=None):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 7 or height < 7:
            return
        if self.backdrop is not None:
            image, x, y = self.backdrop
            self.create_image(-x, -y, anchor="nw", image=image)
        light, dark, edge, label = (
            ("#af8452", "#976936", "#c5a176", "#ffffff") if self.primary
            else ("#52504f", "#41403f", "#716b67", "#dddddd")
        )
        down = self.enabled and self.pressed and self.hover
        if not self.enabled:
            light, dark, edge, label = "#433d38", "#3b3632", "#4c4540", DIM
        elif down:
            light, dark, edge = dark, blend(dark, "#211710", .22), blend(edge, dark, .38)
        elif self.hover:
            light, dark = blend(light, "#ffe4be", .13), blend(dark, "#ffe4be", .10)
        elif self.focus_get() == self:
            light = blend(light, "#e0d4c8", .08)

        offset = 2 if down else 0
        if not self.flat:
            surface_key = width, height, light, dark, edge
            if self.surface_key != surface_key:
                self.shadow = rounded_image(self, width - 2, height - 4, 5, "#131110")
                self.edge = rounded_image(self, width - 2, height - 4, 5, edge)
                self.face = rounded_image(self, width - 4, height - 6, 4, light, bottom=dark)
                self.surface_key = surface_key
            self.create_image(1, 3, anchor="nw", image=self.shadow)
            self.create_image(1, 1 + offset, anchor="nw", image=self.edge)
            self.create_image(2, 2 + offset, anchor="nw", image=self.face)
        elif self.enabled and (self.hover or self.focus_get() == self):
            background = self.cget("background")
            if self.backdrop is not None:
                rgb = image.get(x + width // 2, y + height // 2)
                background = "#%02x%02x%02x" % rgb
            fill = blend(background, "#211710" if down else "#ffe4be", .27 if down else .13)
            surface_key = width, height, fill
            if self.surface_key != surface_key:
                self.face = rounded_image(self, width - 4, height - 6, 5, fill)
                self.surface_key = surface_key
            self.create_image(2, 3, anchor="nw", image=self.face)
        middle = (height // 2 if self.flat else (height - 2) // 2) + offset
        x = (width - self.label_width) / 2
        if self.image:
            image_width = self.image.width()
            gap = 7 if self.text else 0
            x -= (image_width + gap) / 2
            self.create_image(x, middle + self.icon_offset, anchor="w", image=self.image)
            x += image_width + gap
        tracked_text(self, x, middle + 1, self.text, self.font, 0, "#201814")
        tracked_text(self, x, middle, self.text, self.font, 0, label)


class Tabs(tk.Canvas):
    def __init__(self, parent, labels, select):
        super().__init__(parent, height=44, background="#252323", borderwidth=0, highlightthickness=0, takefocus=True)
        self.labels = tuple(labels)
        self.select = select
        self.active = self.labels[0]
        self.hover = None
        self.font = font.Font(root=parent, family="Montserrat SemiBold", size=-14)
        self.widths = [tracked_width(self.font, label.upper(), 1.5) + 52 for label in self.labels]
        self.bind("<Configure>", self.draw)
        self.bind("<Motion>", self.move)
        self.bind("<Leave>", self.leave)
        self.bind("<Button-1>", self.click)
        self.bind("<Left>", lambda _: self.step(-1))
        self.bind("<Right>", lambda _: self.step(1))
        self.bind("<FocusIn>", self.draw)
        self.bind("<FocusOut>", self.draw)

    def set_active(self, label):
        self.active = label
        self.draw()

    def slots(self):
        left = (self.winfo_width() - sum(self.widths)) / 2
        for label, width in zip(self.labels, self.widths):
            yield label, left, left + width
            left += width

    def at(self, x):
        return next((label for label, left, right in self.slots() if left <= x < right), None)

    def move(self, event):
        hover = self.at(event.x)
        if hover == self.hover:
            return
        self.hover = hover
        self.configure(cursor="hand2" if self.hover else "")
        self.draw()

    def leave(self, _event):
        self.hover = None
        self.draw()

    def click(self, event):
        label = self.at(event.x)
        if label:
            self.focus_set()
            self.select(label)

    def step(self, delta):
        self.select(self.labels[(self.labels.index(self.active) + delta) % len(self.labels)])
        return "break"

    def draw(self, _event=None):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 5 or height < 5:
            return
        for y in range(2, height - 1, 3):
            self.create_line(0, y, width, y, fill="#272525")
        baseline = height - 1
        self.create_line(0, baseline, width, baseline, fill="#585455")
        for label, left, right in self.slots():
            text = label.upper()
            color = "#B5B1B3"
            if label == self.active:
                color = "#FFCE85"
                for distance in range(6, 0, -1):
                    alpha = .20 * (1 - distance / 7)
                    self.create_line(left + distance * 3, baseline - distance, right - distance * 3,
                                     baseline - distance, fill=blend("#252323", color, alpha))
                self.create_line(left, baseline, right, baseline, fill=color)
            elif label == self.hover:
                color = "#E8C59B"
                self.create_line(left, baseline, right, baseline, fill="#AA8868")
            tracked_text(self, left + 26, (height - 2) // 2, text, self.font, 1.5, color)


class SearchBox(tk.Canvas):
    def __init__(self, parent, variable, icon, *, width=282):
        super().__init__(parent, width=width, height=34, background=SURFACE, borderwidth=0, highlightthickness=0)
        self.variable = variable
        self.icon = icon
        self.hover = False
        self.entry = tk.Entry(
            self, textvariable=variable, background=SUNKEN, foreground=TEXT, insertbackground=TEXT,
            selectbackground="#644b37", relief="flat", borderwidth=0, highlightthickness=0,
            font="TkDefaultFont",
        )
        self.entry.place(x=31, y=4, relwidth=1, width=-60, height=26)
        self.placeholder = tk.Label(
            self, text="Rechercher...", background=SUNKEN, foreground="#8e8786", borderwidth=0, anchor="w",
        )
        self.placeholder.bind("<Button-1>", lambda _: self.entry.focus_set())
        self.entry.bind("<FocusIn>", self.draw)
        self.entry.bind("<FocusOut>", self.draw)
        self.entry.bind("<Escape>", lambda _: self.clear())
        self.bind("<Configure>", self.draw)
        self.bind("<Button-1>", self.click)
        self.bind("<Enter>", lambda _: self.set_hover(True))
        self.bind("<Leave>", lambda _: self.set_hover(False))
        self.variable.trace_add("write", self.draw)

    def set_hover(self, hover):
        self.hover = hover
        self.draw()

    def clear(self):
        self.variable.set("")
        self.entry.focus_set()
        return "break"

    def click(self, event):
        if self.variable.get() and event.x >= self.winfo_width() - 28:
            return self.clear()
        self.entry.focus_set()

    def draw(self, *_):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 5 or height < 5:
            return
        focused = self.focus_get() == self.entry
        edge = "#aaa09e" if focused else "#766b67" if self.hover else BORDER
        rounded_box(self, 1, 1, width - 1, height - 1, fill=SUNKEN, outline=edge)
        self.create_image(18, height // 2, image=self.icon)
        if self.variable.get():
            x = width - 16
            self.create_line(x - 4, 13, x + 4, 21, fill=MUTED, width=1.5)
            self.create_line(x + 4, 13, x - 4, 21, fill=MUTED, width=1.5)
        if not focused and not self.variable.get():
            self.placeholder.place(x=31, y=4, height=26)
        else:
            self.placeholder.place_forget()


class InlineDialog(tk.Frame):
    def __init__(self, root, title, *, on_dismiss=None):
        backdrop = "#181615"
        super().__init__(root, background=backdrop, borderwidth=0, highlightthickness=0)
        self.root = root
        self.on_dismiss = on_dismiss
        self.panel = ttk.Frame(self, style="Surface.TFrame")
        self.panel.place(relx=.5, rely=.5, anchor="center")
        ttk.Label(self.panel, text=title, style="ModalTitle.TLabel", anchor="center", padding=(12, 8)).pack(fill="x")
        self.body = ttk.Frame(self.panel, style="Surface.TFrame", padding=(14, 12))
        self.body.pack(fill="both")
        tk.Frame(self.panel, height=1, background=BORDER).pack(fill="x")
        self.actions = ttk.Frame(self.panel, style="Surface.TFrame", padding=(14, 9))
        self.actions.pack(fill="x")
        radius = 10
        self.corner_mask = rounded_image(self, 2 * radius, 2 * radius, radius, backdrop, cutout=True)
        for y, color, vertical in ((0, WINE, "n"), (1, SURFACE, "s")):
            for x, horizontal in ((0, "w"), (1, "e")):
                corner = tk.Canvas(self.panel, width=radius, height=radius, highlightthickness=0, background=color)
                corner.create_image(-x * radius, -y * radius, anchor="nw", image=self.corner_mask)
                corner.place(relx=x, rely=y, anchor=vertical + horizontal)

    def open(self, focus):
        self.previous_grab = self.root.grab_current()
        self.previous_focus = self.root.focus_get()
        self.focus_target = focus
        self.tag = "InlineModal" + str(self).replace(".", "_")
        self.bindings = {
            "<Escape>": self.dismiss,
            "<Tab>": lambda event: self.cycle(event, True),
            "<Shift-Tab>": lambda event: self.cycle(event, False),
            "<ISO_Left_Tab>": lambda event: self.cycle(event, False),
        }
        for sequence, callback in self.bindings.items():
            self.bindings[sequence] = self.bind_class(self.tag, sequence, callback)
        self.add_bindtag(self, self.tag)
        self.place(x=0, y=0, relwidth=1, relheight=1)
        self.lift()
        self.update_idletasks()
        self.grab_set()
        focus.focus_set()

    def add_bindtag(self, widget, tag):
        widget.bindtags((tag, *widget.bindtags()))
        for child in widget.winfo_children():
            self.add_bindtag(child, tag)

    def cycle(self, event, forward):
        target = event.widget
        while True:
            current = target.tk_focusNext() if forward else target.tk_focusPrev()
            if not current:
                break
            if current == event.widget or str(current).startswith(str(self) + "."):
                current.focus_set()
                break
            target = current
        return "break"

    def dismiss(self, _event=None):
        self.close()
        if self.on_dismiss:
            self.on_dismiss()
        return "break"

    def close(self):
        for sequence, command in self.bindings.items():
            self.unbind_class(self.tag, sequence)
            self.root.deletecommand(command)
        self.destroy()
        if self.previous_grab and self.previous_grab.winfo_exists():
            self.previous_grab.grab_set()
        if self.previous_focus and self.previous_focus.winfo_exists():
            self.previous_focus.focus_set()
