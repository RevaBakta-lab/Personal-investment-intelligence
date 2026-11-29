import sqlite3
import tempfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from database.db import get_setting, set_setting, table_counts
from services import analytics_service as an
from services import backup_service as bk
from services import dividend_service as dv
from services import goal_service as gs
from services import market_data_service as md
from services import portfolio_service as ps
from services import risk_service as rs
from services import simulator_service as sim
from services import transaction_service as ts
from tests.helpers import DbTestCase


class SimulatorTest(DbTestCase):
    def test_dca_matches_formula(self):
        df = sim.dca_projection(0, 800_000, 0.08, 20)
        i = (1.08) ** (1 / 12) - 1
        expected = 800_000 * (((1 + i) ** 240 - 1) / i)
        self.assertAlmostEqual(df.value.iloc[-1], expected, places=2)
        self.assertEqual(df.contributed.iloc[-1], 800_000 * 240)

    def test_dca_annual_increase(self):
        flat = sim.dca_projection(0, 100, 0, 2)
        grown = sim.dca_projection(0, 100, 0, 2, annual_increase=0.5)
        self.assertEqual(flat.contributed.iloc[-1], 2400)
        self.assertEqual(grown.contributed.iloc[-1], 100 * 12 + 150 * 12)

    def test_monte_carlo_zero_vol_equals_dca_and_is_reproducible(self):
        det = sim.dca_projection(1_000_000, 500_000, 0.08, 5).value.iloc[-1]
        mc = sim.monte_carlo(1_000_000, 500_000, 0.08, 0.0, 5, n_sim=10, seed=1)
        self.assertAlmostEqual(mc["percentiles"][50], det, places=2)
        a = sim.monte_carlo(0, 100, 0.08, 0.15, 5, n_sim=500, target=8000, seed=7)
        b = sim.monte_carlo(0, 100, 0.08, 0.15, 5, n_sim=500, target=8000, seed=7)
        self.assertTrue(np.array_equal(a["final"], b["final"]))
        p = a["percentiles"]
        self.assertTrue(p[10] < p[25] < p[50] < p[75] < p[90])
        self.assertTrue(0 < a["probability"] < 1)

    def test_required_monthly_and_months_to_target_are_consistent(self):
        need = sim.required_monthly(100_000_000, 10_000_000, 0.08, 120)
        end = sim.dca_projection(10_000_000, need, 0.08, 10).value.iloc[-1]
        self.assertAlmostEqual(end, 100_000_000, delta=1)
        self.assertEqual(sim.months_to_target(100_000_000, 10_000_000, need, 0.08), 120)
        self.assertEqual(sim.required_monthly(100, 500, 0.05, 12), 0.0)
        self.assertIsNone(sim.months_to_target(1e9, 0, 0, 0))
        self.assertAlmostEqual(sim.retirement_target(10_000_000, 0, 10), 3_000_000_000)


class AnalyticsRiskTest(DbTestCase):
    def setUp(self):
        super().setUp()
        self.a = ps.add_asset("AAA", "Aset A", "US stocks", "IDR", country="US", sector="Tech")
        self.b = ps.add_asset("BBB", "Aset B", "Indonesian stocks", "IDR", country="ID")
        for asset, qty in ((self.a, 10), (self.b, 30)):
            ts.add_transaction(asset_id=asset, transaction_type="BUY", quantity=qty, price=100,
                               transaction_date="2026-01-01")
        md.save_price(self.a, 150, "IDR", "manual"); md.save_price(self.b, 90, "IDR", "manual")

    def test_allocation_concentration_best_worst(self):
        positions, _ = ps.get_positions("IDR")
        by_class = an.allocation(positions, "category")
        self.assertAlmostEqual(by_class.pct.sum(), 100)
        by_sector = an.allocation(positions, "sector")
        self.assertIn("Tidak diisi", by_sector.group.tolist())
        conc = an.concentration(positions)
        self.assertEqual(conc["largest"], "BBB")                 # 2700 vs 1500
        self.assertAlmostEqual(conc["top1"], 2700 / 4200 * 100)
        best, worst = an.best_worst(positions)
        self.assertEqual((best.ticker, worst.ticker), ("AAA", "BBB"))

    def test_contribution_sums_to_total_return(self):
        positions, _ = ps.get_positions("IDR")
        table = an.contribution_table(positions, "IDR")
        summary = ps.get_portfolio_summary("IDR")
        self.assertAlmostEqual(table.contribution_pct.sum(), summary["total_return_pct"])

    def test_period_returns_and_filter(self):
        idx = pd.date_range("2026-01-01", periods=70)
        hist = pd.DataFrame({"value": np.linspace(100, 170, 70), "invested": 100.0,
                             "flows": 0.0}, index=idx)
        hist.loc[idx[0], "flows"] = 100.0
        r = an.period_returns(hist)
        self.assertAlmostEqual(r["total"], 0.70, places=2)
        self.assertGreater(len(r["monthly"]), 1)
        self.assertEqual(len(an.filter_period(hist, "ALL")), 70)
        self.assertEqual(len(an.filter_period(hist, "1M", today="2026-03-11")), 29)   # 11 Feb s/d 11 Mar
        self.assertTrue(len(an.filter_period(hist, "YTD", today="2026-03-11")) == 70)

    def test_risk_metrics_need_history_and_stress_test(self):
        positions, _ = ps.get_positions("IDR")
        returns, skipped = rs.asset_returns(positions)
        self.assertTrue(returns.empty)
        self.assertEqual(sorted(skipped), ["AAA", "BBB"])
        rng = np.random.default_rng(3)
        days = pd.date_range("2025-06-01", periods=120)
        market = pd.Series(100 * np.cumprod(1 + rng.normal(0.0005, 0.01, 120)), index=days)
        md.save_history(self.a, market * 1.0, "IDR")
        md.save_history(self.b, market, "IDR")
        positions, _ = ps.get_positions("IDR")
        returns, skipped = rs.asset_returns(positions)
        self.assertEqual(sorted(returns.columns), ["AAA", "BBB"])
        port = rs.portfolio_returns(returns, positions)
        metrics = rs.risk_metrics(port)
        self.assertLess(metrics["max_drawdown"], 0)
        self.assertGreater(metrics["volatility"], 0)
        self.assertAlmostEqual(rs.beta_vs_benchmark(port, market), 1.0, places=6)
        table = rs.stress_test(10_000_000)
        self.assertEqual(table.loc[table.scenario == "-20%", "estimated_value"].iloc[0], 8_000_000)
        self.assertEqual(table.loc[table.scenario == "-20%", "loss"].iloc[0], 2_000_000)


