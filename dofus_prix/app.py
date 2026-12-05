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
from .assets import load_icons, round_icon, rounded_image
from .catalog import fetch_icon, load_catalog, normalize, refresh_catalog
from .chrome import bind_top_resize, bind_window_drag, remove_native_caption, restore_window_placement, window_placement
from .controls import GameButton, InlineDialog, SearchBox, Tabs
from .model import (
    UNKNOWN, Prices, Recipe, ServerHasPrices, Store, clean_name, craft_cost, format_amount, key, shared_reading_date,
)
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
        root.withdraw()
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
        self.exclusions = {}
        self.prices = {}
        self.catalog_costs = {}
        self.active_tab = None
        self.custom_header = False
        root.title(f"Dofus Prix {VERSION}")
        root.geometry("1050x780")
        root.minsize(620, 640)
        root.protocol("WM_DELETE_WINDOW", self.close)
        configure_theme(root)
        self.ui_icons = load_icons(root)
        self.currency = self.ui_icons["kamas-compact"]
        self.large_currency = self.ui_icons["kamas"]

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
        self.exclusion_caption = tk.StringVar(root)
        self.detail_shared_date = tk.StringVar(root)
        self.detail_average_date = tk.StringVar(root)

        self.build_layout()
        self.show_page("Comparaison")
        self.root.bind("<Map>", self.schedule_window_header, add="+")
        self.server.trace_add("write", self.server_changed)
        self.query.trace_add("write", lambda *_: self.refresh_catalog_view(reset=True))
        self.history_query.trace_add("write", lambda *_: self.refresh_history_view(reset=True))
        self.server_changed()
        for _ in range(3):
            Thread(target=self.load_icons, daemon=True).start()
        self.root.after(120, self.apply_icons)
        self.run_job(lambda: load_catalog(self.data_path / "catalogue.json"), self.loaded_catalog,
                     lambda _: self.update_catalog())
        root.update_idletasks()
        self.configure_window_header()
        self.show_saved_window()

    def show_saved_window(self):
        saved = self.store.window_placement()
        if saved is not None:
            *bounds, maximized = saved
            if restore_window_placement(self.root, bounds) and maximized:
                self.root.state("zoomed")
                return
        self.root.deiconify()

    def build_layout(self):
        self.header = ttk.Frame(self.root, style="Wine.TFrame", padding=(14, 5))
        self.header.pack(fill="x")
        self.header.columnconfigure((0, 2), weight=1, uniform="header")
        self.version_label = ttk.Label(self.header, text=VERSION, style="Version.TLabel")
        self.version_label.grid(row=0, column=0, sticky="w")
        self.app_title = ttk.Label(self.header, text="Dofus Prix", style="Wine.TLabel")
        self.app_title.grid(row=0, column=1)
        header_actions = ttk.Frame(self.header, style="Wine.TFrame")
        header_actions.grid(row=0, column=2, sticky="e")
        self.settings_button = GameButton(
            header_actions, "", self.settings, image=self.ui_icons["parametres"], background=WINE, flat=True,
        )
        self.settings_button.pack(side="left", padx=(0, 8))
        self.window_actions = ttk.Frame(header_actions, style="Wine.TFrame")
        window_button = {"background": WINE, "flat": True, "width": 32}
        minimize = GameButton(self.window_actions, "", self.root.iconify, image=self.ui_icons["reduire"], **window_button)
        self.maximize_button = GameButton(
            self.window_actions, "", self.toggle_maximized, image=self.ui_icons["agrandir"], **window_button,
        )
        close = GameButton(self.window_actions, "", self.close, image=self.ui_icons["fermer"], **window_button)
        for control in (minimize, self.maximize_button, close):
            control.pack(side="left")
        tk.Frame(self.root, background=WINE_EDGE, height=1).pack(fill="x")

        pages = ("Comparaison", "Catalogue", "Historique")
        self.tabs = Tabs(self.root, pages, self.show_page)
        self.tabs.pack(fill="x")

        footer = ttk.Frame(self.root, style="Surface.TFrame", padding=(16, 8))
        footer.pack(side="bottom", fill="x")
        self.capture_button = GameButton(
            footer, "Démarrer la lecture", self.toggle_reader, primary=True, image=self.ui_icons["lecture"],
            width=235, icon_offset=2,
        )
        self.capture_button.set_enabled(False)
        self.capture_button.pack(side="right")
        ttk.Label(footer, textvariable=self.server_caption, style="SurfaceMuted.TLabel").pack(
            side="left", padx=(0, 12),
        )
        status = ttk.Label(footer, textvariable=self.status, style="Small.TLabel", wraplength=430, justify="left")
        status.pack(side="left", fill="x", expand=True)
        status.bind("<Configure>", lambda event: status.configure(wraplength=max(100, event.width)))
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

    def schedule_window_header(self, event):
        if event.widget == self.root:
            self.root.after_idle(self.configure_window_header)

    def configure_window_header(self):
        dark_caption(self.root)
        if not remove_native_caption(self.root):
            return
        if self.custom_header:
            return
        self.custom_header = True
        self.window_actions.pack(side="left")
        bind_window_drag(self.root, self.header, self.version_label, self.app_title)
        self.top_resize = tk.Frame(self.header, height=5, background=WINE, cursor="sb_v_double_arrow")
        bind_top_resize(self.root, self.top_resize)
        self.root.bind("<Configure>", self.update_maximize_button, add="+")
        self.update_maximize_button()

    def toggle_maximized(self):
        self.root.state("normal" if self.root.state() == "zoomed" else "zoomed")

    def update_maximize_button(self, event=None):
        if event is not None and event.widget != self.root:
            return
        maximized = self.root.state() == "zoomed"
        icon = self.ui_icons["restaurer" if maximized else "agrandir"]
        if event is None or self.maximize_button.image != icon:
            self.maximize_button.image = icon
            self.maximize_button.draw()
            if maximized:
                self.top_resize.place_forget()
            else:
                self.top_resize.place(x=0, y=0, relwidth=1, bordermode="ignore")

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
        self.catalog_search = SearchBox(controls, self.query, self.ui_icons["recherche"], width=213)
        self.catalog_search.pack(side="left")
        self.refresh_button = GameButton(controls, "Actualiser", self.update_catalog)
        self.refresh_button.pack(side="right")
        self.catalog_list = RowList(
            parent, (("Prix moyen", 116), ("Prix HDV", 124), ("Prix craft", 112)),
            self.catalog_row, self.currency, open_item=self.open_catalog_item,
        )
        self.catalog_list.pack(fill="both", expand=True, padx=10)
        summary = ttk.Frame(parent, style="Surface.TFrame", padding=(12, 9))
        summary.pack(fill="x")
        ttk.Label(summary, textvariable=self.catalog_count, style="Small.TLabel").pack(side="right")

    def build_history(self, parent):
        controls = ttk.Frame(parent, style="Surface.TFrame", padding=(12, 9))
        controls.pack(fill="x")
        self.history_search = SearchBox(controls, self.history_query, self.ui_icons["recherche"], width=213)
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
        self.item_border = rounded_image(self.item_art, 70, 70, 8, BORDER)
        self.item_background = rounded_image(self.item_art, 68, 68, 7, RAISED)
        self.item_art.create_image(36, 36, image=self.item_border)
        self.item_art.create_image(36, 36, image=self.item_background)
        self.artwork_slot = self.item_art.create_image(36, 36)
        self.artwork_corners = self.item_art.create_image(36, 36)
        self.artwork_mask = None
        heading = ttk.Frame(overview, style="Surface.TFrame")
        heading.pack(side="left", fill="both", expand=True)
        title = ttk.Label(heading, textvariable=self.title, style="Heading.TLabel", wraplength=380)
        title.pack(anchor="w")
        heading.bind("<Configure>", lambda event: title.configure(wraplength=max(120, event.width - 4)))
        ttk.Label(heading, textvariable=self.item_metadata, style="SurfaceMuted.TLabel").pack(anchor="w")
        self.recipe_caption = ttk.Label(heading, textvariable=self.recipe_state, style="Small.TLabel")
        self.recipe_caption.pack(anchor="w")

        prices = ttk.Frame(overview, style="Surface.TFrame")
        prices.pack(side="right", anchor="e", padx=(9, 0))
        self.item_market = MoneyLabel(prices, self.currency, style="ItemPrice.TLabel")
        self.item_market.pack(anchor="e")
        self.item_lot_label = ttk.Label(prices, textvariable=self.item_lot, style="Small.TLabel")
        self.item_average = MoneyLabel(prices, self.currency, style="ItemAverage.TLabel")
        self.item_average.pack(anchor="e")

        self.cost_cards = ttk.Frame(self.comparison, style="Surface.TFrame", padding=(12, 0, 12, 8))
        self.cost_cards.grid(row=1, column=0, sticky="ew")
        self.cost_cards.columnconfigure((0, 1, 2), weight=1, uniform="prices")
        self.cost_labels = []
        for column, label in enumerate(("Prix du craft", "Prix du craft estimé", "Économie")):
            card = ttk.Frame(self.cost_cards, style="Raised.TFrame", padding=(10, 5))
            card.grid(row=0, column=column, padx=(0, 6) if column < 2 else 0, sticky="ew")
            ttk.Label(card, text=label, style="AmountLabel.TLabel").pack(anchor="w")
            value = MoneyLabel(card, self.large_currency, style="Incomplete.TLabel")
            value.pack(anchor="w")
            self.cost_labels.append(value)

        self.recipe_actions = ttk.Frame(self.comparison, style="Surface.TFrame", padding=(12, 0, 12, 6))
        self.recipe_actions.grid(row=2, column=0, sticky="ew")
        ttk.Label(self.recipe_actions, textvariable=self.exclusion_caption, style="Small.TLabel").pack(side="left")
        adjust = GameButton(self.recipe_actions, "Ajuster les quantités", self.adjust_recipe)
        adjust.configure(height=29)
        adjust.pack(side="right")

        self.table = RowList(
            self.comparison, (("Quantité", 65), ("Prix HDV", 120), ("Prix moyen", 116)),
            self.ingredient_row, self.currency, name_heading="Ingrédient", select_item=self.show_ingredient,
        )
        self.table.grid(row=3, column=0, sticky="nsew", padx=12)
        self.build_details(self.comparison)

    def build_details(self, parent):
        details = ttk.Frame(parent, style="Inset.TFrame", padding=(10, 6))
        details.grid(row=4, column=0, sticky="ew", padx=12, pady=(8, 8))
        details.columnconfigure(0, weight=1)
        self.detail_offers = ttk.Frame(details, style="Inset.TFrame")
        self.detail_offers.grid(row=0, column=0, sticky="nw")
        estimate = ttk.Frame(details, style="Inset.TFrame")
        estimate.grid(row=0, column=1, sticky="ne", padx=(8, 0))
        self.detail_average = MoneyLabel(estimate, self.currency, style="DetailAmount.TLabel")
        self.detail_average.pack(anchor="e")
        self.average_date_label = ttk.Label(estimate, textvariable=self.detail_average_date, style="InsetMuted.TLabel")
        self.shared_date_label = ttk.Label(details, textvariable=self.detail_shared_date, style="InsetMuted.TLabel")
        self.shared_date_label.grid(row=1, column=0, columnspan=2, sticky="e")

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
        self.server_caption.set(server or UNKNOWN)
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
                    cost, f"Production : {format_amount(quantity)}" if quantity > 1 else "", "Incomplet", market=True,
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
        market = Amount(quote[0], lot_note(quote[1]), market=True) if quote else Amount()
        return Row(
            item.name or f"Objet nº {item.id}", self.icon(item),
            (Amount(prices.estimated(1)), market, craft),
            badges,
        )

    def open_catalog_item(self, item_id):
        item = self.catalog.items[item_id]
        self.open_item(item.name or f"Objet nº {item.id}", item.id)

    def open_history_item(self, entry):
        name, item_id, _ = entry
        self.open_item(name, item_id)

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
        item = self.resolve_item(name, item_id)
        self.show_item_art(item)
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
        if lot:
            self.item_lot_label.pack(anchor="e", before=self.item_average)
        else:
            self.item_lot_label.pack_forget()

        self.ingredient_rows = []
        highlighted = None
        excluded = self.exclusions.get(self.recipe_key(name, item_id), {})
        excluded_total = 0
        for part, part_id, quantity in ingredients:
            removed = min(quantity, excluded.get(Store.item_key(part, part_id), 0))
            excluded_total += removed
            quantity -= removed
            if not quantity:
                continue
            part_prices = self.get_prices(part, part_id)
            market, estimated = part_prices.buy(quantity), part_prices.estimated(quantity)
            if highlight is not None and highlight == part_id:
                highlighted = len(self.ingredient_rows)
            self.ingredient_rows.append((part, part_id, quantity, part_prices, market, estimated))
        rows = list(range(len(self.ingredient_rows)))
        self.table.set_rows(rows, reset=True)
        self.comparison.rowconfigure(3, weight=1 if rows else 0)
        if rows:
            self.table.grid()
        else:
            self.table.grid_remove()
        if recipe is False:
            self.recipe_state.set("")
            self.recipe_caption.pack_forget()
            self.cost_cards.grid_remove()
            self.recipe_actions.grid_remove()
        elif recipe is None:
            self.recipe_state.set("Recette indisponible")
            self.recipe_caption.pack(anchor="w")
            self.cost_cards.grid()
            self.recipe_actions.grid_remove()
            self.set_craft_costs(None, None)
        else:
            count = len(ingredients)
            self.recipe_state.set(f"{count} ingrédient" + ("s" if count != 1 else ""))
            self.recipe_caption.pack(anchor="w")
            self.cost_cards.grid()
            self.recipe_actions.grid()
            exclusion_label = ""
            if excluded_total:
                unit = "unité exclue" if excluded_total == 1 else "unités exclues"
                exclusion_label = f"Achat restant · {format_amount(excluded_total)} {unit}"
            self.exclusion_caption.set(exclusion_label)
            costs = craft_cost((market, estimated) for _, _, _, _, market, estimated in self.ingredient_rows)
            savings = target_quote[0] - costs.market if target_quote and costs.market is not None else None
            self.set_craft_costs(costs.market, costs.estimated, costs.missing_market, costs.missing_estimated, savings)
        if highlighted is not None:
            self.table.select(highlighted, reveal=True, notify=True)
        else:
            self.show_details(prices)

    def set_craft_costs(self, market, estimate, missing_market=0, missing_estimate=0, savings=None):
        for label, amount, missing, style in zip(
            self.cost_labels, (market, estimate), (missing_market, missing_estimate),
            ("Amount.TLabel", "Estimated.TLabel"),
        ):
            label.configure(style=style if amount is not None else "Incomplete.TLabel")
            incomplete = f"Incomplet ({missing})" if missing else "Incomplet"
            label.show(amount, empty=incomplete)
        savings_label = self.cost_labels[2]
        style = "Savings.TLabel"
        if savings:
            style = "Positive.TLabel" if savings > 0 else "Negative.TLabel"
        savings_label.configure(style=style)
        savings_label.show(savings, signed=True)

    def recipe_key(self, name, item_id):
        return key(self.server.get()), Store.item_key(name, item_id)

    def adjust_recipe(self):
        name, item_id = self.name, self.item_id
        if not name:
            return
        recipe = self.recipe_for(name, item_id, self.resolve_item(name, item_id))
        if not recipe:
            return
        _, ingredients = recipe
        recipe_key = self.recipe_key(name, item_id)
        saved = self.exclusions.get(recipe_key, {})
        dialog = InlineDialog(self.root, "Ajuster les quantités")
        content, actions = dialog.body, dialog.actions
        ttk.Label(content, text=name, style="Section.TLabel", wraplength=480).grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 7),
        )
        for column, heading in enumerate(("Ingrédient", "Requis", "À exclure")):
            ttk.Label(content, text=heading, style="Small.TLabel").grid(row=1, column=column, padx=(0, 8), sticky="w")
        inputs = []
        for row, (part, part_id, quantity) in enumerate(ingredients, 2):
            part_key = Store.item_key(part, part_id)
            variable = tk.StringVar(dialog, str(min(quantity, saved.get(part_key, 0))))
            ttk.Label(content, text=part, style="Surface.TLabel", wraplength=265).grid(
                row=row, column=0, sticky="w", padx=(0, 10),
            )
            ttk.Label(content, text=format_amount(quantity), style="SurfaceMuted.TLabel").grid(
                row=row, column=1, sticky="w", padx=(0, 8),
            )
            field = ttk.Entry(content, textvariable=variable, width=8)
            field.grid(row=row, column=2, padx=(0, 6), pady=2, sticky="w")
            button = GameButton(content, "Tout", lambda field_value=variable, count=quantity: field_value.set(str(count)))
            button.configure(height=27)
            button.grid(row=row, column=3, sticky="e")
            inputs.append((part_key, part, quantity, variable, field))
        feedback = tk.StringVar(dialog)
        ttk.Label(content, textvariable=feedback, style="SurfaceMuted.TLabel", wraplength=460).grid(
            row=len(inputs) + 2, column=0, columnspan=4, sticky="w", pady=(6, 0),
        )

        def reset():
            for _, _, _, variable, _ in inputs:
                variable.set("0")
            feedback.set("")

        def save():
            values = {}
            for part_key, part, quantity, variable, field in inputs:
                text = variable.get().strip()
                if not text.isascii() or not text.isdecimal() or len(text) > 6 or int(text) > quantity:
                    feedback.set(f"{part} : saisissez un nombre de 0 à {format_amount(quantity)}.")
                    field.focus_set()
                    return
                if int(text):
                    values[part_key] = int(text)
            if values:
                self.exclusions[recipe_key] = values
            else:
                self.exclusions.pop(recipe_key, None)
            dialog.close()
            if self.name:
                self.display(self.name, self.item_id)

        GameButton(actions, "Valider", save, primary=True).pack(side="right")
        GameButton(actions, "Annuler", dialog.close).pack(side="right", padx=(0, 6))
        GameButton(actions, "Réinitialiser", reset).pack(side="left", padx=(0, 10))
        for _, _, _, variable, field in inputs:
            variable.trace_add("write", lambda *_: feedback.set(""))
            field.bind("<Return>", lambda _: save())
        dialog.open(inputs[0][4])

    def ingredient_row(self, index):
        name, item_id, quantity, _, market, estimated = self.ingredient_rows[index]
        note = f"{format_amount(market[1])} achetés" if market and market[1] != quantity else ""
        return Row(name, self.icon(self.resolve_item(name, item_id)),
                   (format_amount(quantity), Amount(market[0] if market else None, note, market=True), Amount(estimated)))

    def show_ingredient(self, index):
        if index is not None:
            self.show_details(self.ingredient_rows[index][3])

    def show_details(self, prices):
        for child in self.detail_offers.winfo_children():
            child.destroy()
        offers = sorted((prices.offers or {}).items())
        market_dates = [quote[1] for _, quote in offers] or [prices.no_offers_at]
        common, individual = shared_reading_date(market_dates + [prices.average_at])
        if offers:
            for index, (size, (amount, _)) in enumerate(offers):
                ttk.Label(self.detail_offers, text=f"Lot de {format_amount(size)}", style="InsetMuted.TLabel").grid(
                    row=index, column=0, sticky="w", padx=(0, 9),
                )
                price = MoneyLabel(self.detail_offers, self.currency, style="MarketAmount.TLabel")
                price.show(amount)
                price.grid(row=index, column=1, sticky="e", padx=(0, 10))
                if individual[index]:
                    ttk.Label(self.detail_offers, text=local_date(individual[index]), style="InsetMuted.TLabel").grid(
                        row=index, column=2, sticky="w",
                    )
        else:
            message = f"Prix HDV : {UNKNOWN}"
            if prices.no_offers_at:
                message = "Aucune offre affichée"
                if individual[0]:
                    message += f" le {local_date(individual[0])}"
            ttk.Label(self.detail_offers, text=message, style="InsetMuted.TLabel").grid(sticky="w")

        self.detail_average.show(prices.estimated(1), prefix="Prix moyen : ", empty=f"Prix moyen : {UNKNOWN}")
        self.detail_average_date.set(local_date(individual[-1]) if individual[-1] else "")
        if individual[-1]:
            self.average_date_label.pack(anchor="e")
        else:
            self.average_date_label.pack_forget()
        if common:
            prefix = "Date commune : " if any(individual) else ""
            self.detail_shared_date.set(prefix + local_date(common))
            self.shared_date_label.grid()
        else:
            self.shared_date_label.grid_remove()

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
            count = len(self.catalog.recipes)
            recipes = "recette" if count == 1 else "recettes"
            return f"Version {self.catalog.version} · {format_amount(count)} {recipes}"
        return "Catalogue indisponible"

    def loaded_catalog(self, catalog):
        if catalog:
            self.use_catalog(catalog)
        self.update_catalog()

    def use_catalog(self, catalog):
        self.catalog = catalog
        self.catalog_status.set(self.catalog_badge())
        self.refresh_catalog_view()
        self.refresh_readings()
        if self.name:
            self.display(self.name, self.item_id)
        if not self.starting:
            self.capture_button.set_enabled(True)

    def update_catalog(self):
        self.refresh_button.set_enabled(False)
        if self.catalog is None:
            self.catalog_status.set("Vérification du catalogue…")
        version = self.catalog.version if self.catalog else None
        self.run_job(
            lambda: refresh_catalog(self.data_path / "catalogue.json", version),
            self.catalog_updated, self.catalog_error,
        )

    def catalog_updated(self, catalog):
        if catalog:
            self.use_catalog(catalog)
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

    def show_item_art(self, item):
        image = self.icon(item, full_size=True)
        self.item_art.itemconfigure(self.artwork_slot, image=image)
        if image:
            width, height = image.width(), image.height()
            mask = self.artwork_mask
            if mask is None or (width, height) != (mask.width(), mask.height()):
                self.artwork_mask = rounded_image(self.item_art, width, height, 7, RAISED, cutout=True)
        self.item_art.itemconfigure(self.artwork_corners, image=self.artwork_mask if image else "")

    def apply_icons(self):
        changed = False
        while not self.icon_results.empty():
            icon, payload = self.icon_results.get_nowait()
            if payload:
                try:
                    photo = tk.PhotoImage(master=self.root, data=payload)
                    dimension = max(photo.width(), photo.height())
                    self.icon_images[icon] = round_icon(photo.subsample(max(1, (dimension + 31) // 32)), radius=5)
                    self.item_images[icon] = photo.subsample(max(1, (dimension + 63) // 64))
                    changed = True
                except tk.TclError:
                    pass
        if changed:
            if self.name:
                item = self.resolve_item(self.name, self.item_id)
                self.show_item_art(item)
            self.table.refresh()
            self.history.refresh()
            self.catalog_list.refresh()
        self.root.after(120, self.apply_icons)

    def settings(self):
        dialog = InlineDialog(self.root, "Paramètres")
        content, actions = dialog.body, dialog.actions
        servers = {key(name): name for name in self.store.servers()}
        added = {}
        selected = tk.StringVar(dialog, self.server.get())
        new_name = tk.StringVar(dialog)
        feedback = tk.StringVar(dialog)
        last_reading = tk.StringVar(dialog)
        ttk.Label(content, text="Serveur enregistré", style="Section.TLabel").pack(anchor="w")
        server_controls = ttk.Frame(content, style="Surface.TFrame")
        server_controls.pack(fill="x", pady=(5, 3))
        selector = ttk.Combobox(
            server_controls, state="readonly", textvariable=selected, width=29, values=list(servers.values()),
        )
        selector.pack(side="left", fill="x", expand=True)
        ttk.Label(content, textvariable=last_reading, style="Small.TLabel").pack(anchor="w", pady=(0, 10))

        ttk.Label(content, text="Ajouter un serveur", style="Section.TLabel").pack(anchor="w")
        group = ttk.Frame(content, style="Surface.TFrame")
        group.pack(fill="x", pady=(5, 3))
        field = ttk.Entry(group, textvariable=new_name)
        field.pack(side="left", fill="x", expand=True)
        ttk.Label(content, textvariable=feedback, style="SurfaceMuted.TLabel", wraplength=355).pack(anchor="w")

        tk.Frame(content, height=1, background=BORDER).pack(fill="x", pady=(13, 10))
        ttk.Label(content, text="Catalogue", style="Section.TLabel").pack(anchor="w")
        ttk.Label(content, textvariable=self.catalog_status, style="Small.TLabel").pack(anchor="w", pady=(2, 0))
        tk.Frame(content, height=1, background=BORDER).pack(fill="x", pady=(10, 10))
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
            dialog.close()

        def delete(name, *, confirmed=False):
            if not name:
                return
            try:
                self.store.delete_server(name, confirmed=confirmed)
            except ServerHasPrices:
                self.confirm_server_deletion(name, lambda: delete(name, confirmed=True))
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

        def update_selection(*_):
            server = selected.get()
            remove.set_enabled(bool(server))
            seen = self.store.latest_reading(server) if server else None
            last_reading.set(f"Dernière lecture le {local_date(seen)}" if seen else f"Dernière lecture : {UNKNOWN}")

        remove = GameButton(server_controls, "Supprimer", lambda: delete(selected.get()))
        remove.pack(side="right", padx=(6, 0))
        selected.trace_add("write", update_selection)
        update_selection()
        GameButton(group, "Ajouter", add).pack(side="right", padx=(6, 0))
        field.bind("<Return>", lambda _: add())
        GameButton(actions, "Valider", save, primary=True, width=114).pack(side="right")
        GameButton(actions, "Annuler", dialog.close, width=114).pack(side="right", padx=(0, 7))
        dialog.open(selector if servers else field)

    def confirm_server_deletion(self, name, on_delete):
        dialog = InlineDialog(self.root, "Supprimer le serveur ?")
        content, actions = dialog.body, dialog.actions
        ttk.Label(
            content, text=f"Les prix relevés et l’historique de « {name} » seront supprimés définitivement.",
            style="SurfaceMuted.TLabel", wraplength=380,
        ).pack(anchor="w")

        def close(confirm=False):
            dialog.close()
            if confirm:
                on_delete()

        GameButton(actions, "Supprimer", lambda: close(True), primary=True).pack(side="right")
        cancel = GameButton(actions, "Annuler", close)
        cancel.pack(side="right", padx=(0, 7))
        dialog.open(cancel)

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
        dialog = InlineDialog(
            self.root, "Choisir une fenêtre Dofus", on_dismiss=lambda: self.stop_reader("Lecture annulée."),
        )
        content, actions = dialog.body, dialog.actions
        ttk.Label(content, text=f"Serveur · {server}", style="SurfaceMuted.TLabel").pack(anchor="w")
        selection = ttk.Combobox(
            content, state="readonly", width=46,
            values=[f"{window['title']} (PID {window['process_id']})" for window in windows],
        )
        selection.current(0)
        selection.pack(fill="x", pady=(8, 0))

        def choose():
            window = windows[selection.current()]
            dialog.close()
            self.start_reader(window, server)

        GameButton(actions, "Démarrer", choose, primary=True, width=130).pack(side="right")
        GameButton(actions, "Annuler", dialog.dismiss, width=130).pack(side="right", padx=(0, 7))
        dialog.open(selection)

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
        try:
            placement = window_placement(self.root)
            if placement is not None:
                self.store.set_window_placement(placement)
        finally:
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
