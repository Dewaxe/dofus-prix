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
from tkinter import messagebox, ttk

from . import VERSION
from .catalog import fetch_icon, load_catalog, refresh_catalog
from .model import Recipe, Store, clean_name, kamas, key
from .scan import scan_frame
from .windows import game_windows, watch


BG = "#101720"
PANEL = "#182430"
INPUT = "#0e1924"
TEXT = "#eef3f8"
MUTED = "#b4c3d1"
ACCENT = "#67e0b7"
SELECTION = "#254455"


def configure_theme(root):
    root.configure(background=BG)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BG, foreground=TEXT, font=("Segoe UI", 10))
    style.configure("TButton", background=PANEL, bordercolor="#405466", padding=(11, 6))
    style.map("TButton", background=[("active", SELECTION)], foreground=[("disabled", MUTED)])
    style.configure("Accent.TButton", background=ACCENT, foreground=INPUT, bordercolor=ACCENT)
    style.map("Accent.TButton", background=[("disabled", PANEL), ("active", "#95f4d5")])
    style.configure("TEntry", fieldbackground=INPUT, insertcolor=TEXT, padding=(6, 4))
    style.map("TEntry", fieldbackground=[("disabled", PANEL)])
    style.configure("TCombobox", fieldbackground=INPUT, arrowcolor=TEXT, padding=4)
    style.map("TCombobox", fieldbackground=[("readonly", INPUT)], selectbackground=[("readonly", INPUT)])
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Heading.TLabel", font=("Segoe UI Semibold", 18))
    style.configure("Section.TLabel", font=("Segoe UI Semibold", 12))
    style.configure("Card.TFrame", background=PANEL)
    style.configure("Card.TLabel", background=PANEL, foreground=MUTED)
    style.configure("Amount.TLabel", background=PANEL, foreground=ACCENT, font=("Segoe UI Semibold", 19))
    style.configure("Treeview", background=INPUT, fieldbackground=INPUT, rowheight=38, borderwidth=0)
    style.map("Treeview", background=[("selected", SELECTION)], foreground=[("selected", TEXT)])
    style.configure("Treeview.Heading", background=PANEL, foreground=TEXT, padding=(7, 6))
    style.map("Treeview.Heading", background=[("active", PANEL)])
    root.option_add("*TCombobox*Listbox.background", INPUT)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", SELECTION)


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
        self.requested_icons = set()
        self.icon_jobs = Queue()
        self.icon_results = Queue()
        self.name = None
        self.item_id = None
        self.rows = {}
        self.row_items = {}
        self.history_names = {}
        self.root.title(f"Dofus Prix {VERSION}")
        self.root.geometry("1020x690")
        self.root.minsize(890, 650)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        configure_theme(root)

        servers = store.servers()
        self.server = tk.StringVar(root, servers[0] if len(servers) == 1 else "")
        self.status = tk.StringVar(root, "Sélectionnez le serveur utilisé dans Dofus.")
        self.catalog_status = tk.StringVar(root, "Chargement du catalogue…")
        self.title = tk.StringVar(root, "Aucun objet sélectionné")
        self.recipe_state = tk.StringVar(root)
        self.craft_hdv = tk.StringVar(root, "—")
        self.craft_average = tk.StringVar(root, "—")
        self.details = tk.StringVar(root, "Sélectionnez une ligne pour voir les prix relevés.")
        self.hover = tk.StringVar(root)

        page = ttk.Frame(root, padding=20)
        page.pack(fill="both", expand=True)
        header = ttk.Frame(page)
        header.pack(fill="x", pady=(0, 15))
        ttk.Label(header, text="Dofus Prix", style="Heading.TLabel").pack(side="left")
        ttk.Label(header, text=VERSION, style="Muted.TLabel").pack(side="left", padx=12)
        self.capture_button = ttk.Button(
            header, text="Démarrer la lecture", command=self.toggle_reader, style="Accent.TButton", state="disabled",
        )
        self.capture_button.pack(side="right")
        self.server_box = ttk.Combobox(header, textvariable=self.server, values=servers, width=19)
        self.server_box.pack(side="right", padx=(6, 12))
        ttk.Label(header, text="Serveur").pack(side="right")

        content = ttk.Frame(page)
        content.pack(fill="both", expand=True)
        sidebar = ttk.Frame(content, padding=(0, 0, 14, 0))
        sidebar.pack(side="left", fill="y")
        ttk.Label(sidebar, text="Historique", style="Section.TLabel").pack(anchor="w", pady=(0, 8))
        self.history = ttk.Treeview(sidebar, show="tree", selectmode="browse", height=12)
        self.history.column("#0", width=204, stretch=False)
        history_scroll = ttk.Scrollbar(sidebar, orient="vertical", command=self.history.yview)
        history_scroll.pack(side="right", fill="y")
        self.history.configure(yscrollcommand=history_scroll.set)
        self.history.pack(side="left", fill="y", expand=True)
        self.history.bind("<<TreeviewSelect>>", self.select_history)

        main = ttk.Frame(content)
        main.pack(side="left", fill="both", expand=True)
        overview = ttk.Frame(main)
        overview.pack(fill="x", pady=(0, 10))
        ttk.Label(overview, textvariable=self.title, style="Heading.TLabel", wraplength=480).pack(anchor="w")
        ttk.Label(overview, textvariable=self.recipe_state, style="Muted.TLabel", wraplength=470).pack(anchor="w")
        ttk.Label(overview, textvariable=self.hover, style="Muted.TLabel", wraplength=470).pack(anchor="w")

        cards = ttk.Frame(main)
        cards.pack(fill="x", pady=(0, 12))
        cards.columnconfigure((0, 1), weight=1, uniform="prices")
        for column, (label, amount) in enumerate((
            ("Fabrication aux prix HDV", self.craft_hdv),
            ("Fabrication aux prix moyens estimés", self.craft_average),
        )):
            card = ttk.Frame(cards, style="Card.TFrame", padding=(12, 8))
            card.grid(row=0, column=column, padx=(0, 5) if column == 0 else (5, 0), sticky="ew")
            ttk.Label(card, text=label, style="Card.TLabel").pack(anchor="w")
            ttk.Label(card, textvariable=amount, style="Amount.TLabel").pack(anchor="w")

        table_frame = ttk.Frame(main)
        table_frame.pack(fill="both", expand=True)
        self.table = ttk.Treeview(
            table_frame, columns=("quantity", "market", "average"), show=("tree", "headings"), selectmode="browse",
            height=6,
        )
        for column, label, width, minimum, anchor in (
            ("#0", "Objet ou ingrédient", 205, 155, "w"),
            ("quantity", "Besoin", 65, 60, "center"),
            ("market", "Achat en HDV", 163, 145, "e"),
            ("average", "Moyenne estimée", 145, 130, "e"),
        ):
            self.table.heading(column, text=label, anchor=anchor)
            self.table.column(column, width=width, minwidth=minimum, anchor=anchor, stretch=column == "#0")
        table_scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        table_scroll.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=table_scroll.set)
        self.table.pack(side="left", fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.show_details)

        ttk.Label(main, textvariable=self.details, wraplength=580, justify="left").pack(anchor="w", pady=(10, 4))
        ttk.Label(
            main, text="Le coût HDV suppose que les lots relevés peuvent être rachetés au même prix.",
            wraplength=580, style="Muted.TLabel",
        ).pack(anchor="w")
        ttk.Separator(page).pack(fill="x", pady=(12, 8))
        footer = ttk.Frame(page)
        footer.pack(fill="x")
        ttk.Label(footer, textvariable=self.status, style="Muted.TLabel", wraplength=560).pack(side="left")
        ttk.Label(footer, textvariable=self.catalog_status, style="Muted.TLabel", wraplength=330).pack(side="right")
        self.refresh_button = ttk.Button(page, text="Actualiser le catalogue", command=self.update_catalog)
        self.refresh_button.pack(anchor="e", pady=(5, 0))

        self.server.trace_add("write", self.refresh_history)
        self.refresh_history()
        Thread(target=self.load_icons, daemon=True).start()
        self.root.after(120, self.apply_icons)
        self.run_job(lambda: load_catalog(self.data_path / "catalogue.json"), self.loaded_catalog,
                     lambda _: self.update_catalog())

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
        self.title.set(name or "Aucun objet sélectionné")
        children = self.table.get_children()
        if children:
            self.table.delete(*children)
        self.rows.clear()
        self.row_items.clear()
        self.recipe_state.set("")
        self.hover.set("")
        self.craft_hdv.set("—")
        self.craft_average.set("—")
        self.show_details()
        if not name:
            return

        catalog_item = self.resolve_item(name, item_id)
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

        target_row, _, _ = self.add_row(name, item_id, output if recipe else 1)
        self.table.selection_set(target_row)
        self.show_details()
        if recipe is None:
            self.recipe_state.set("Recette indisponible")
            self.craft_hdv.set("Incomplet")
            self.craft_average.set("Incomplet")
            return
        if recipe is False:
            self.recipe_state.set("Objet sans recette")
            return

        self.recipe_state.set(f"Recette pour ×{output} · {len(ingredients)} ingrédients")
        market_total, average_total = 0, Decimal(0)
        market_missing, average_missing = 0, 0
        for ingredient, part_id, quantity in ingredients:
            row, market, average = self.add_row(ingredient, part_id, quantity)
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
        self.craft_hdv.set(f"Incomplet ({market_missing})" if market_missing else kamas(market_total))
        self.craft_average.set(f"Incomplet ({average_missing})" if average_missing else kamas(average_total))
        self.show_details()

    def add_row(self, name, item_id, quantity):
        catalog_item = self.resolve_item(name, item_id)
        prices = self.store.prices(self.server.get(), name, item_id)
        if (item_id is not None and not prices.average_at and prices.offers is None
                and self.catalog and self.catalog.identify(name)):
            prices = self.store.prices(self.server.get(), name)
        market = prices.buy(quantity)
        average = prices.estimated(quantity)
        item = self.table.insert(
            "", "end", text=name, image=self.icon(catalog_item),
            values=(f"×{quantity}", buy_label(market), kamas(average)),
        )
        self.rows[item] = (name, prices)
        self.row_items[item] = catalog_item
        return item, market, average

    def show_details(self, _event=None):
        selected = self.table.selection()
        if not selected or selected[0] not in self.rows:
            self.details.set("Sélectionnez une ligne pour voir les prix relevés.")
            return
        name, prices = self.rows[selected[0]]
        if prices.offers:
            market = "\n".join(
                f"Lot ×{size} à {kamas(total)} · relevé le {local_date(seen)}"
                for size, (total, seen) in sorted(prices.offers.items())
            )
        elif prices.no_offers_at:
            market = f"Aucune offre affichée le {local_date(prices.no_offers_at)}"
        else:
            market = "Offres à relever"
        average = "Prix moyen à relever"
        if prices.average is not None:
            average = f"Moyenne de {kamas(prices.average)} pour ×{prices.average_quantity} (relevée le {local_date(prices.average_at)})"
        self.details.set(f"{name}\n{market}\n{average}")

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

    def icon(self, item):
        if item is None or item.icon is None:
            return ""
        if item.icon not in self.requested_icons:
            self.requested_icons.add(item.icon)
            self.icon_jobs.put(item.icon)
        return self.icon_images.get(item.icon, "")

    def apply_icons(self):
        changed = False
        while not self.icon_results.empty():
            icon, payload = self.icon_results.get_nowait()
            if payload:
                try:
                    photo = tk.PhotoImage(master=self.root, data=payload)
                    dimension = max(photo.width(), photo.height())
                    self.icon_images[icon] = photo.subsample(max(1, (dimension + 31) // 32))
                    changed = True
                except tk.TclError:
                    pass
        if changed:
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
        dialog = tk.Toplevel(self.root)
        dialog.title("Choisir une fenêtre Dofus")
        dialog.transient(self.root)
        dialog.grab_set()
        content = ttk.Frame(dialog, padding=16)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text=f"Fenêtre du serveur {server}", style="Section.TLabel").pack(anchor="w")
        selection = ttk.Combobox(
            content, state="readonly", width=46,
            values=[f"{window['title']} (PID {window['process_id']})" for window in windows],
        )
        selection.current(0)
        selection.pack(pady=10)

        def choose():
            window = windows[selection.current()]
            dialog.destroy()
            self.start_reader(window, server)

        def cancel():
            dialog.destroy()
            self.stop_reader("Lecture annulée.")

        dialog.protocol("WM_DELETE_WINDOW", cancel)
        ttk.Button(content, text="Démarrer", style="Accent.TButton", command=choose).pack(side="right")
        ttk.Button(content, text="Annuler", command=cancel).pack(side="right", padx=8)

    def start_reader(self, window, server):
        try:
            process = watch(window)
        except OSError as error:
            self.reader_error(error)
            return
        self.reader = process
        self.starting = False
        self.capture_button.configure(text="Arrêter la lecture", state="normal")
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
        self.capture_button.configure(text="Démarrer la lecture", state="normal" if self.catalog else "disabled")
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
        messagebox.showerror("Historique inaccessible", str(error), parent=root)
        root.destroy()
        return
    try:
        App(root, store, path.parent)
        root.mainloop()
    finally:
        store.close()
