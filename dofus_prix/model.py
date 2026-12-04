import json
import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal


LOTS = (1, 10, 100, 1000)
MAX_QUANTITY = 100_000


def clean_name(value):
    return unicodedata.normalize("NFC", " ".join(value.split()))


def key(value):
    return clean_name(value).casefold().replace("’", "'")


def parse_amount(value):
    value = value.strip()
    if not value:
        return None
    pattern = r"([0-9]+|[0-9]{1,3}(?:[ \u00a0\u202f.,][0-9]{3})+)(?:\s*(?:k|kamas?))?"
    match = re.fullmatch(pattern, value, re.IGNORECASE)
    if not match:
        raise ValueError(f"Montant illisible ou ambigu « {value} ».")
    digits = re.sub(r"[^0-9]", "", match[1])
    if len(digits) > 15 or int(digits) == 0:
        raise ValueError("Le prix doit être compris entre 1 et 999 999 999 999 999 kamas.")
    return int(digits)


def parse_quantity(value):
    quantity = int(value) if re.fullmatch(r"[0-9]{1,6}", value.strip()) else 0
    if not 1 <= quantity <= MAX_QUANTITY:
        raise ValueError(f"La quantité doit être comprise entre 1 et {MAX_QUANTITY:,}.".replace(",", " "))
    return quantity


def kamas(value):
    if value is None:
        return "—"
    value = f"{value:,.2f}" if isinstance(value, Decimal) else f"{value:,}"
    if "." in value:
        value = value.rstrip("0").rstrip(".")
    return value.replace(",", "\u202f").replace(".", ",") + " k"


@dataclass(frozen=True)
class Prices:
    average: int | None = None
    average_quantity: int = 1
    average_at: str | None = None
    offers: dict[int, tuple[int, str]] | None = None
    no_offers_at: str | None = None

    def estimated(self, quantity):
        if self.average is not None:
            return Decimal(self.average) * quantity / self.average_quantity
        return None

    def buy(self, quantity):
        return purchase({size: price for size, (price, _) in (self.offers or {}).items()}, quantity)


@dataclass(frozen=True)
class Recipe:
    quantity: int
    ingredients: tuple


def purchase(offers, quantity):
    """Return the cheapest observed-price mix covering quantity, then its actual size."""
    if not offers:
        return None
    available = tuple(offers.items())
    costs = [(0, 0)]
    for needed in range(1, quantity + 1):
        best = None
        for size, price in available:
            previous_price, previous_size = costs[max(0, needed - size)]
            candidate = (previous_price + price, previous_size + size)
            if best is None or candidate < best:
                best = candidate
        costs.append(best)
    return costs[quantity]


class Store:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS items (
                server_key TEXT, item_key TEXT, server TEXT, name TEXT, seen TEXT,
                average INTEGER, average_quantity INTEGER, average_at TEXT,
                offers TEXT, no_offers_at TEXT, PRIMARY KEY (server_key, item_key)
            )
        """)
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS recipes (item_key TEXT PRIMARY KEY, recipe TEXT)
        """)

    def close(self):
        self.db.close()

    def servers(self):
        return [row[0] for row in self.db.execute(
            "SELECT MAX(server) FROM items GROUP BY server_key ORDER BY server_key"
        )]

    def items(self, server):
        return [(name, seen) for _, name, seen in self.history(server)]

    def history(self, server):
        return self.db.execute(
            "SELECT item_key, name, seen FROM items WHERE server_key = ? ORDER BY seen DESC, item_key",
            (key(server),),
        ).fetchall()

    def prices(self, server, name, item_id=None):
        row = self.db.execute("""
            SELECT average, average_quantity, average_at, offers, no_offers_at
            FROM items WHERE server_key = ? AND item_key = ?
        """, (key(server), self.item_key(name, item_id))).fetchone()
        if row is None:
            return Prices()
        average, quantity, average_at, offers, no_offers_at = row
        lots = None if offers is None else {int(size): tuple(quote) for size, quote in json.loads(offers).items()}
        return Prices(average, quantity, average_at, lots, no_offers_at)

    @staticmethod
    def item_key(name, item_id):
        return key(name) if item_id is None else f"id:{item_id}"

    def save_reading(self, server, name, average, average_quantity, offers, seen=None, *, item_id=None,
                     migrate_name=False):
        seen = seen or datetime.now(timezone.utc).isoformat(timespec="microseconds")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            identifier = self.item_key(name, item_id)
            if item_id is not None and migrate_name:
                self.db.execute("""
                    UPDATE OR IGNORE items SET item_key = ? WHERE server_key = ? AND item_key = ?
                """, (identifier, key(server), key(name)))
            previous = self.prices(server, name, item_id)
            average_at = previous.average_at
            if average is not None and (average_at is None or seen >= average_at):
                average_at = seen
            else:
                average, average_quantity = previous.average, previous.average_quantity
            lots = previous.offers
            no_offers_at = previous.no_offers_at
            if offers is not None and (no_offers_at is None or seen >= no_offers_at):
                lots = dict(lots or {})
                if offers:
                    for size, price in offers.items():
                        if size not in lots or seen >= lots[size][1]:
                            lots[size] = (price, seen)
                else:
                    no_offers_at = seen
                    lots = {size: quote for size, quote in lots.items() if quote[1] > seen}
            self.db.execute("""
                INSERT INTO items VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (server_key, item_key) DO UPDATE SET
                    server = CASE WHEN excluded.seen >= items.seen THEN excluded.server ELSE items.server END,
                    name = CASE WHEN excluded.seen >= items.seen THEN excluded.name ELSE items.name END,
                    seen = MAX(items.seen, excluded.seen),
                    average = excluded.average, average_quantity = excluded.average_quantity,
                    average_at = excluded.average_at, offers = excluded.offers,
                    no_offers_at = excluded.no_offers_at
            """, (
                key(server), identifier, server, name, seen, average, average_quantity, average_at,
                json.dumps(lots) if lots is not None else None, no_offers_at,
            ))

    def recipe(self, name):
        row = self.db.execute("SELECT recipe FROM recipes WHERE item_key = ?", (key(name),)).fetchone()
        if row is None:
            return None
        data = json.loads(row[0])
        if data is None:
            return False
        return Recipe(data["quantity"], tuple(map(tuple, data["ingredients"])))

    def save_recipe(self, name, recipe):
        with self.db:
            if recipe is None:
                self.db.execute("DELETE FROM recipes WHERE item_key = ?", (key(name),))
                return
            data = None if recipe is False else {
                "quantity": recipe.quantity, "ingredients": recipe.ingredients,
            }
            self.db.execute("INSERT OR REPLACE INTO recipes VALUES (?, ?)", (key(name), json.dumps(data)))
