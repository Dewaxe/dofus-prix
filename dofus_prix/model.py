import json
import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal


LOTS = (1, 10, 100, 1000)
MAX_QUANTITY = 100_000
UNKNOWN = "- - -"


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


def format_amount(value):
    if value is None:
        return UNKNOWN
    value = f"{value:,.2f}" if isinstance(value, Decimal) else f"{value:,}"
    if "." in value:
        value = value.rstrip("0").rstrip(".")
    return value.replace(",", "\u202f").replace(".", ",")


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


@dataclass(frozen=True)
class CraftCost:
    market: int | None
    estimated: Decimal | None
    missing_market: int
    missing_estimated: int


class ServerHasPrices(ValueError):
    pass


def craft_cost(rows):
    market_total, estimated_total = 0, Decimal(0)
    missing_market, missing_estimated = 0, 0
    for market, estimated in rows:
        if market is None:
            missing_market += 1
        else:
            market_total += market[0]
        if estimated is None:
            missing_estimated += 1
        else:
            estimated_total += estimated
    return CraftCost(
        None if missing_market else market_total, None if missing_estimated else estimated_total,
        missing_market, missing_estimated,
    )


def shared_reading_date(dates):
    """Return one date for the largest group spanning at most five minutes."""
    present = sorted((datetime.fromisoformat(value), index) for index, value in enumerate(dates) if value)
    if not present:
        return None, dates
    groups = [
        [entry for entry in present[start:] if entry[0] - first <= timedelta(minutes=5)]
        for start, (first, _) in enumerate(present)
    ]
    group = max(groups, key=lambda entries: (len(entries), entries[-1][0]))
    if len(group) == 1 and len(present) > 1:
        return None, dates
    common = dates[group[-1][1]]
    indices = {index for _, index in group}
    return common, [None if index in indices else value for index, value in enumerate(dates)]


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
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS servers (server_key TEXT PRIMARY KEY, name TEXT)
        """)
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS preferences (name TEXT PRIMARY KEY, value TEXT)
        """)

    def close(self):
        self.db.close()

    def window_placement(self):
        row = self.db.execute("SELECT value FROM preferences WHERE name = 'window_placement'").fetchone()
        if row is None:
            return None
        try:
            left, top, right, bottom, maximized = json.loads(row[0])
        except (TypeError, ValueError):
            return None
        if not all(type(value) is int and -(2**31) <= value < 2**31 for value in (left, top, right, bottom)):
            return None
        if right > left and bottom > top and type(maximized) is bool:
            return left, top, right, bottom, maximized
        return None

    def set_window_placement(self, placement):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO preferences VALUES ('window_placement', ?)", (json.dumps(placement),))

    def servers(self):
        return [row[0] for row in self.db.execute(
            """SELECT MAX(name) FROM (
                SELECT server_key, server AS name FROM items
                UNION ALL SELECT server_key, name FROM servers
            ) GROUP BY server_key ORDER BY server_key"""
        )]

    def active_server(self):
        stored = self.db.execute("SELECT value FROM preferences WHERE name = 'server'").fetchone()
        if stored:
            return stored[0]
        servers = self.servers()
        return servers[0] if len(servers) == 1 else ""

    def set_active_server(self, name, *, added=()):
        name = clean_name(name)
        if not name:
            raise ValueError("Saisissez un nom de serveur.")
        with self.db:
            names = [*added, name]
            self.db.executemany("INSERT OR REPLACE INTO servers VALUES (?, ?)", ((key(server), server) for server in names))
            self.db.execute("INSERT OR REPLACE INTO preferences VALUES ('server', ?)", (name,))

    def delete_server(self, name, *, confirmed=False):
        identifier = key(name)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            has_prices = self.db.execute("""
                SELECT 1 FROM items
                WHERE server_key = ? AND (average IS NOT NULL OR offers NOT IN ('{}', 'null'))
                LIMIT 1
            """, (identifier,)).fetchone()
            if has_prices and not confirmed:
                raise ServerHasPrices(name)
            self.db.execute("DELETE FROM items WHERE server_key = ?", (identifier,))
            self.db.execute("DELETE FROM servers WHERE server_key = ?", (identifier,))
            active = self.db.execute("SELECT value FROM preferences WHERE name = 'server'").fetchone()
            if active and key(active[0]) == identifier:
                self.db.execute("DELETE FROM preferences WHERE name = 'server'")

    def items(self, server):
        return [(name, seen) for _, name, seen in self.history(server)]

    def history(self, server):
        return self.db.execute(
            "SELECT item_key, name, seen FROM items WHERE server_key = ? ORDER BY seen DESC, item_key",
            (key(server),),
        ).fetchall()

    def latest_reading(self, server):
        return self.db.execute("SELECT MAX(seen) FROM items WHERE server_key = ?", (key(server),)).fetchone()[0]

    def prices(self, server, name, item_id=None):
        row = self.db.execute("""
            SELECT average, average_quantity, average_at, offers, no_offers_at
            FROM items WHERE server_key = ? AND item_key = ?
        """, (key(server), self.item_key(name, item_id))).fetchone()
        return self.decode_prices(row)

    def server_prices(self, server):
        return {
            identifier: self.decode_prices(row)
            for identifier, *row in self.db.execute("""
                SELECT item_key, average, average_quantity, average_at, offers, no_offers_at
                FROM items WHERE server_key = ?
            """, (key(server),))
        }

    @staticmethod
    def decode_prices(row):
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
