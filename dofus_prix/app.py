import json
import os
import sqlite3
import sys
import tkinter as tk
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from tkinter import ttk

from . import VERSION
from .catalog import fetch_icon, load_catalog, refresh_catalog
from .model import Recipe, Store, clean_name, kamas, key
from .scan import scan_frame
from .theme import BORDER, RAISED, configure_theme, dark_caption, dialog_shell, show_dialog
from .windows import game_windows, watch


def local_date(value):
    return datetime.fromisoformat(value).astimezone().strftime("%d/%m/%Y à %H:%M")


def buy_label(quote):
    return f"{kamas(quote[0])} pour ×{quote[1]}" if quote else "—"


class App:
    def __init__(self, root, store, data_path):
        self.root = root
        self.store = store
        self.data_path = data_path
        self.catalog = None
        self.reader = None
        self.starting = False
        self.previous_frame = set()
        self.confirmed_frame = set()
        self.market_session = {}
        self.icon_images = {}
        self.item_images = {}
        self.requested_icons = set()
        self.icon_jobs = Queue()
        self.icon_results = Queue()
        self.name = None
        self.item_id = None
        self.rows = {}
        self.row_items = {}
        self.history_names = {}
        self.root.title(f"Dofus Prix {VERSION}")
        self.root.geometry("1020x744")
        self.root.minsize(860, 630)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        configure_theme(root)

        servers = store.servers()
        self.server = tk.StringVar(root, servers[0] if len(servers) == 1 else "")
        self.status = tk.StringVar(root, "Sélectionnez le serveur utilisé dans Dofus.")
        self.catalog_status = tk.StringVar(root, "Chargement du catalogue…")
        self.title = tk.StringVar(root)
        self.item_metadata = tk.StringVar(root)
        self.recipe_state = tk.StringVar(root)
        self.craft_hdv = tk.StringVar(root, "—")
        self.craft_average = tk.StringVar(root, "—")
        self.detail_title = tk.StringVar(root)
        self.detail_offers = tk.StringVar(root)
        self.detail_average = tk.StringVar(root)
        self.detail_average_date = tk.StringVar(root)
        self.hover = tk.StringVar(root)

        self.build_layout(servers)
        self.root.after_idle(lambda: dark_caption(self.root))
        self.server.trace_add("write", self.refresh_history)
        self.refresh_history()
        Thread(target=self.load_icons, daemon=True).start()
        self.root.after(120, self.apply_icons)
        self.run_job(lambda: load_catalog(self.data_path / "catalogue.json"), self.loaded_catalog,
                     lambda _: self.update_catalog())

    def build_layout(self, servers):
        header = ttk.Frame(self.root, style="Wine.TFrame", padding=(18, 8))
        header.pack(fill="x")
        ttk.Label(header, text="Dofus Prix", style="Wine.TLabel").pack(side="left")
        ttk.Label(header, text=VERSION, style="Version.TLabel").pack(side="right")
        ttk.Separator(self.root, style="Wine.TSeparator").pack(fill="x")

        toolbar = ttk.Frame(self.root, style="Surface.TFrame", padding=(18, 9))
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="Serveur", style="SurfaceMuted.TLabel").pack(side="left", padx=(0, 9))
        self.server_box = ttk.Combobox(toolbar, textvariable=self.server, values=servers, width=21)
        self.server_box.pack(side="left")
        self.capture_button = ttk.Button(
            toolbar, text="Démarrer la lecture", command=self.toggle_reader, style="Accent.TButton", state="disabled",
        )
        self.capture_button.pack(side="right")

        footer = ttk.Frame(self.root, style="Surface.TFrame", padding=(18, 8))
        footer.pack(side="bottom", fill="x")
        catalogue = ttk.Frame(footer, style="Surface.TFrame")
        catalogue.pack(side="right", padx=(12, 0))
        ttk.Label(catalogue, textvariable=self.catalog_status, style="SurfaceMuted.TLabel").pack(side="left", padx=(0, 10))
        self.refresh_button = ttk.Button(catalogue, text="Actualiser le catalogue", command=self.update_catalog)
        self.refresh_button.pack(side="right")
        status = ttk.Label(footer, textvariable=self.status, style="SurfaceMuted.TLabel", wraplength=400, justify="left")
        status.pack(side="left", fill="x", expand=True)
        status.bind("<Configure>", lambda event: status.configure(wraplength=max(200, event.width)))
        ttk.Separator(self.root).pack(side="bottom", fill="x")

        content = ttk.Frame(self.root, padding=(18, 14))
        content.pack(fill="both", expand=True)
        content.columnconfigure(1, weight=1)
        content.rowconfigure(0, weight=1)
        self.build_history(content)
        self.build_comparison(content)

    def build_history(self, parent):
        sidebar = ttk.Frame(parent, style="Surface.TFrame", padding=(1, 0, 1, 1))
        sidebar.grid(row=0, column=0, sticky="ns", padx=(0, 14))
        ttk.Label(
            sidebar, text="Historique", style="Section.TLabel", padding=(12, 10),
        ).pack(fill="x")
        ttk.Separator(sidebar).pack(fill="x")
        listing = ttk.Frame(sidebar, style="Inset.TFrame")
        listing.pack(fill="both", expand=True)
        self.history = ttk.Treeview(listing, style="History.Treeview", show="tree", selectmode="browse", height=12)
        self.history.column("#0", width=224, stretch=False)
        history_scroll = ttk.Scrollbar(listing, orient="vertical", command=self.history.yview)
        history_scroll.pack(side="right", fill="y")
        self.history.configure(yscrollcommand=history_scroll.set)
        self.history.pack(side="left", fill="both", expand=True)
        self.history.bind("<<TreeviewSelect>>", self.select_history)
        self.history_empty = ttk.Label(
            listing, style="InsetMuted.TLabel", justify="center", wraplength=168, padding=(6, 6),
        )

    def build_comparison(self, parent):
        main = ttk.Frame(parent, style="Surface.TFrame")
        main.grid(row=0, column=1, sticky="nsew")
        self.empty = ttk.Frame(main, style="Surface.TFrame", padding=20)
        ttk.Label(
            self.empty, text="Aucun objet sélectionné", style="EmptyHeading.TLabel",
        ).pack(pady=(0, 6))
        ttk.Label(
            self.empty, text="Affichez un objet en jeu ou choisissez-le dans l’historique.",
            style="SurfaceMuted.TLabel", wraplength=355, justify="center",
        ).pack()
        self.empty.place(relx=.5, rely=.44, anchor="center")

        self.comparison = ttk.Frame(main, style="Surface.TFrame")
        self.comparison.columnconfigure(0, weight=1)
        self.comparison.rowconfigure(2, weight=1)
        overview = ttk.Frame(self.comparison, style="Surface.TFrame", padding=(12, 10))
        overview.grid(row=0, column=0, sticky="ew")
        tile = tk.Frame(overview, width=72, height=72, background=RAISED, highlightbackground=BORDER, highlightthickness=1)
        tile.pack(side="left", padx=(0, 12))
        tile.pack_propagate(False)
        self.item_art = tk.Label(tile, background=RAISED, borderwidth=0, highlightthickness=0)
        self.item_art.pack(fill="both", expand=True)
        heading = ttk.Frame(overview, style="Surface.TFrame")
        heading.pack(side="left", fill="x", expand=True)
        self.item_title = ttk.Label(heading, textvariable=self.title, style="Heading.TLabel", wraplength=430)
        self.item_title.pack(anchor="w")
        heading.bind("<Configure>", lambda event: self.item_title.configure(wraplength=max(200, event.width)))
        ttk.Label(heading, textvariable=self.item_metadata, style="SurfaceMuted.TLabel").pack(anchor="w")
        ttk.Label(heading, textvariable=self.recipe_state, style="SurfaceMuted.TLabel").pack(anchor="w")

        self.cost_cards = ttk.Frame(self.comparison, style="Surface.TFrame", padding=(12, 0, 12, 10))
        self.cost_cards.grid(row=1, column=0, sticky="ew")
        self.cost_cards.columnconfigure((0, 1), weight=1, uniform="prices")
        self.cost_labels = []
        for column, (label, amount) in enumerate((
            ("Fabrication en HDV", self.craft_hdv),
            ("Fabrication aux prix moyens", self.craft_average),
        )):
            card = ttk.Frame(self.cost_cards, style="Raised.TFrame", padding=(10, 5))
            card.grid(row=0, column=column, padx=(0, 4) if column == 0 else (4, 0), sticky="ew")
            ttk.Label(card, text=label, style="AmountLabel.TLabel").pack(anchor="w")
            value = ttk.Label(card, textvariable=amount, style="Incomplete.TLabel")
            value.pack(anchor="w")
            self.cost_labels.append(value)

        table_frame = ttk.Frame(self.comparison, style="Surface.TFrame", padding=(12, 0))
        table_frame.grid(row=2, column=0, sticky="nsew")
        self.table = ttk.Treeview(
            table_frame, columns=("quantity", "market", "average"), show=("tree", "headings"), selectmode="browse",
            height=6,
        )
        for column, label, width, minimum, anchor in (
            ("#0", "Objet ou ingrédient", 205, 168, "w"),
            ("quantity", "Besoin", 67, 59, "center"),
            ("market", "Achat en HDV", 160, 143, "e"),
            ("average", "Moyenne estimée", 132, 123, "e"),
        ):
            self.table.heading(column, text=label, anchor=anchor)
            self.table.column(column, width=width, minwidth=minimum, anchor=anchor, stretch=column == "#0")
        self.table.tag_configure("target", background=RAISED)
        self.table.tag_configure("alternate", background="#292623")
        table_scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        table_scroll.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=table_scroll.set)
        self.table.pack(side="left", fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.show_details)
        self.build_details(self.comparison)

    def build_details(self, parent):
        details = ttk.Frame(parent, style="Inset.TFrame", padding=(10, 7))
        details.grid(row=3, column=0, sticky="ew", padx=12, pady=(8, 0))
        details.columnconfigure(0, weight=3, uniform="details")
        details.columnconfigure(1, weight=2, uniform="details")
        heading = ttk.Label(details, textvariable=self.detail_title, style="DetailTitle.TLabel")
        heading.grid(row=0, column=0, sticky="w", pady=(0, 3))
        self.hover_label = ttk.Label(details, textvariable=self.hover, style="InsetMuted.TLabel")
        self.hover_label.grid(row=0, column=1, sticky="e", padx=(8, 0), pady=(0, 3))
        offers = ttk.Label(details, textvariable=self.detail_offers, style="InsetMuted.TLabel", justify="left")
        offers.grid(row=1, column=0, sticky="nw")
        mean = ttk.Frame(details, style="Inset.TFrame")
        mean.grid(row=1, column=1, sticky="ne", padx=(8, 0))
        average = ttk.Label(mean, textvariable=self.detail_average, style="DetailAmount.TLabel", justify="right")
        average.pack(anchor="e")
        ttk.Label(mean, textvariable=self.detail_average_date, style="InsetMuted.TLabel").pack(anchor="e")

        def resize(event):
            left = max(140, int(event.width * .58) - 16)
            right = max(100, int(event.width * .39) - 12)
            heading.configure(wraplength=left)
            offers.configure(wraplength=left)
            self.hover_label.configure(wraplength=right)
            average.configure(wraplength=right)

        details.bind("<Configure>", resize)
        ttk.Label(
            parent, text="Coût HDV calculé avec des lots rachetés au prix relevé.", style="SurfaceMuted.TLabel",
        ).grid(row=4, column=0, sticky="w", padx=12, pady=(5, 8))

    def refresh_history(self, *_):
        children = self.history.get_children()
        if children:
            self.history.delete(*children)
        self.history_names.clear()
        for identifier, name, seen in self.store.history(self.server.get()):
            item_id = int(identifier[3:]) if identifier.startswith("id:") else None
            item = self.resolve_item(name, item_id)
            row = self.history.insert("", "end", text=name, image=self.icon(item))
            self.history_names[row] = (name, item_id, seen)
        if self.history_names:
            self.history_empty.place_forget()
        else:
            empty_text = "Aucun objet relevé sur ce serveur."
            if not clean_name(self.server.get()):
                empty_text = "Sélectionnez un serveur pour afficher l’historique."
            self.history_empty.configure(text=empty_text)
            self.history_empty.place(relx=.5, rely=.15, anchor="center")
        if _:
            self.display(None)

    def focus_item(self, name, item_id):
        for row, (candidate, candidate_id, _) in self.history_names.items():
            if candidate_id == item_id and key(candidate) == key(name):
                self.history.selection_set(row)
                self.history.see(row)
                break

    def select_history(self, _event=None):
        selected = self.history.selection()
        if selected and selected[0] in self.history_names:
            name, item_id, seen = self.history_names[selected[0]]
            if (self.name, self.item_id) != (name, item_id):
                self.display(name, item_id)
            if self.reader is None:
                self.status.set(f"Dernière identification le {local_date(seen)}")

    def resolve_item(self, name, item_id):
        if self.catalog:
            return self.catalog.items.get(item_id) if item_id is not None else self.catalog.identify(name)
        return None

    def display(self, name, item_id=None, highlight=None):
        self.name = name
        self.item_id = item_id
        if name:
            self.empty.place_forget()
            self.comparison.pack(fill="both", expand=True)
        else:
            self.comparison.pack_forget()
            self.empty.place(relx=.5, rely=.44, anchor="center")
        self.title.set(name or "")
        children = self.table.get_children()
        if children:
            self.table.delete(*children)
        self.rows.clear()
        self.row_items.clear()
        self.recipe_state.set("")
        self.hover.set("")
        self.set_craft_costs("—", "—")
        self.show_details()
        if not name:
            return

        catalog_item = self.resolve_item(name, item_id)
        self.item_art.configure(image=self.icon(catalog_item, full_size=True))
        metadata = []
        if catalog_item:
            if catalog_item.level is not None:
                metadata.append(f"Niveau {catalog_item.level}")
            if catalog_item.kind:
                metadata.append(catalog_item.kind)
        self.item_metadata.set(" · ".join(metadata))
        if catalog_item:
            recipe = self.catalog.recipes.get(catalog_item.id, False)
            if recipe:
                output, parts = recipe
                ingredients = [
                    (self.catalog.items[part].name or f"Objet nº {part}", part, count) for part, count in parts
                ]
        else:
            recipe = self.store.recipe(name) if item_id is None else None
            if isinstance(recipe, Recipe):
                output = recipe.quantity
                ingredients = [(part, None, count) for part, count in recipe.ingredients]

        self.table.configure(height=6 if recipe else 1)
        self.comparison.rowconfigure(2, weight=1 if recipe else 0)
        if recipe is False:
            self.cost_cards.grid_remove()
        else:
            self.cost_cards.grid()
        target_row, _, _ = self.add_row(name, item_id, output if recipe else 1, tag="target")
        self.table.selection_set(target_row)
        self.show_details()
        if recipe is None:
            self.recipe_state.set("Recette indisponible")
            self.set_craft_costs("Incomplet", "Incomplet")
            return
        if recipe is False:
            self.recipe_state.set("Objet sans recette")
            return

        self.recipe_state.set(f"Recette pour ×{output} · {len(ingredients)} ingrédients")
        market_total, average_total = 0, Decimal(0)
        market_missing, average_missing = 0, 0
        for index, (ingredient, part_id, quantity) in enumerate(ingredients):
            tag = "alternate" if index % 2 == 0 else ""
            row, market, average = self.add_row(ingredient, part_id, quantity, tag=tag)
            if highlight is not None and highlight == part_id:
                self.table.selection_set(row)
                self.table.see(row)
                self.hover.set(f"Dernier ingrédient lu · {ingredient}")
            if market is None:
                market_missing += 1
            else:
                market_total += market[0]
            if average is None:
                average_missing += 1
            else:
                average_total += average
        self.set_craft_costs(
            f"Incomplet ({market_missing})" if market_missing else kamas(market_total),
            f"Incomplet ({average_missing})" if average_missing else kamas(average_total),
        )
        self.show_details()

    def set_craft_costs(self, market, average):
        self.craft_hdv.set(market)
        self.craft_average.set(average)
        for label, amount in zip(self.cost_labels, (market, average)):
            label.configure(style="Amount.TLabel" if amount.endswith(" k") else "Incomplete.TLabel")

    def add_row(self, name, item_id, quantity, *, tag=""):
        catalog_item = self.resolve_item(name, item_id)
        prices = self.store.prices(self.server.get(), name, item_id)
        if (item_id is not None and not prices.average_at and prices.offers is None
                and self.catalog and self.catalog.identify(name)):
            prices = self.store.prices(self.server.get(), name)
        market = prices.buy(quantity)
        average = prices.estimated(quantity)
        item = self.table.insert(
            "", "end", text=name, image=self.icon(catalog_item),
            values=(f"×{quantity}", buy_label(market), kamas(average)), tags=(tag,) if tag else (),
        )
        self.rows[item] = (name, prices)
        self.row_items[item] = catalog_item
        return item, market, average

    def show_details(self, _event=None):
        selected = self.table.selection()
        if not selected or selected[0] not in self.rows:
            self.detail_title.set("Sélectionnez une ligne pour voir les relevés.")
            self.detail_offers.set("")
            self.detail_average.set("")
            self.detail_average_date.set("")
            return
        name, prices = self.rows[selected[0]]
        if prices.offers:
            market = "\n".join(
                f"×{size} · {kamas(total)}  |  {local_date(seen)}"
                for size, (total, seen) in sorted(prices.offers.items())
            )
        elif prices.no_offers_at:
            market = f"Aucune offre affichée le {local_date(prices.no_offers_at)}"
        else:
            market = "Offres à relever"
        average_date = ""
        average = "Prix moyen à relever"
        if prices.average is not None:
            average = f"Moyenne · {kamas(prices.average)} pour ×{prices.average_quantity}"
            average_date = local_date(prices.average_at)
        self.detail_title.set(f"Relevés · {name}")
        self.detail_offers.set(market)
        self.detail_average.set(average)
        self.detail_average_date.set(average_date)

    def run_job(self, work, on_success, on_error):
        result = Queue(maxsize=1)

        def worker():
            try:
                result.put((on_success, work()))
            except Exception as error:
                result.put((on_error, error))

        def poll():
            try:
                callback, value = result.get_nowait()
            except Empty:
                self.root.after(40, poll)
            else:
                callback(value)

        Thread(target=worker, daemon=True).start()
        self.root.after(40, poll)

    def catalog_badge(self):
        if self.catalog:
            return f"Catalogue {self.catalog.version} · {len(self.catalog.recipes):,} recettes".replace(",", " ")
        return "Catalogue indisponible"

    def loaded_catalog(self, catalog):
        if catalog:
            self.use_catalog(catalog)
        self.update_catalog()

    def use_catalog(self, catalog):
        self.catalog = catalog
        self.refresh_history()
        if self.name:
            self.display(self.name, self.item_id)
            self.focus_item(self.name, self.item_id)
        if not self.starting:
            self.capture_button.state(["!disabled"])

    def update_catalog(self):
        self.refresh_button.state(["disabled"])
        self.catalog_status.set("Vérification du catalogue…")
        version = self.catalog.version if self.catalog else None
        self.run_job(
            lambda: refresh_catalog(self.data_path / "catalogue.json", version),
            self.catalog_updated, self.catalog_error,
        )

    def catalog_updated(self, catalog):
        if catalog:
            self.use_catalog(catalog)
        self.catalog_status.set(self.catalog_badge())
        self.refresh_button.state(["!disabled"])

    def catalog_error(self, error):
        self.catalog_status.set(self.catalog_badge())
        self.refresh_button.state(["!disabled"])
        if self.catalog is None:
            self.status.set(f"Import du catalogue impossible. {error}")
        elif self.reader is None:
            self.status.set("Mise à jour indisponible · catalogue local conservé.")

    def load_icons(self):
        while True:
            icon = self.icon_jobs.get()
            try:
                payload = fetch_icon(self.data_path / "icones", icon)
            except (OSError, ValueError):
                payload = None
            self.icon_results.put((icon, payload))

    def icon(self, item, *, full_size=False):
        if item is None or item.icon is None:
            return ""
        if item.icon not in self.requested_icons:
            self.requested_icons.add(item.icon)
            self.icon_jobs.put(item.icon)
        images = self.item_images if full_size else self.icon_images
        return images.get(item.icon, "")

    def apply_icons(self):
        changed = False
        while not self.icon_results.empty():
            icon, payload = self.icon_results.get_nowait()
            if payload:
                try:
                    photo = tk.PhotoImage(master=self.root, data=payload)
                    dimension = max(photo.width(), photo.height())
                    self.icon_images[icon] = photo.subsample(max(1, (dimension + 31) // 32))
                    self.item_images[icon] = photo.subsample(max(1, (dimension + 63) // 64))
                    changed = True
                except tk.TclError:
                    pass
        if changed:
            if self.name:
                item = self.resolve_item(self.name, self.item_id)
                self.item_art.configure(image=self.icon(item, full_size=True))
            for row, reference in self.row_items.items():
                self.table.item(row, image=self.icon(reference))
            for row, (name, item_id, _) in self.history_names.items():
                self.history.item(row, image=self.icon(self.resolve_item(name, item_id)))
        self.root.after(120, self.apply_icons)

    def toggle_reader(self):
        if self.reader is not None:
            self.stop_reader("Lecture arrêtée.")
            return
        server = clean_name(self.server.get())
        if not server:
            self.status.set("Saisissez le nom du serveur connecté avant la lecture.")
            self.server_box.focus_set()
            return
        self.starting = True
        self.capture_button.state(["disabled"])
        self.server_box.state(["disabled"])
        self.status.set("Recherche de la fenêtre Dofus…")
        self.run_job(game_windows, lambda windows: self.choose_window(windows, server), self.reader_error)

    def choose_window(self, windows, server):
        if not windows:
            self.stop_reader("Ouvrez une fenêtre de Dofus 3, puis redémarrez la lecture.")
            return
        if len(windows) == 1:
            self.start_reader(windows[0], server)
            return
        dialog, content, actions = dialog_shell(self.root, "Choisir une fenêtre Dofus")
        ttk.Label(content, text=f"Serveur · {server}", style="SurfaceMuted.TLabel").pack(anchor="w")
        selection = ttk.Combobox(
            content, state="readonly", width=46,
            values=[f"{window['title']} (PID {window['process_id']})" for window in windows],
        )
        selection.current(0)
        selection.pack(fill="x", pady=(8, 0))

        def choose():
            window = windows[selection.current()]
            dialog.destroy()
            self.start_reader(window, server)

        def cancel():
            dialog.destroy()
            self.stop_reader("Lecture annulée.")

        dialog.protocol("WM_DELETE_WINDOW", cancel)
        dialog.bind("<Escape>", lambda _: cancel())
        ttk.Button(actions, text="Démarrer", style="Accent.TButton", command=choose, width=13).pack(side="right")
        ttk.Button(actions, text="Annuler", command=cancel, width=13).pack(side="right", padx=(0, 7))
        show_dialog(dialog, self.root, selection)

    def start_reader(self, window, server):
        try:
            process = watch(window)
        except OSError as error:
            self.reader_error(error)
            return
        self.reader = process
        self.starting = False
        self.capture_button.configure(text="Arrêter la lecture", state="normal", style="TButton")
        self.status.set("Lecture en cours · affichez une infobulle, une recette ou une offre en HDV.")
        self.previous_frame.clear()
        self.confirmed_frame.clear()
        self.market_session.clear()
        frames = Queue()

        def collect():
            error = "La fenêtre Dofus a été fermée."
            with process.stdout:
                for line in process.stdout:
                    try:
                        frames.put(json.loads(line))
                    except json.JSONDecodeError:
                        error = line.strip() or error
            process.wait()
            frames.put({"stopped": error})

        def poll():
            if self.reader is not process:
                return
            while not frames.empty():
                frame = frames.get_nowait()
                if "stopped" in frame:
                    self.stop_reader(frame["stopped"])
                    return
                try:
                    self.handle_frame(frame, server)
                except (sqlite3.Error, ValueError) as error:
                    self.reader_error(error)
                    return
            self.root.after(100, poll)

        Thread(target=collect, daemon=True).start()
        self.root.after(100, poll)

    def handle_frame(self, frame, server):
        if "unavailable" in frame:
            self.previous_frame.clear()
            self.confirmed_frame.clear()
            self.market_session.clear()
            self.status.set(frame["unavailable"])
            return
        readings, uncertain = scan_frame(frame, self.catalog)
        current = set(readings)
        stable = current & self.previous_frame
        newly_stable = stable - self.confirmed_frame
        recent = current | self.previous_frame
        # A brief missed frame should not create repeated history entries while hovering.
        self.confirmed_frame &= recent
        self.confirmed_frame |= stable
        self.previous_frame = current
        visible_markets = {entry.item.id for entry in recent if entry.offers}
        self.market_session = {
            identifier: offers for identifier, offers in self.market_session.items() if identifier in visible_markets
        }
        if uncertain:
            self.status.set("Identification incertaine · " + ", ".join(uncertain))
        elif stable:
            names = list(dict.fromkeys(entry.item.name for entry in readings if entry in stable))
            self.status.set("Lecture en cours · " + ", ".join(names))
        else:
            self.status.set("Lecture en cours · affichez une infobulle, une recette ou une offre en HDV.")
        if not newly_stable:
            return

        latest = [entry for entry in readings if entry in newly_stable]
        recipe = next((entry.item for entry in readings if entry.recipe and entry in stable), None)
        target = recipe or self.resolve_item(self.name or "", self.item_id)
        highlight = None
        for entry in latest:
            if entry.recipe:
                if any(other.item.id == entry.item.id and not other.recipe for other in latest):
                    continue
            else:
                target_recipe = self.catalog.recipes.get(target.id) if target else None
                if target_recipe and any(part == entry.item.id for part, _ in target_recipe[1]):
                    highlight = entry.item.id
                elif recipe is None:
                    target = entry.item
            offers = None
            if entry.offers:
                session = self.market_session.setdefault(entry.item.id, {})
                for size, price in entry.offers:
                    session[size] = min(price, session.get(size, price))
                offers = session
            self.store.save_reading(
                server, entry.item.name, entry.average, 1, offers, item_id=entry.item.id,
                migrate_name=self.catalog.identify(entry.item.name) == entry.item,
            )
        self.server_box.configure(values=self.store.servers())
        self.refresh_history()
        if target:
            self.display(target.name, target.id, highlight)
            self.focus_item(target.name, target.id)

    def stop_reader(self, status):
        process = self.reader
        self.reader = None
        self.starting = False
        if process and process.poll() is None:
            process.terminate()
        self.server_box.state(["!disabled"])
        self.capture_button.configure(
            text="Démarrer la lecture", state="normal" if self.catalog else "disabled", style="Accent.TButton",
        )
        self.status.set(status)

    def reader_error(self, error):
        self.stop_reader(f"Lecture indisponible. {error}")

    def close(self):
        self.stop_reader("")
        self.root.destroy()


def main():
    if sys.platform != "win32":
        raise SystemExit("Dofus Prix nécessite Windows 10 ou 11.")
    root = tk.Tk()
    path = Path(os.environ["LOCALAPPDATA"]) / "Dofus Prix" / "historique.sqlite3"
    try:
        store = Store(path)
    except (OSError, sqlite3.Error) as error:
        root.withdraw()
        configure_theme(root)
        dialog, content, actions = dialog_shell(root, "Historique inaccessible")
        ttk.Label(content, text=str(error), style="Surface.TLabel", wraplength=420).pack(anchor="w")
        close = ttk.Button(actions, text="Fermer", style="Accent.TButton", command=dialog.destroy)
        close.pack(side="right")
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        show_dialog(dialog, root, close)
        root.wait_window(dialog)
        root.destroy()
        return
    try:
        App(root, store, path.parent)
        root.mainloop()
    finally:
        store.close()