class DividendGoalBackupTest(DbTestCase):
    def setUp(self):
        super().setUp()
        self.a = ps.add_asset("AAA", "Aset A", "US stocks", "IDR")
        ts.add_transaction(asset_id=self.a, transaction_type="BUY", quantity=100, price=1000,
                           transaction_date="2026-01-01")
        md.save_price(self.a, 1250, "IDR", "manual")

    def test_dividends_yield_and_validation(self):
        today = date.today().isoformat()
        dv.add_dividend(self.a, 10_000, 1_000, "IDR", today)
        for bad in ((0, 0), (100, 200), (100, -1)):
            with self.assertRaises(ValueError):
                dv.add_dividend(self.a, bad[0], bad[1], "IDR", today)
        with self.assertRaises(ValueError):
            dv.add_dividend(self.a, 100, 0, "USD", today)
        s = dv.dividend_summary("IDR")
        self.assertAlmostEqual(s["total"], 9_000)
        row = s["per_asset"].iloc[0]
        self.assertAlmostEqual(row.yield_on_cost, 9_000 / 100_000 * 100)
        self.assertAlmostEqual(row.yield_on_market, 9_000 / 125_000 * 100)
        self.assertEqual(len(s["monthly"]), 1)
        dv.delete_dividend(int(s["history"].id.iloc[0]))
        self.assertEqual(dv.dividend_summary("IDR")["total"], 0.0)

    def test_goal_progress(self):
        gs.add_goal("Dana darurat", 100_000_000, "2030-01-01", 2_000_000, 20_000_000, 0.0)
        goal = gs.list_goals().iloc[0].to_dict()
        p = gs.goal_progress(goal, today=date(2026, 1, 15))
        self.assertAlmostEqual(p["progress_pct"], 20)
        self.assertEqual(p["months_left"], 40)                       # 80 jt / 2 jt
        self.assertEqual(p["estimated_date"], date(2029, 5, 1))   # Jan 2026 + 40 bulan
        self.assertAlmostEqual(p["required_monthly"], 80_000_000 / 48)  # sampai Jan 2030
        with self.assertRaises(ValueError):
            gs.add_goal("", 1, None, 0, 0, 0.08)
        gs.delete_goal(int(goal["id"]))
        self.assertTrue(gs.list_goals().empty)

    def test_backup_restore_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            backup = bk.backup_database(tmp)
            self.assertTrue(bk.is_valid_backup(backup))
            ts.add_transaction(asset_id=self.a, transaction_type="BUY", quantity=1, price=1,
                               transaction_date="2026-02-01")
            self.assertEqual(table_counts()["transactions"], 2)
            safety = bk.restore_database(backup, tmp)
            self.assertEqual(table_counts()["transactions"], 1)       # kembali ke kondisi backup
            self.assertTrue(safety.exists())
            junk = Path(tmp) / "junk.db"
            junk.write_text("bukan sqlite")
            with self.assertRaises(ValueError):
                bk.restore_database(junk, tmp)
            self.assertEqual(table_counts()["transactions"], 1)       # data tidak tersentuh

    def test_refresh_settings_roundtrip(self):
        self.assertEqual(md.get_refresh_settings()["stale_after_hours"], 72)
        md.set_refresh_settings({"stale_after_hours": 24})
        self.assertEqual(md.get_refresh_settings()["stale_after_hours"], 24)
