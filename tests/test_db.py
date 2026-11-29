"""Tes database. Jalankan dari folder proyek: python -m unittest discover -s tests -t ."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from database.db import (get_schema_version, get_setting, init_db, set_setting,
                         connection, table_counts)

EXPECTED_TABLES = {"assets", "transactions", "price_history", "dividends",
                   "settings", "financial_goals"}


class DatabaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "test.db"
        self.empty_migrations = Path(self.tmp.name) / "migrations"
        self.empty_migrations.mkdir()
        init_db(self.db, migrations_dir=self.empty_migrations)

    def tearDown(self):
        self.tmp.cleanup()

    def add_asset(self, conn, ticker="VTI"):
        cur = conn.execute(
            "INSERT INTO assets (ticker, name, category, currency) VALUES (?, ?, 'ETF', 'USD')",
            (ticker, ticker))
        return cur.lastrowid

    def test_creates_all_tables_and_version(self):
        self.assertEqual(get_schema_version(self.db), 1)
        self.assertTrue(EXPECTED_TABLES.issubset(table_counts(self.db)))

    def test_default_settings(self):
        self.assertEqual(get_setting("base_currency", db_path=self.db), "IDR")
        self.assertEqual(get_setting("theme", db_path=self.db), "dark")

    def test_init_is_idempotent_and_keeps_data(self):
        with connection(self.db) as conn:
            self.add_asset(conn)
        init_db(self.db, migrations_dir=self.empty_migrations)
        self.assertEqual(table_counts(self.db)["assets"], 1)
        self.assertEqual(get_schema_version(self.db), 1)

    def test_set_setting_overwrites(self):
        set_setting("base_currency", "USD", db_path=self.db)
        self.assertEqual(get_setting("base_currency", db_path=self.db), "USD")

    def test_foreign_key_is_enforced(self):
        with self.assertRaises(sqlite3.IntegrityError):
            with connection(self.db) as conn:
                conn.execute("INSERT INTO transactions (asset_id, transaction_type, currency, "
                             "transaction_date) VALUES (999, 'BUY', 'USD', '2026-01-01')")

    def test_invalid_values_are_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            with connection(self.db) as conn:
                conn.execute("INSERT INTO assets (ticker, name, category, currency) "
                             "VALUES ('X', 'X', 'Bukan kategori', 'USD')")
        with self.assertRaises(sqlite3.IntegrityError):
            with connection(self.db) as conn:
                asset_id = self.add_asset(conn)
                conn.execute("INSERT INTO transactions (asset_id, transaction_type, currency, "
                             "transaction_date) VALUES (?, 'TRANSFER', 'USD', '2026-01-01')",
                             (asset_id,))

    def test_cannot_delete_asset_with_transactions(self):
        with connection(self.db) as conn:
            asset_id = self.add_asset(conn)
            conn.execute("INSERT INTO transactions (asset_id, transaction_type, quantity, price, "
                         "currency, transaction_date) VALUES (?, 'BUY', 1, 100, 'USD', '2026-01-01')",
                         (asset_id,))
        with self.assertRaises(sqlite3.IntegrityError):
            with connection(self.db) as conn:
                conn.execute("DELETE FROM assets WHERE id = ?", (asset_id,))

    def test_migration_applied_once(self):
        (self.empty_migrations / "002_add_notes_table.sql").write_text(
            "CREATE TABLE extra (x INTEGER);", encoding="utf-8")
        self.assertEqual(init_db(self.db, migrations_dir=self.empty_migrations), 2)
        self.assertEqual(init_db(self.db, migrations_dir=self.empty_migrations), 2)
        self.assertIn("extra", table_counts(self.db))

    def test_real_migrations_are_applied(self):
        """Database baru dengan migrasi asli harus berakhir di versi 2 dengan tabel dan kolom baru."""
        db = Path(self.tmp.name) / "real.db"
        self.assertEqual(init_db(db), 2)
        self.assertIn("fx_rates", table_counts(db))
        with connection(db) as conn:
            columns = [r["name"] for r in conn.execute("PRAGMA table_info(assets)")]
        self.assertIn("country", columns)
        self.assertEqual(init_db(db), 2)          # aman dijalankan ulang


if __name__ == "__main__":
    unittest.main()
