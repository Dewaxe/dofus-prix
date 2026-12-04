import json
import os
import sqlite3
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from queue import Empty, LifoQueue, Queue
from threading import Thread
from tkinter import ttk

from . import VERSION
from .assets import load_icons, round_icon
from .catalog import fetch_icon, load_catalog, normalize, refresh_catalog
from .controls import GameButton, SearchBox, Tabs, rounded_box
from .model import UNKNOWN, Prices, Recipe, ServerHasPrices, Store, clean_name, craft_cost, format_amount, key
from .scan import scan_frame
from .theme import BORDER, RAISED, SURFACE, WINE, WINE_EDGE, configure_theme, dark_caption, dialog_shell, show_dialog
from .widgets import Amount, MoneyLabel, Row, RowList
from .windows import game_windows, watch


def local_date(value):
    return datetime.fromisoformat(value).astimezone().strftime("%d-%m-%Y %H:%M")


def lot_note(quantity):
    return f"Lot de {format_amount(quantity)}" if quantity > 1 else ""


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
        self.icon_jobs = LifoQueue()
        self.icon_results = Queue()
        self.name = None
        self.item_id = None
        self.ingredient_rows = []
        self.prices = {}
        self.catalog_costs = {}
        self.active_tab = None
        root.title(f"Dofus Prix {VERSION}")
        root.geometry("1050x780")
        root.minsize(820, 640)
        root.protocol("WM_DELETE_WINDOW", self.close)
        configure_theme(root)
        self.ui_icons = load_icons(root)
        self.currency = self.ui_icons["kamas"]

        self.server = tk.StringVar(root, store.active_server())
        self.server_caption = tk.StringVar(root)
        self.status = tk.StringVar(root)
        self.catalog_status = tk.StringVar(root, "Chargement du catalogue…")
        self.query = tk.StringVar(root)
        self.history_query = tk.StringVar(root)
        self.history_rows = []
        self.catalog_count = tk.StringVar(root)
        self.title = tk.StringVar(root)
        self.item_metadata = tk.StringVar(root)
        self.recipe_state = tk.StringVar(root)
        self.item_lot = tk.StringVar(root)
        self.detail_title = tk.StringVar(root)
        self.detail_average_date = tk.StringVar(root)
        self.hover = tk.StringVar(root)

        self.build_layout()
        self.show_page("Comparaison")
        self.root.after_idle(lambda: dark_caption(self.root))
        self.server.trace_add("write", self.server_changed)
        self.query.trace_add("write", lambda *_: self.refresh_catalog_view(reset=True))
        self.history_query.trace_add("write", lambda *_: self.refresh_history_view(reset=True))
        self.server_changed()
        for _ in range(3):
            Thread(target=self.load_icons, daemon=True).start()
        self.root.after(120, self.apply_icons)
        self.run_job(lambda: load_catalog(self.data_path / "catalogue.json"), self.loaded_catalog,
                     lambda _: self.update_catalog())

    def build_layout(self):
        header = ttk.Frame(self.root, style="Wine.TFrame", padding=(16, 5))
        header.pack(fill="x")
        header.columnconfigure((0, 2), weight=1, uniform="header")
        ttk.Label(header, text=VERSION, style="Version.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(header, text="Dofus Prix", style="Wine.TLabel").grid(row=0, column=1)
        self.settings_button = GameButton(
            header, "", self.settings, image=self.ui_icons["parametres"], background=WINE,
        )
        self.settings_button.grid(row=0, column=2, sticky="e")
        tk.Frame(self.root, background=WINE_EDGE, height=1).pack(fill="x")

        pages = ("Comparaison", "Catalogue", "Historique")
        self.tabs = Tabs(self.root, pages, self.show_page)
        self.tabs.pack(fill="x")

        footer = ttk.Frame(self.root, style="Surface.TFrame", padding=(16, 8))
        footer.pack(side="bottom", fill="x")
        self.capture_button = GameButton(
            footer, "Démarrer la lecture", self.toggle_reader, primary=True, image=self.ui_icons["lecture"], width=235,
        )
        self.capture_button.set_enabled(False)
        self.capture_button.pack(side="right")
        ttk.Label(footer, textvariable=self.server_caption, style="SurfaceMuted.TLabel").pack(
            side="right", padx=(10, 14),
        )
        status = ttk.Label(footer, textvariable=self.status, style="Small.TLabel", wraplength=430, justify="left")
        status.pack(side="left", fill="x", expand=True)
        status.bind("<Configure>", lambda event: status.configure(wraplength=max(180, event.width)))
        tk.Frame(self.root, height=1, background=BORDER).pack(side="bottom", fill="x")

        page_frame = ttk.Frame(self.root, padding=(14, 11))
        page_frame.pack(fill="both", expand=True)
        self.pages = {
            label: ttk.Frame(page_frame, style="Surface.TFrame")
            for label in pages
        }
        self.build_comparison(self.pages["Comparaison"])
        self.build_catalog(self.pages["Catalogue"])
        self.build_history(self.pages["Historique"])

    def show_page(self, label):
        if self.active_tab == label:
            return
        if self.active_tab:
            self.pages[self.active_tab].pack_forget()
        self.tabs.set_active(label)
        self.active_tab = label
        self.pages[label].pack(fill="both", expand=True)

    def build_catalog(self, parent):
        controls = ttk.Frame(parent, style="Surface.TFrame", padding=(12, 9))
        controls.pack(fill="x")
        self.catalog_search = SearchBox(controls, self.query)
        self.catalog_search.pack(side="left")
        self.refresh_button = GameButton(controls, "Actualiser", self.update_catalog)
        self.refresh_button.pack(side="right")
        ttk.Label(controls, textvariable=self.catalog_status, style="Small.TLabel").pack(side="right", padx=(8, 12))
        self.catalog_list = RowList(
            parent, (("Prix moyen", 139), ("Prix HDV", 149), ("Prix craft", 149)),
            self.catalog_row, self.currency, open_item=self.open_catalog_item,
        )
        self.catalog_list.pack(fill="both", expand=True, padx=10)
        summary = ttk.Frame(parent, style="Surface.TFrame", padding=(12, 9))
        summary.pack(fill="x")
        ttk.Label(summary, text="Prix craft calculé avec les offres HDV", style="Small.TLabel").pack(side="left")
        ttk.Label(summary, textvariable=self.catalog_count, style="Small.TLabel").pack(side="right")

    def build_history(self, parent):
        controls = ttk.Frame(parent, style="Surface.TFrame", padding=(12, 9))
        controls.pack(fill="x")
        self.history_search = SearchBox(controls, self.history_query)
        self.history_search.pack(side="left")
        self.history_hint = ttk.Label(controls, style="SurfaceMuted.TLabel")
        self.history_hint.pack(side="right", padx=(10, 0))
        self.history = RowList(
            parent, (("Dernière lecture", 187),), self.history_row,
            self.currency, open_item=self.open_history_item,
        )
        self.history.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def build_comparison(self, parent):
        self.empty = ttk.Frame(parent, style="Surface.TFrame", padding=20)
        ttk.Label(self.empty, text="Aucun objet sélectionné", style="EmptyHeading.TLabel").pack(pady=(0, 6))
        ttk.Label(
            self.empty, text="Affichez un objet en jeu ou ouvrez sa fiche dans le catalogue.",
            style="SurfaceMuted.TLabel", justify="center",
        ).pack()
        self.empty.place(relx=.5, rely=.43, anchor="center")

        self.comparison = ttk.Frame(parent, style="Surface.TFrame")
        self.comparison.columnconfigure(0, weight=1)
        overview = ttk.Frame(self.comparison, style="Surface.TFrame", padding=(12, 9))
        overview.grid(row=0, column=0, sticky="ew")
        self.item_art = tk.Canvas(overview, width=72, height=72, background=SURFACE, highlightthickness=0)
        self.item_art.pack(side="left", padx=(0, 12))
        rounded_box(self.item_art, 1, 1, 71, 71, radius=4, fill=RAISED, outline=BORDER)
        self.artwork_slot = self.item_art.create_image(36, 36)
        heading = ttk.Frame(overview, style="Surface.TFrame")
        heading.pack(side="left", fill="both", expand=True)
        title = ttk.Label(heading, textvariable=self.title, style="Heading.TLabel", wraplength=380)
        title.pack(anchor="w")
        heading.bind("<Configure>", lambda event: title.configure(wraplength=max(170, event.width - 4)))
        ttk.Label(heading, textvariable=self.item_metadata, style="SurfaceMuted.TLabel").pack(anchor="w")
        self.recipe_caption = ttk.Label(heading, textvariable=self.recipe_state, style="Small.TLabel")
        self.recipe_caption.pack(anchor="w")

        prices = ttk.Frame(overview, style="Surface.TFrame")
        prices.pack(side="right", anchor="e", padx=(9, 0))
        self.item_average = MoneyLabel(prices, self.currency, style="ItemPrice.TLabel")
        self.item_average.pack(anchor="e")
        self.item_market = MoneyLabel(prices, self.currency, style="ItemPrice.TLabel")
        self.item_market.pack(anchor="e")
        ttk.Label(prices, textvariable=self.item_lot, style="Small.TLabel").pack(anchor="e")

        self.cost_cards = ttk.Frame(self.comparison, style="Surface.TFrame", padding=(12, 0, 12, 8))
        self.cost_cards.grid(row=1, column=0, sticky="ew")
        self.cost_cards.columnconfigure((0, 1), weight=1, uniform="prices")
        self.cost_labels = []
        for column, label in enumerate(("Fabrication aux prix HDV", "Fabrication aux prix moyens estimés")):
            card = ttk.Frame(self.cost_cards, style="Raised.TFrame", padding=(10, 5))
            card.grid(row=0, column=column, padx=(0, 4) if column == 0 else (4, 0), sticky="ew")
            ttk.Label(card, text=label, style="AmountLabel.TLabel").pack(anchor="w")
            value = MoneyLabel(card, self.currency, style="Incomplete.TLabel")
            value.pack(anchor="w")
            self.cost_labels.append(value)

        self.table = RowList(
            self.comparison, (("Quantité", 71), ("Prix HDV", 151), ("Prix moyen estimé", 157)),
            self.ingredient_row, self.currency, name_heading="Ingrédient", select_item=self.show_ingredient,
        )
        self.table.grid(row=2, column=0, sticky="nsew", padx=12)
        self.build_details(self.comparison)

    def build_details(self, parent):
        details = ttk.Frame(parent, style="Inset.TFrame", padding=(10, 6))
        details.grid(row=3, column=0, sticky="ew", padx=12, pady=(8, 0))
        details.columnconfigure(0, weight=1)
        heading = ttk.Label(details, textvariable=self.detail_title, style="DetailTitle.TLabel")
        heading.grid(row=0, column=0, sticky="w", pady=(0, 3))
        ttk.Label(details, textvariable=self.hover, style="InsetMuted.TLabel").grid(row=0, column=1, sticky="e")
        self.detail_offers = ttk.Frame(details, style="Inset.TFrame")
        self.detail_offers.grid(row=1, column=0, sticky="nw")
        estimate = ttk.Frame(details, style="Inset.TFrame")
        estimate.grid(row=1, column=1, sticky="ne", padx=(8, 0))
        self.detail_average = MoneyLabel(estimate, self.currency, style="DetailAmount.TLabel")
        self.detail_average.pack(anchor="e")
        ttk.Label(estimate, textvariable=self.detail_average_date, style="InsetMuted.TLabel").pack(anchor="e")
        ttk.Label(
            parent, text="Coût HDV calculé avec des lots rachetés au prix relevé.", style="Small.TLabel",
        ).grid(row=4, column=0, sticky="w", padx=12, pady=(5, 8))

    def refresh_catalog_view(self, *, reset=False):
        rows = self.catalog.search(self.query.get()) if self.catalog else []
        self.catalog_list.set_rows(rows, reset=reset)
        self.catalog_count.set(f"{format_amount(len(rows))} objets" if self.catalog else "Catalogue en cours de chargement")

    def refresh_readings(self):
        self.prices = self.store.server_prices(self.server.get()) if self.server.get() else {}
        self.catalog_costs.clear()
        history = self.store.history(self.server.get())
        self.history_rows = [
            (name, int(identifier[3:]) if identifier.startswith("id:") else None, seen)
            for identifier, name, seen in history
        ]
        self.refresh_history_view()
        self.catalog_list.refresh()

    def refresh_history_view(self, *, reset=False):
        words = normalize(self.history_query.get()).split()
        rows = self.history_rows
        if words:
            rows = [entry for entry in rows if all(word in normalize(entry[0]) for word in words)]
        self.history.set_rows(rows, reset=reset)
        if rows:
            self.history_hint.configure(text="Double-cliquez sur un objet pour ouvrir sa fiche.")
        elif words:
            self.history_hint.configure(text="Aucun objet trouvé.")
        elif self.server.get():
            self.history_hint.configure(text="Aucun objet relevé sur ce serveur.")
        else:
            self.history_hint.configure(text="Sélectionnez un serveur dans les paramètres.")

    def server_changed(self, *_):
        server = self.server.get()
        self.server_caption.set(f"Serveur · {server or UNKNOWN}")
        self.status.set("" if server else "Sélectionnez un serveur dans les paramètres.")
        self.refresh_readings()
        if self.name:
            self.display(self.name, self.item_id)

    def history_row(self, entry):
        name, item_id, seen = entry
        return Row(name, self.icon(self.resolve_item(name, item_id)), (local_date(seen),))

    def catalog_row(self, item_id):
        item = self.catalog.items[item_id]
        prices = self.get_prices(item.name, item.id)
        quote = prices.buy(1)
        recipe = self.catalog.recipes.get(item.id)
        craft = Amount()
        if recipe:
            if item_id not in self.catalog_costs:
                quantity, ingredients = recipe
                quotes = [
                    self.get_prices(self.catalog.items[part].name, part).buy(count)
                    for part, count in ingredients
                ]
                cost = craft_cost((quote, None) for quote in quotes).market
                self.catalog_costs[item_id] = Amount(
                    cost, f"Production : {format_amount(quantity)}" if quantity > 1 else "", "Incomplet",
                )
            craft = self.catalog_costs[item_id]
        badges = tuple(
            (caption, self.ui_icons[icon])
            for icon, caption, present in (
                ("recette", "Ingrédient de recette", item.id in self.catalog.ingredients),
                ("craft", "Fabricable", recipe),
            )
            if present
        )
        market = Amount(quote[0], lot_note(quote[1])) if quote else Amount()
        return Row(
            item.name or f"Objet nº {item.id}", self.icon(item),
            (Amount(prices.estimated(1)), market, craft),
            badges,
        )

    def open_catalog_item(self, item_id):
        item = self.catalog.items[item_id]
        self.open_item(item.name or f"Objet nº {item.id}", item.id)

    def open_history_item(self, entry):
        name, item_id, seen = entry
        self.open_item(name, item_id)
        if not self.reader:
            self.status.set(f"Dernière identification le {local_date(seen)}")

    def open_item(self, name, item_id):
        self.show_page("Comparaison")
        self.display(name, item_id)

    def resolve_item(self, name, item_id):
        if self.catalog:
            return self.catalog.items.get(item_id) if item_id is not None else self.catalog.identify(name)
        return None

    def get_prices(self, name, item_id=None):
        row = self.prices.get(self.store.item_key(name, item_id))
        if row is not None:
            return row
        if item_id is not None and self.catalog and self.catalog.identify(name):
            return self.prices.get(key(name), Prices())
        return Prices()

    def recipe_for(self, name, item_id, item):
        if item:
            recipe = self.catalog.recipes.get(item.id)
            if not recipe:
                return False
            quantity, parts = recipe
            return quantity, [
                (self.catalog.items[part].name or f"Objet nº {part}", part, count) for part, count in parts
            ]
        old_recipe = self.store.recipe(name) if item_id is None else None
        if isinstance(old_recipe, Recipe):
            return old_recipe.quantity, [(part, None, count) for part, count in old_recipe.ingredients]
        return old_recipe

    def display(self, name, item_id=None, highlight=None):
        self.name = name
        self.item_id = item_id
        if not name:
            self.comparison.pack_forget()
            self.empty.place(relx=.5, rely=.43, anchor="center")
            return
        self.empty.place_forget()
        self.comparison.pack(fill="both", expand=True)
        self.title.set(name)
        self.hover.set("")
        item = self.resolve_item(name, item_id)
        self.item_art.itemconfigure(self.artwork_slot, image=self.icon(item, full_size=True))
        metadata = []
        if item and item.level is not None:
            metadata.append(f"Niveau {item.level}")
        if item and item.kind:
            metadata.append(item.kind)
        self.item_metadata.set(" · ".join(metadata))
        recipe = self.recipe_for(name, item_id, item)
        output, ingredients = recipe if recipe else (1, ())
        prices = self.get_prices(name, item_id)
        target_quote = prices.buy(output)
        estimate_label = "Prix moyen : " if output == 1 else f"Prix moyen ({format_amount(output)} objets) : "
        self.item_average.show(prices.estimated(output), prefix=estimate_label, empty=f"{estimate_label}{UNKNOWN}")
        self.item_market.show(target_quote[0] if target_quote else None, prefix="Prix HDV : ", empty=f"Prix HDV : {UNKNOWN}")
        lot = ""
        if target_quote:
            lot = lot_note(target_quote[1]) if output == 1 else f"Quantité achetée : {format_amount(target_quote[1])}"
        self.item_lot.set(lot)

        self.ingredient_rows = []
        highlighted = None
        for part, part_id, quantity in ingredients:
            part_prices = self.get_prices(part, part_id)
            market, estimated = part_prices.buy(quantity), part_prices.estimated(quantity)
            if highlight is not None and highlight == part_id:
                highlighted = len(self.ingredient_rows)
                self.hover.set(f"Dernier ingrédient lu · {part}")
            self.ingredient_rows.append((part, part_id, quantity, part_prices, market, estimated))
        rows = list(range(len(self.ingredient_rows)))
        self.table.set_rows(rows, reset=True)
        self.comparison.rowconfigure(2, weight=1 if rows else 0)
        if rows:
            self.table.grid()
        else:
            self.table.grid_remove()
        if recipe is False:
            self.recipe_state.set("")
            self.recipe_caption.pack_forget()
            self.cost_cards.grid_remove()
        elif recipe is None:
            self.recipe_state.set("Recette indisponible")
            self.recipe_caption.pack(anchor="w")
            self.cost_cards.grid()
            self.set_craft_costs(None, None)
        else:
            count = len(ingredients)
            self.recipe_state.set(f"{count} ingrédient" + ("s" if count != 1 else ""))
            self.recipe_caption.pack(anchor="w")
            self.cost_cards.grid()
            costs = craft_cost((market, estimated) for _, _, _, _, market, estimated in self.ingredient_rows)
            self.set_craft_costs(costs.market, costs.estimated, costs.missing_market, costs.missing_estimated)
        if highlighted is not None:
            self.table.select(highlighted, reveal=True, notify=True)
        else:
            self.show_details(name, prices)

    def set_craft_costs(self, market, estimate, missing_market=0, missing_estimate=0):
        for label, amount, missing in zip(self.cost_labels, (market, estimate), (missing_market, missing_estimate)):
            label.configure(style="Amount.TLabel" if amount is not None else "Incomplete.TLabel")
            incomplete = f"Incomplet ({missing})" if missing else "Incomplet"
            label.show(amount, empty=incomplete)

    def ingredient_row(self, index):
        name, item_id, quantity, _, market, estimated = self.ingredient_rows[index]
        note = f"{format_amount(market[1])} achetés" if market and market[1] != quantity else ""
        return Row(name, self.icon(self.resolve_item(name, item_id)),
                   (format_amount(quantity), Amount(market[0] if market else None, note), Amount(estimated)))

    def show_ingredient(self, index):
        if index is not None:
            name, _, _, prices, _, _ = self.ingredient_rows[index]
            self.show_details(name, prices)

    def show_details(self, name, prices):
        self.detail_title.set(f"Relevés · {name}")
        for child in self.detail_offers.winfo_children():
            child.destroy()
        if prices.offers:
            for index, (size, (amount, seen)) in enumerate(sorted(prices.offers.items())):
                ttk.Label(self.detail_offers, text=f"Lot de {format_amount(size)}", style="InsetMuted.TLabel").grid(
                    row=index, column=0, sticky="w", padx=(0, 9),
                )
                price = MoneyLabel(self.detail_offers, self.currency, style="DetailAmount.TLabel")
                price.show(amount)
                price.grid(row=index, column=1, sticky="e", padx=(0, 10))
                ttk.Label(self.detail_offers, text=local_date(seen), style="InsetMuted.TLabel").grid(
                    row=index, column=2, sticky="w",
                )
        else:
            message = f"Prix HDV : {UNKNOWN}"
            if prices.no_offers_at:
                message = f"Aucune offre affichée le {local_date(prices.no_offers_at)}"
            ttk.Label(self.detail_offers, text=message, style="InsetMuted.TLabel").grid(sticky="w")

        self.detail_average.show(prices.estimated(1), prefix="Prix moyen : ", empty=f"Prix moyen : {UNKNOWN}")
        self.detail_average_date.set(local_date(prices.average_at) if prices.average_at else "")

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
        self.refresh_catalog_view()
        self.refresh_readings()
        if self.name:
            self.display(self.name, self.item_id)
        if not self.starting:
            self.capture_button.set_enabled(True)

    def update_catalog(self):
        self.refresh_button.set_enabled(False)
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
        self.refresh_button.set_enabled(True)

    def catalog_error(self, error):
        self.catalog_status.set(self.catalog_badge())
        self.refresh_button.set_enabled(True)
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
                    self.icon_images[icon] = round_icon(photo.subsample(max(1, (dimension + 31) // 32)), radius=3)
                    self.item_images[icon] = round_icon(photo.subsample(max(1, (dimension + 63) // 64)))
                    changed = True
                except tk.TclError:
                    pass
        if changed:
            if self.name:
                item = self.resolve_item(self.name, self.item_id)
                self.item_art.itemconfigure(self.artwork_slot, image=self.icon(item, full_size=True))
            self.table.refresh()
            self.history.refresh()
            self.catalog_list.refresh()
        self.root.after(120, self.apply_icons)

    def settings(self):
        dialog, content, actions = dialog_shell(self.root, "Paramètres")
        servers = {key(name): name for name in self.store.servers()}
        added = {}
        selected = tk.StringVar(dialog, self.server.get())
        new_name = tk.StringVar(dialog)
        feedback = tk.StringVar(dialog)
        ttk.Label(content, text="Serveur enregistré", style="Section.TLabel").pack(anchor="w")
        server_controls = ttk.Frame(content, style="Surface.TFrame")
        server_controls.pack(fill="x", pady=(5, 15))
        selector = ttk.Combobox(
            server_controls, state="readonly", textvariable=selected, width=29, values=list(servers.values()),
        )
        selector.pack(side="left", fill="x", expand=True)

        ttk.Label(content, text="Ajouter un serveur", style="Section.TLabel").pack(anchor="w")
        group = ttk.Frame(content, style="Surface.TFrame")
        group.pack(fill="x", pady=(5, 3))
        field = ttk.Entry(group, textvariable=new_name)
        field.pack(side="left", fill="x", expand=True)
        ttk.Label(content, textvariable=feedback, style="SurfaceMuted.TLabel", wraplength=355).pack(anchor="w")

        tk.Frame(content, height=1, background=BORDER).pack(fill="x", pady=(13, 10))
        ttk.Label(content, text="Comment utiliser Dofus Prix", style="Section.TLabel").pack(anchor="w", pady=(0, 5))
        steps = (
            "Choisissez votre serveur et placez les fenêtres de Dofus et de Dofus Prix côte à côte.",
            "Cliquez sur « Démarrer la lecture ». Laissez une infobulle, une recette ou une offre en HDV visible environ deux secondes.",
            "Survolez les ingrédients pour relever leur prix moyen et consultez leurs offres en HDV pour compléter le prix craft.",
            "Double-cliquez sur un objet du catalogue ou de l’historique pour ouvrir sa fiche.",
        )
        for index, step in enumerate(steps, 1):
            ttk.Label(
                content, text=f"{index}. {step}", style="SurfaceMuted.TLabel", wraplength=475, justify="left",
            ).pack(anchor="w", pady=2)

        def add():
            name = clean_name(new_name.get())
            if not name:
                feedback.set("Saisissez le nom du serveur à ajouter.")
                return
            canonical = servers.setdefault(key(name), name)
            added[key(canonical)] = canonical
            selector.configure(values=list(servers.values()))
            selected.set(canonical)
            new_name.set("")
            feedback.set("Serveur sélectionné. Validez pour l’utiliser.")

        def save():
            try:
                self.store.set_active_server(selected.get(), added=added.values())
            except (ValueError, sqlite3.Error) as error:
                feedback.set(str(error))
                return
            self.server.set(self.store.active_server())
            dialog.destroy()

        def delete(name, *, confirmed=False):
            if not name:
                return
            try:
                self.store.delete_server(name, confirmed=confirmed)
            except ServerHasPrices:
                self.confirm_server_deletion(dialog, name, lambda: delete(name, confirmed=True))
                return
            except sqlite3.Error as error:
                feedback.set(str(error))
                return
            servers.pop(key(name), None)
            added.pop(key(name), None)
            selector.configure(values=list(servers.values()))
            if key(self.server.get()) == key(name):
                self.server.set(self.store.active_server())
            selected.set(self.server.get() or next(iter(servers.values()), ""))
            feedback.set(f"Serveur « {name} » supprimé.")

        remove = GameButton(server_controls, "Supprimer", lambda: delete(selected.get()))
        remove.pack(side="right", padx=(6, 0))
        remove.set_enabled(bool(selected.get()))
        selected.trace_add("write", lambda *_: remove.set_enabled(bool(selected.get())))
        GameButton(group, "Ajouter", add).pack(side="right", padx=(6, 0))
        field.bind("<Return>", lambda _: add())
        GameButton(actions, "Valider", save, primary=True, width=114).pack(side="right")
        GameButton(actions, "Annuler", dialog.destroy, width=114).pack(side="right", padx=(0, 7))
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        show_dialog(dialog, self.root, selector if servers else field)

    def confirm_server_deletion(self, parent, name, on_delete):
        dialog, content, actions = dialog_shell(parent, "Supprimer le serveur ?")
        ttk.Label(
            content, text=f"Les prix relevés et l’historique de « {name} » seront supprimés définitivement.",
            style="SurfaceMuted.TLabel", wraplength=380,
        ).pack(anchor="w")

        def close(confirm=False):
            dialog.destroy()
            parent.grab_set()
            parent.focus_set()
            if confirm:
                on_delete()

        GameButton(actions, "Supprimer", lambda: close(True), primary=True).pack(side="right")
        cancel = GameButton(actions, "Annuler", close)
        cancel.pack(side="right", padx=(0, 7))
        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.bind("<Escape>", lambda _: close())
        show_dialog(dialog, parent, cancel)

    def toggle_reader(self):
        if self.reader is not None:
            self.stop_reader("Lecture arrêtée.")
            return
        server = clean_name(self.server.get())
        if not server:
            self.settings()
            return
        self.starting = True
        self.capture_button.set_enabled(False)
        self.settings_button.set_enabled(False)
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
        GameButton(actions, "Démarrer", choose, primary=True, width=130).pack(side="right")
        GameButton(actions, "Annuler", cancel, width=130).pack(side="right", padx=(0, 7))
        show_dialog(dialog, self.root, selection)

    def start_reader(self, window, server):
        try:
            process = watch(window)
        except OSError as error:
            self.reader_error(error)
            return
        self.reader = process
        self.starting = False
        self.capture_button.set_label("Arrêter la lecture", primary=False)
        self.capture_button.set_enabled(True)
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
        self.refresh_readings()
        if target:
            self.display(target.name, target.id, highlight)

    def stop_reader(self, status):
        process = self.reader
        self.reader = None
        self.starting = False
        if process and process.poll() is None:
            process.terminate()
        self.settings_button.set_enabled(True)
        self.capture_button.set_label("Démarrer la lecture", primary=True)
        self.capture_button.set_enabled(self.catalog is not None)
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
        close = GameButton(actions, "Fermer", dialog.destroy, primary=True)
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
