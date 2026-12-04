import os
import sqlite3
import sys
import tempfile
import tkinter as tk
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from tkinter import messagebox, ttk

from . import VERSION
from .model import MAX_QUANTITY, Recipe, Store, clean_name, kamas, key, parse_quantity
from .reading import ReadingDialog
from .windows import capture, game_windows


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
    style.configure("Treeview", background=INPUT, fieldbackground=INPUT, rowheight=32, borderwidth=0)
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
    def __init__(self, root, store):
        self.root = root
        self.store = store
        self.layouts = {}
        self.screenshot = None
        self.name = None
        self.rows = {}
        self.history_names = {}
        self.root.title(f"Dofus Prix {VERSION}")
        self.root.geometry("1020x690")
        self.root.minsize(890, 650)
        configure_theme(root)

        servers = store.servers()
        self.server = tk.StringVar(root, servers[0] if len(servers) == 1 else "")
        self.status = tk.StringVar(root, "Sélectionnez un serveur et affichez un objet dans Dofus.")
        self.title = tk.StringVar(root, "Aucun objet sélectionné")
        self.recipe_state = tk.StringVar(root)
        self.craft_hdv = tk.StringVar(root, "—")
        self.craft_average = tk.StringVar(root, "—")
        self.details = tk.StringVar(root, "Sélectionnez une ligne pour voir les prix relevés.")
        self.capture_delay = tk.BooleanVar(root)

        page = ttk.Frame(root, padding=20)
        page.pack(fill="both", expand=True)
        header = ttk.Frame(page)
        header.pack(fill="x", pady=(0, 15))
        ttk.Label(header, text="Dofus Prix", style="Heading.TLabel").pack(side="left")
        ttk.Label(header, text=VERSION, style="Muted.TLabel").pack(side="left", padx=12)
        self.capture_button = ttk.Button(
            header, text="Lire la fenêtre Dofus", command=self.start_capture, style="Accent.TButton",
        )
        self.capture_button.pack(side="right")
        ttk.Checkbutton(header, text="Délai de 3 s", variable=self.capture_delay).pack(side="right", padx=(0, 10))
        self.server_box = ttk.Combobox(header, textvariable=self.server, values=servers, width=19)
        self.server_box.pack(side="right", padx=(6, 12))
        ttk.Label(header, text="Serveur").pack(side="right")

        content = ttk.Frame(page)
        content.pack(fill="both", expand=True)
        sidebar = ttk.Frame(content, padding=(0, 0, 14, 0))
        sidebar.pack(side="left", fill="y")
        ttk.Label(sidebar, text="Historique", style="Section.TLabel").pack(anchor="w", pady=(0, 8))
        self.history = ttk.Treeview(sidebar, columns=("name",), show="", selectmode="browse", height=12)
        self.history.column("name", width=204, stretch=False)
        history_scroll = ttk.Scrollbar(sidebar, orient="vertical", command=self.history.yview)
        history_scroll.pack(side="right", fill="y")
        self.history.configure(yscrollcommand=history_scroll.set)
        self.history.pack(side="left", fill="y", expand=True)
        self.history.bind("<<TreeviewSelect>>", self.select_history)

        main = ttk.Frame(content)
        main.pack(side="left", fill="both", expand=True)
        overview = ttk.Frame(main)
        overview.pack(fill="x", pady=(0, 10))
        self.edit_button = ttk.Button(overview, text="Modifier la recette", command=self.edit_recipe, state="disabled")
        self.edit_button.pack(side="right", anchor="n")
        ttk.Label(overview, textvariable=self.title, style="Heading.TLabel", wraplength=480).pack(anchor="w")
        ttk.Label(overview, textvariable=self.recipe_state, style="Muted.TLabel", wraplength=470).pack(anchor="w")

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
            table_frame, columns=("name", "quantity", "market", "average"), show="headings", selectmode="browse",
            height=6,
        )
        for column, label, width, minimum, anchor in (
            ("name", "Objet ou ingrédient", 205, 155, "w"),
            ("quantity", "Besoin", 65, 60, "center"),
            ("market", "Achat en HDV", 163, 145, "e"),
            ("average", "Moyenne estimée", 145, 130, "e"),
        ):
            self.table.heading(column, text=label, anchor=anchor)
            self.table.column(column, width=width, minwidth=minimum, anchor=anchor, stretch=column == "name")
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
        ttk.Label(page, textvariable=self.status, style="Muted.TLabel", wraplength=820).pack(anchor="w")

        self.server.trace_add("write", self.refresh_history)
        self.refresh_history()

    def refresh_history(self, *_):
        self.history.delete(*self.history.get_children())
        self.history_names.clear()
        for name, seen in self.store.items(self.server.get()):
            item = self.history.insert("", "end", values=(name,))
            self.history_names[item] = (name, seen)
        self.display(None)

    def focus_item(self, name):
        for item, (candidate, _) in self.history_names.items():
            if key(candidate) == key(name):
                self.history.selection_set(item)
                self.history.see(item)
                self.select_history()
                break

    def select_history(self, _event=None):
        selected = self.history.selection()
        if selected and selected[0] in self.history_names:
            name, seen = self.history_names[selected[0]]
            if self.name != name:
                self.display(name)
            self.status.set(f"Dernière identification le {local_date(seen)}")

    def display(self, name):
        self.name = name
        self.title.set(name or "Aucun objet sélectionné")
        self.edit_button.configure(state="normal" if name else "disabled")
        self.table.delete(*self.table.get_children())
        self.rows.clear()
        self.recipe_state.set("")
        self.craft_hdv.set("—")
        self.craft_average.set("—")
        self.show_details()
        if not name:
            return

        recipe = self.store.recipe(name)
        output = recipe.quantity if isinstance(recipe, Recipe) else 1
        item = self.add_row(name, output)
        self.table.selection_set(item[0])
        self.show_details()
        if recipe is None:
            self.recipe_state.set("Recette à renseigner")
            self.craft_hdv.set("Incomplet")
            self.craft_average.set("Incomplet")
            return
        if recipe is False:
            self.recipe_state.set("Objet sans recette")
            return

        self.recipe_state.set(f"Recette pour ×{output} · {len(recipe.ingredients)} ingrédients")
        market_total, average_total = 0, Decimal(0)
        market_missing, average_missing = 0, 0
        for ingredient, quantity in recipe.ingredients:
            _, market, average = self.add_row(ingredient, quantity)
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

    def add_row(self, name, quantity):
        prices = self.store.prices(self.server.get(), name)
        market = prices.buy(quantity)
        average = prices.estimated(quantity)
        item = self.table.insert("", "end", values=(name, f"×{quantity}", buy_label(market), kamas(average)))
        self.rows[item] = (name, prices)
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

    def start_capture(self):
        server = clean_name(self.server.get())
        if not server:
            self.status.set("Saisissez le nom du serveur connecté avant la lecture.")
            self.server_box.focus_set()
            return
        self.capture_button.state(["disabled"])
        self.status.set("Recherche de la fenêtre Dofus…")
        self.run_job(game_windows, lambda windows: self.choose_window(windows, server), self.capture_failed)

    def choose_window(self, windows, server):
        if not windows:
            self.capture_failed(RuntimeError("Ouvrez une fenêtre de Dofus 3, puis relancez la lecture."))
        elif len(windows) == 1:
            self.take_screenshot(windows[0], server)
        else:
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
                self.take_screenshot(window, server)

            def cancel():
                dialog.destroy()
                self.capture_finished("Lecture annulée.")

            dialog.protocol("WM_DELETE_WINDOW", cancel)
            ttk.Button(content, text="Capturer", style="Accent.TButton", command=choose).pack(side="right")
            ttk.Button(content, text="Annuler", command=cancel).pack(side="right", padx=8)

    def take_screenshot(self, window, server):
        try:
            self.screenshot = tempfile.TemporaryDirectory(prefix="dofus-prix-")
        except OSError as error:
            self.capture_failed(error)
            return
        path = Path(self.screenshot.name) / "dofus.png"
        self.root.withdraw()

        def take():
            timestamp = datetime.now(timezone.utc).isoformat(timespec="microseconds")
            capture(window, path)
            return timestamp

        delay = 3000 if self.capture_delay.get() else 120
        self.root.after(delay, lambda: self.run_job(
            take, lambda timestamp: self.review(path, server, timestamp), self.capture_failed,
        ))

    def review(self, path, server, timestamp):
        self.root.deiconify()

        def save(name, average, quantity, offers):
            try:
                self.store.save_reading(server, name, average, quantity, offers, timestamp)
            except sqlite3.Error as error:
                raise ValueError(f"Enregistrement impossible. {error}") from error
            self.server_box.configure(values=self.store.servers())
            self.server.set(server)
            self.focus_item(name)

        try:
            ReadingDialog(
                self.root, server, path, self.layouts, save, self.capture_finished, self.run_job,
            )
            self.status.set("Lecture prête à vérifier.")
        except (OSError, tk.TclError) as error:
            self.capture_failed(error)

    def capture_finished(self, message=None):
        if self.screenshot:
            self.screenshot.cleanup()
            self.screenshot = None
        self.capture_button.state(["!disabled"])
        if message:
            self.status.set(message)
        elif self.name:
            self.select_history()
        else:
            self.status.set("Prêt pour une nouvelle lecture.")

    def capture_failed(self, error):
        self.root.deiconify()
        self.capture_finished(str(error))
        messagebox.showerror("Lecture impossible", str(error), parent=self.root)

    def edit_recipe(self):
        name = self.name
        recipe = self.store.recipe(name)
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Recette · {name}")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        content = ttk.Frame(dialog, padding=16)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text=name, style="Heading.TLabel").pack(anchor="w")
        kind = tk.StringVar(dialog, "recipe" if isinstance(recipe, Recipe) else "none" if recipe is False else "unknown")
        for value, label in (("recipe", "Recette connue"), ("none", "Objet sans recette"), ("unknown", "Recette inconnue")):
            ttk.Radiobutton(content, text=label, variable=kind, value=value).pack(anchor="w")

        quantity = tk.StringVar(dialog, str(recipe.quantity if isinstance(recipe, Recipe) else 1))
        output_frame = ttk.Frame(content)
        output_frame.pack(fill="x", pady=(10, 6))
        ttk.Label(output_frame, text="Quantité produite").pack(side="left")
        output = ttk.Entry(output_frame, textvariable=quantity, width=8)
        output.pack(side="left", padx=8)
        ttk.Label(content, text="Un ingrédient par ligne, sous la forme « 5 Nom de l’ingrédient ».").pack(anchor="w")
        ingredients = tk.Text(
            content, width=53, height=10, wrap="word", background=INPUT, foreground=TEXT,
            insertbackground=TEXT, selectbackground=SELECTION, font=("Segoe UI", 10), padx=8, pady=6,
        )
        ingredients.pack(fill="both", pady=6)
        if isinstance(recipe, Recipe):
            ingredients.insert("1.0", "\n".join(f"{count} {ingredient}" for ingredient, count in recipe.ingredients))
        status = tk.StringVar(dialog)
        ttk.Label(content, textvariable=status, wraplength=400, style="Muted.TLabel").pack(anchor="w")

        def update_state(*_):
            state = "normal" if kind.get() == "recipe" else "disabled"
            ingredients.configure(state=state)
            output.configure(state=state)

        def save():
            try:
                value = None
                if kind.get() == "none":
                    value = False
                elif kind.get() == "recipe":
                    counts = {}
                    names = {}
                    for line in ingredients.get("1.0", "end").splitlines():
                        parts = line.split(maxsplit=1)
                        if not parts:
                            continue
                        if len(parts) != 2:
                            raise ValueError(f"Indiquez le nom de l’ingrédient sur la ligne « {line} ».")
                        ingredient = clean_name(parts[1])
                        amount = parse_quantity(parts[0])
                        identifier = key(ingredient)
                        names.setdefault(identifier, ingredient)
                        counts[identifier] = counts.get(identifier, 0) + amount
                        if counts[identifier] > MAX_QUANTITY:
                            raise ValueError(f"La quantité totale de « {ingredient} » dépasse la limite.")
                    if not counts:
                        raise ValueError("Indiquez au moins un ingrédient.")
                    value = Recipe(parse_quantity(quantity.get()), tuple(
                        (names[identifier], amount) for identifier, amount in counts.items()
                    ))
                self.store.save_recipe(name, value)
            except (ValueError, sqlite3.Error) as error:
                status.set(str(error))
                return
            dialog.destroy()
            self.display(name)

        kind.trace_add("write", update_state)
        update_state()
        ttk.Button(content, text="Enregistrer", style="Accent.TButton", command=save).pack(side="right", pady=(8, 0))
        ttk.Button(content, text="Annuler", command=dialog.destroy).pack(side="right", padx=8, pady=(8, 0))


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
        App(root, store)
        root.mainloop()
    finally:
        store.close()
