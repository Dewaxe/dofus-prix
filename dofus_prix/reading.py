import math
import tkinter as tk
from tkinter import messagebox, ttk

from .model import LOTS, clean_name, parse_amount, parse_quantity
from .windows import recognize


FIELDS = {"name": "Nom de l’objet", "average": "Prix moyen affiché"}
FIELDS.update({f"lot_{size}": f"Prix du lot ×{size}" for size in LOTS})
ZONE_COLORS = ("#63e6be", "#c5a6ff", "#ffcb75", "#82cbff", "#f6a0ad", "#e7eb92")


class ReadingDialog:
    def __init__(self, parent, server, image_path, layouts, on_save, on_close, run_job):
        self.window = tk.Toplevel(parent)
        self.window.title(f"Lecture de Dofus · {server}")
        self.window.transient(parent)
        self.window.resizable(False, False)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.path = image_path
        self.on_save = on_save
        self.on_close = on_close
        self.run_job = run_job
        self.layouts = layouts
        self.busy = False
        self.start = None

        image = tk.PhotoImage(master=self.window, file=image_path)
        self.image_size = (image.width(), image.height())
        self.scale = max(
            1, math.ceil(image.width() / max(300, parent.winfo_screenwidth() - 415)),
            math.ceil(image.height() / max(300, parent.winfo_screenheight() - 165)),
        )
        self.preview = image.subsample(self.scale)
        self.regions = dict(layouts.get(self.image_size, {}))
        self.field = tk.StringVar(self.window, "name")
        self.values = {field: tk.StringVar(self.window) for field in FIELDS}
        self.average_quantity = tk.StringVar(self.window, "1")
        self.empty_market = tk.BooleanVar(self.window)
        self.status = tk.StringVar(self.window)

        frame = ttk.Frame(self.window, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Vérifier la lecture", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(
            frame, text="Choisissez un champ, puis encadrez uniquement son texte sur l’image.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(3, 12))

        content = ttk.Frame(frame)
        content.pack(fill="both")
        self.canvas = tk.Canvas(
            content, width=self.preview.width(), height=self.preview.height(),
            highlightthickness=0, cursor="crosshair",
        )
        self.canvas.pack(side="left", anchor="n")
        self.canvas.create_image(0, 0, image=self.preview, anchor="nw")
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.release)

        controls = ttk.Frame(content, padding=(16, 0, 0, 0), width=330)
        controls.pack(side="left", anchor="n")
        self.entries = {}
        self.field_buttons = {}
        for row, (field, label) in enumerate(FIELDS.items()):
            button = ttk.Radiobutton(controls, text=label, variable=self.field, value=field, command=self.draw_regions)
            button.grid(row=row, column=0, sticky="w", pady=4)
            self.field_buttons[field] = button
            entry = ttk.Entry(controls, width=23, textvariable=self.values[field], state="disabled")
            entry.grid(row=row, column=1, padx=(8, 0), pady=4, sticky="ew")
            self.entries[field] = entry

        ttk.Label(controls, text="Quantité du prix moyen").grid(row=6, column=0, sticky="w", pady=6)
        self.quantity_entry = ttk.Entry(controls, textvariable=self.average_quantity, width=8, state="disabled")
        self.quantity_entry.grid(row=6, column=1, sticky="w", padx=(8, 0))
        self.empty_check = ttk.Checkbutton(
            controls, text="Le jeu indique qu’aucun lot n’est en vente", variable=self.empty_market, state="disabled",
        )
        self.empty_check.grid(row=7, columnspan=2, sticky="w", pady=5)

        zone_actions = ttk.Frame(controls)
        zone_actions.grid(row=8, columnspan=2, sticky="ew", pady=(8, 4))
        self.remove_zone = ttk.Button(zone_actions, text="Effacer la zone", command=self.clear_zone)
        self.remove_zone.pack(side="left")
        self.ocr_button = ttk.Button(zone_actions, text="Lire les zones", command=self.read, style="Accent.TButton")
        self.ocr_button.pack(side="right")
        ttk.Label(controls, textvariable=self.status, wraplength=320, style="Muted.TLabel").grid(
            row=9, columnspan=2, sticky="w", pady=(4, 8),
        )
        self.save_button = ttk.Button(
            controls, text="Confirmer et enregistrer", command=self.save, state="disabled", style="Accent.TButton",
        )
        self.save_button.grid(row=10, columnspan=2, sticky="ew")
        ttk.Button(controls, text="Annuler", command=self.close).grid(row=11, columnspan=2, sticky="e", pady=(8, 0))
        self.invalidate()
        self.draw_regions()
        self.window.grab_set()

    def point(self, event):
        return (
            min(max(event.x, 0), self.preview.width()),
            min(max(event.y, 0), self.preview.height()),
        )

    def press(self, event):
        if not self.busy:
            self.start = self.point(event)

    def drag(self, event):
        if self.start is None:
            return
        self.canvas.delete("draft")
        color = ZONE_COLORS[list(FIELDS).index(self.field.get())]
        self.canvas.create_rectangle(*self.start, *self.point(event), outline=color, width=2, tags="draft")

    def release(self, event):
        if self.start is None:
            return
        x1, y1 = self.start
        x2, y2 = self.point(event)
        self.start = None
        self.canvas.delete("draft")
        if abs(x2 - x1) < 3 or abs(y2 - y1) < 3:
            return
        width, height = self.image_size
        left, right = sorted((min(x1 * self.scale, width), min(x2 * self.scale, width)))
        top, bottom = sorted((min(y1 * self.scale, height), min(y2 * self.scale, height)))
        self.regions[self.field.get()] = (left, top, right - left, bottom - top)
        self.invalidate()
        self.draw_regions()

    def clear_zone(self):
        self.regions.pop(self.field.get(), None)
        self.invalidate()
        self.draw_regions()

    def draw_regions(self):
        self.canvas.delete("zone")
        for (field, label), color in zip(FIELDS.items(), ZONE_COLORS):
            self.field_buttons[field].configure(text=f"✓  {label}" if field in self.regions else label)
            if field in self.regions:
                x, y, width, height = self.regions[field]
                self.canvas.create_rectangle(
                    x / self.scale, y / self.scale, (x + width) / self.scale, (y + height) / self.scale,
                    outline=color, width=3 if field == self.field.get() else 1, tags="zone",
                )

    def invalidate(self):
        for field, entry in self.entries.items():
            self.values[field].set("")
            entry.configure(state="disabled")
        self.average_quantity.set("1")
        self.empty_market.set(False)
        self.quantity_entry.state(["disabled"])
        self.empty_check.state(["disabled"])
        self.save_button.state(["disabled"])
        self.ocr_button.configure(state="normal" if "name" in self.regions else "disabled")
        if self.regions:
            self.status.set("Vérifiez les zones, puis cliquez sur « Lire les zones ».")
        else:
            self.status.set("Commencez par encadrer le nom affiché dans le jeu.")

    def read(self):
        self.busy = True
        self.invalidate()
        self.status.set("Reconnaissance locale en cours…")
        self.ocr_button.state(["disabled"])
        self.remove_zone.state(["disabled"])
        self.run_job(
            lambda: recognize(self.path, self.regions), self.read_done, self.read_failed,
        )

    def read_done(self, results):
        self.busy = False
        self.remove_zone.state(["!disabled"])
        self.ocr_button.state(["!disabled"])
        for field, value in results.items():
            text = clean_name(value) if field == "name" else value.strip().replace("\n", " / ")
            self.values[field].set(text)
            self.entries[field].state(["!disabled"])
        if "average" in self.regions:
            self.quantity_entry.state(["!disabled"])
        self.empty_check.state(["!disabled"])
        self.save_button.state(["!disabled"])
        self.status.set(
            "Identification à confirmer. Vérifiez le nom, les quantités et les montants sur l’image. "
            "Laissez vide toute valeur illisible."
        )
        self.entries["name"].focus_set()

    def read_failed(self, error):
        self.busy = False
        self.remove_zone.state(["!disabled"])
        self.invalidate()
        messagebox.showerror("Lecture impossible", str(error), parent=self.window)

    def save(self):
        try:
            name = clean_name(self.values["name"].get())
            if not name or not any(character.isalpha() for character in name):
                raise ValueError("Identifiez l’objet à partir du nom sur l’image avant de l’enregistrer.")
            average = parse_amount(self.values["average"].get())
            average_quantity = parse_quantity(self.average_quantity.get()) if average is not None else 1
            offers = {}
            for size in LOTS:
                price = parse_amount(self.values[f"lot_{size}"].get())
                if price is not None:
                    offers[size] = price
            if self.empty_market.get() and offers:
                raise ValueError("Retirez les montants des lots pour signaler l’absence d’offre.")
            self.on_save(name, average, average_quantity, offers or ({} if self.empty_market.get() else None))
        except ValueError as error:
            self.status.set(str(error))
            return
        self.layouts[self.image_size] = dict(self.regions)
        self.close()

    def close(self):
        if not self.busy:
            self.window.destroy()
            self.on_close()
