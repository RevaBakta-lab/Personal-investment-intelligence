import io
from datetime import date, timedelta
from unittest.mock import patch

import pandas as pd

from database.db import set_setting, table_counts
from services import currency_service as fx
from services import market_data_service as md
from services import portfolio_service as ps
from services import transaction_service as ts
from tests.helpers import DbTestCase


class PortfolioTest(DbTestCase):
    def setUp(self):
        super().setUp()
        self.vti = ps.add_asset("vti", "Vanguard Total Market", "ETF", "USD", "NYSE")
        self.bbri = ps.add_asset("BBRI", "Bank BRI", "Indonesian stocks", "IDR", "IDX")
        self.cash = ps.add_asset("CASH-IDR", "Kas", "Cash", "IDR")

    def buy_vti(self, q=10, p=100, rate=16000, day="2026-01-05", **kw):
        return ts.add_transaction(asset_id=self.vti, transaction_type="BUY", quantity=q,
                                  price=p, fee=0, exchange_rate=rate, transaction_date=day, **kw)

    # ----- aset -----
    def test_duplicate_ticker_and_delete_rules(self):
        with self.assertRaises(ValueError):
            ps.add_asset("VTI", "dup", "ETF", "USD")
        self.buy_vti()
        with self.assertRaises(ValueError):
            ps.delete_asset(self.vti)
        ps.delete_asset(self.cash)           # tanpa transaksi: boleh
        self.assertEqual(len(ps.list_assets()), 2)

    # ----- validasi transaksi & integritas -----
    def test_oversell_rejected_and_rolled_back(self):
        self.buy_vti(q=5)
        before = table_counts()["transactions"]
        with self.assertRaises(ValueError):
            ts.add_transaction(asset_id=self.vti, transaction_type="SELL", quantity=6, price=110,
                               exchange_rate=16000, transaction_date="2026-02-01")
        self.assertEqual(table_counts()["transactions"], before)

    def test_edit_and_delete_that_break_history_are_rejected(self):
        buy_id = self.buy_vti(q=5, day="2026-01-05")
        ts.add_transaction(asset_id=self.vti, transaction_type="SELL", quantity=5, price=110,
                           exchange_rate=16000, transaction_date="2026-02-01")
        with self.assertRaises(ValueError):          # kurangi BUY jadi 3 -> SELL 5 tidak valid
            ts.update_transaction(buy_id, transaction_type="BUY", quantity=3, price=100,
                                  exchange_rate=16000, transaction_date="2026-01-05")
        with self.assertRaises(ValueError):          # hapus BUY -> SELL tanpa kepemilikan
            ts.delete_transaction(buy_id)
        self.assertEqual(table_counts()["transactions"], 2)

    def test_validation_rules(self):
        bad = [dict(transaction_type="DIVIDEND", quantity=1, price=1),
               dict(transaction_type="BUY", quantity=0, price=10),
               dict(transaction_type="BUY", quantity=1, price=-1),
               dict(transaction_type="BUY", quantity=1, price=10, exchange_rate=0),   # USD tanpa kurs
               dict(transaction_type="BUY", quantity=1, price=10, exchange_rate=1, currency="IDR"),
               dict(transaction_type="BUY", quantity=1, price=10, exchange_rate=1,
                    transaction_date="31/01/2026")]
        for fields in bad:
            fields.setdefault("transaction_date", "2026-01-01")
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                ts.add_transaction(asset_id=self.vti, **fields)
        # IDR = base: kurs otomatis 1, harga cash otomatis 1
        ts.add_transaction(asset_id=self.cash, transaction_type="DEPOSIT", quantity=500000,
                           transaction_date="2026-01-01")
        self.assertEqual(ts.load_all_transactions().iloc[0].price, 1.0)

    # ----- posisi & ringkasan -----
    def test_positions_and_summary(self):
        self.buy_vti(q=10, p=100, rate=16000)                       # cost 16.000.000
        ts.add_transaction(asset_id=self.bbri, transaction_type="BUY", quantity=100, price=4000,
                           transaction_date="2026-01-06")           # cost 400.000
        ts.add_transaction(asset_id=self.cash, transaction_type="DEPOSIT", quantity=1000000,
                           transaction_date="2026-01-06")
        md.save_price(self.vti, 110, "USD", "manual")
        md.save_price(self.bbri, 4500, "IDR", "manual")
        fx.set_fx_rate("USD", "IDR", 17000)
        s = ps.get_portfolio_summary("IDR")
        self.assertAlmostEqual(s["cash"], 1_000_000)
        self.assertAlmostEqual(s["invested"], 16_000_000 + 400_000)
        # VTI: 10 x 110 x 17000 = 18.700.000 ; BBRI: 100 x 4500 = 450.000
        self.assertAlmostEqual(s["total_value"], 18_700_000 + 450_000 + 1_000_000)
        self.assertAlmostEqual(s["unrealized_pl"], (18_700_000 + 450_000) - 16_400_000)
        self.assertEqual(s["warnings"], [])
        self.assertAlmostEqual(s["positions"].allocation_pct.sum(), 100)

    def test_realized_and_dividends_in_total_return(self):
        self.buy_vti(q=10, p=100, rate=16000)
        ts.add_transaction(asset_id=self.vti, transaction_type="SELL", quantity=10, price=120,
                           exchange_rate=17000, transaction_date="2026-03-01")
        from database.db import connection
        with connection() as conn:
            conn.execute("INSERT INTO dividends (asset_id, amount, tax, currency, received_date) "
                         "VALUES (?, 10, 1, 'USD', '2026-02-01')", (self.vti,))
        fx.set_fx_rate("USD", "IDR", 17000)
        s = ps.get_portfolio_summary("IDR")
        self.assertAlmostEqual(s["realized_pl"], 10 * 120 * 17000 - 10 * 100 * 16000)  # 4.400.000
        self.assertAlmostEqual(s["dividends"], 9 * 17000)
        self.assertAlmostEqual(s["total_return_pct"], (4_400_000 + 153_000) / 16_000_000 * 100)

    def test_missing_fx_and_missing_price_do_not_crash(self):
        self.buy_vti()
        s = ps.get_portfolio_summary("IDR")                     # tidak ada kurs & harga
        self.assertTrue(any("Kurs USD/IDR" in w for w in s["warnings"]))
        self.assertIn("VTI", s["stale_assets"])
        self.assertAlmostEqual(s["total_value"], 10 * 100 * 16000)   # pakai harga & kurs transaksi

    # ----- market data -----
    def test_refresh_failure_is_reported_not_raised(self):
        with patch("services.market_data_service.fetch_latest_price",
                   side_effect=[(123.0, None), (None, "Tidak ada data")]):
            results = md.refresh_all_prices()               # VTI dan BBRI (cash dilewati)
        self.assertEqual(sorted(r["ok"] for r in results), [False, True])
        self.assertEqual(md.get_latest_price(self.bbri)["price"], 123.0)

    def test_symbols_and_staleness(self):
        self.assertEqual(md.yahoo_symbol("bbri", "Indonesian stocks"), "BBRI.JK")
        self.assertEqual(md.yahoo_symbol("BTC", "Cryptocurrency"), "BTC-USD")
        self.assertEqual(md.yahoo_symbol("VTI", "ETF"), "VTI")
        self.assertTrue(md.is_stale("2020-01-01 10:00:00"))
        self.assertFalse(md.is_stale(md.now_str()))

    def test_fx_inverse_and_validation(self):
        fx.set_fx_rate("IDR", "USD", 0.0001)
        self.assertAlmostEqual(fx.get_fx_rate("USD", "IDR"), 10000)
        self.assertEqual(fx.get_fx_rate("IDR", "IDR"), 1.0)
        self.assertIsNone(fx.get_fx_rate("EUR", "IDR"))
        with self.assertRaises(fx.MissingRateError):
            fx.convert(5, "EUR", "IDR")
        with self.assertRaises(ValueError):
            fx.set_fx_rate("USD", "IDR", 0)

    def test_portfolio_history_matches_current_value(self):
        start = date.today() - timedelta(days=10)
        self.buy_vti(q=10, p=100, rate=16000, day=start.isoformat())
        series = pd.Series([100.0 + i for i in range(11)],
                           index=pd.date_range(start, periods=11))
        md.save_history(self.vti, series, "USD")
        fx.set_fx_rate("USD", "IDR", 16000)
        hist = ps.portfolio_history("IDR")
        self.assertEqual(len(hist), 11)
        self.assertAlmostEqual(hist.value.iloc[-1], 10 * 110 * 16000)
        self.assertAlmostEqual(hist.invested.iloc[-1], 10 * 100 * 16000)
        self.assertAlmostEqual(hist.flows.sum(), 10 * 100 * 16000)

    # ----- CSV -----
    def test_csv_roundtrip_and_all_or_nothing(self):
        self.buy_vti(q=10)
        exported = ts.export_csv(ts.list_transactions())
        self.assertIn(b"VTI", exported)
        good = ("date,ticker,type,quantity,price,fee,currency,exchange_rate,notes\n"
                "2026-02-01,VTI,BUY,2,105,0,USD,16100,x\n"
                "2026-02-02,BBRI,BUY,10,4000,0,IDR,,\n")
        count, errors = ts.import_csv(io.StringIO(good))
        self.assertEqual((count, errors), (2, []))
        before = table_counts()["transactions"]
        # 1) satu baris salah (ticker tidak ada) -> tidak ada yang masuk
        unknown = good.replace("BBRI", "XXXX")
        count, errors = ts.import_csv(io.StringIO(unknown))
        self.assertEqual(count, 0)
        self.assertIn("Baris 3", errors[0])
        self.assertEqual(table_counts()["transactions"], before)
        # 2) semua baris valid satu per satu, tapi riwayatnya jual melebihi kepemilikan
        oversell = good + "2026-02-04,VTI,SELL,999,1,0,USD,16000,\n"
        count, errors = ts.import_csv(io.StringIO(oversell))
        self.assertEqual(count, 0)
        self.assertEqual(len(errors), 1)
        self.assertEqual(table_counts()["transactions"], before)

    def test_list_transactions_filters(self):
        self.buy_vti(day="2026-01-05", notes="gaji januari")
        self.buy_vti(day="2026-02-05")
        self.assertEqual(len(ts.list_transactions(search="gaji")), 1)
        self.assertEqual(len(ts.list_transactions(date_from="2026-02-01")), 1)
        self.assertEqual(len(ts.list_transactions(kinds=["SELL"])), 0)
        self.assertEqual(len(ts.list_transactions(asset_id=self.bbri)), 0)
