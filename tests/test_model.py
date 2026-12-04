import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from dofus_prix.model import Recipe, Store, parse_amount, purchase


class PricesTest(unittest.TestCase):
    def test_only_complete_amounts_are_accepted(self):
        self.assertEqual(parse_amount("19\u202f750 K"), 19_750)
        self.assertIsNone(parse_amount(" "))
        for value in ("0", "12 30", "1 000 / 2 000", "Prix moyen 2 400"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_amount(value)

    def test_purchase_uses_indivisible_lots_and_compares_combinations(self):
        self.assertEqual(purchase({1: 9, 10: 30, 100: 62}, 11), (39, 11))
        self.assertEqual(purchase({1: 9, 10: 30, 100: 62}, 21), (62, 100))
        self.assertEqual(purchase({10: 30}, 11), (60, 20))
        self.assertEqual(purchase({1: 3, 10: 30}, 2), (6, 2))
        self.assertIsNone(purchase({}, 1))


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(Path(":memory:"))
        self.addCleanup(self.store.close)

    def test_partial_readings_keep_independent_prices_on_the_same_server(self):
        self.store.save_reading("Imagiro", "Laine", 150, 10, {1: 22})
        self.store.save_reading(" Imagiro ", "laine", None, 1, {10: 90})
        self.store.save_reading("Orukam", "Laine", 250, 1, {1: 100})
        prices = self.store.prices("imagiro", "Laine")
        self.assertEqual(prices.estimated(3), Decimal(45))
        self.assertEqual(prices.buy(5), (90, 10))
        self.assertEqual(prices.buy(1), (22, 1))
        self.assertEqual(self.store.prices("orukam", "Laine").buy(1), (100, 1))

    def test_an_older_confirmation_does_not_restore_removed_offers(self):
        now = "2026-01-02T00:00:00.000000+00:00"
        before = "2026-01-01T00:00:00.000000+00:00"
        self.store.save_reading("Imagiro", "Laine", 170, 1, {}, now)
        self.store.save_reading("Imagiro", "Laine", 140, 1, {1: 2}, before)
        prices = self.store.prices("Imagiro", "Laine")
        self.assertEqual(prices.estimated(1), Decimal(170))
        self.assertEqual(prices.no_offers_at, now)
        self.assertEqual(prices.offers, {})

    def test_migration_preserves_existing_prices_and_distinguishes_item_ids(self):
        self.store.save_reading("Imagiro", "Anneau", 170, 1, {1: 200})
        self.store.save_reading("Imagiro", "Anneau", None, 1, {10: 900}, item_id=10, migrate_name=True)
        self.store.save_reading("Imagiro", "Anneau", 300, 1, None, item_id=11)
        self.assertEqual(len(self.store.history("Imagiro")), 2)
        self.assertEqual(self.store.prices("Imagiro", "Anneau", 10).estimated(1), Decimal(170))
        self.assertEqual(self.store.prices("Imagiro", "Anneau", 10).buy(1), (200, 1))
        self.assertEqual(self.store.prices("Imagiro", "Anneau", 11).estimated(1), Decimal(300))
        self.assertIsNone(self.store.prices("Imagiro", "Anneau", 11).buy(1))

    def test_history_and_recipe_states_survive_reopening(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "historique.sqlite3"
            original = Store(path)
            original.save_reading("Imagiro", "Coiffe", None, 1, None)
            original.save_recipe("Coiffe", Recipe(2, (("Laine", 8),)))
            original.save_recipe("Laine", False)
            original.close()
            reopened = Store(path)
            try:
                self.assertEqual(reopened.items("Imagiro")[0][0], "Coiffe")
                self.assertEqual(reopened.recipe("Coiffe"), Recipe(2, (("Laine", 8),)))
                self.assertIs(reopened.recipe("Laine"), False)
                self.assertIsNone(reopened.recipe("Cuir"))
            finally:
                reopened.close()
