import unittest

import pandas as pd

from utils.calculations import (average_cost, calculate_beta, daily_returns, max_drawdown,
                                replay_transactions, sharpe_ratio, time_weighted_return, xirr)


def tx(kind, q=0, p=0, fee=0, fx=1, date="2026-01-01"):
    return {"transaction_type": kind, "quantity": q, "price": p, "fee": fee,
            "exchange_rate": fx, "transaction_date": date}


class ReplayTest(unittest.TestCase):
    def test_average_cost_with_fee(self):
        state, _ = replay_transactions([tx("BUY", 10, 100, 10), tx("BUY", 10, 120, 10)])
        self.assertEqual(state["quantity"], 20)
        self.assertAlmostEqual(state["cost_local"], 2220)          # 1010 + 1210
        self.assertAlmostEqual(average_cost(state), 111)

    def test_sell_realized_pl(self):
        state, _ = replay_transactions([tx("BUY", 10, 100, 0), tx("SELL", 4, 150, 20)])
        # cost keluar = 400, hasil bersih = 600 - 20 = 580 -> realized 180
        self.assertAlmostEqual(state["realized_local"], 180)
        self.assertAlmostEqual(state["cost_local"], 600)
        self.assertEqual(state["quantity"], 6)

    def test_base_currency_uses_transaction_fx(self):
        state, _ = replay_transactions([tx("BUY", 1, 100, 0, fx=15000),
                                        tx("SELL", 1, 110, 0, fx=16000)])
        self.assertAlmostEqual(state["realized_base"], 110 * 16000 - 100 * 15000)
        self.assertEqual(state["quantity"], 0)
        self.assertEqual(state["cost_base"], 0)

    def test_oversell_raises(self):
        with self.assertRaises(ValueError):
            replay_transactions([tx("BUY", 1, 100), tx("SELL", 2, 100)])

    def test_sell_before_buy_raises(self):
        with self.assertRaises(ValueError):
            replay_transactions([tx("SELL", 1, 100), tx("BUY", 1, 100)])

    def test_split_keeps_cost(self):
        state, _ = replay_transactions([tx("BUY", 10, 100), tx("SPLIT", 2)])
        self.assertEqual(state["quantity"], 20)
        self.assertAlmostEqual(average_cost(state), 50)

    def test_fee_reduces_realized(self):
        state, _ = replay_transactions([tx("BUY", 1, 100), tx("FEE", fee=5, fx=2)])
        self.assertAlmostEqual(state["realized_local"], -5)
        self.assertAlmostEqual(state["realized_base"], -10)

    def test_cash_deposit_withdrawal_not_realized(self):
        state, _ = replay_transactions([tx("DEPOSIT", 1000, 1), tx("WITHDRAWAL", 400, 1)])
        self.assertEqual(state["quantity"], 600)
        self.assertEqual(state["realized_local"], 0)


class MetricsTest(unittest.TestCase):
    def test_xirr_ten_percent(self):
        result = xirr([("2025-01-01", -1000), ("2026-01-01", 1100)])
        self.assertAlmostEqual(result, 0.10, places=3)

    def test_xirr_one_direction_is_none(self):
        self.assertIsNone(xirr([("2025-01-01", -1000), ("2026-01-01", -5)]))

    def test_twr_ignores_deposits(self):
        idx = pd.date_range("2026-01-01", periods=3)
        values = pd.Series([100.0, 110.0, 220.0], index=idx)
        flows = pd.Series([100.0, 0.0, 100.0], index=idx)   # setoran 100 di hari 1 dan 3
        r = daily_returns(values, flows)
        self.assertAlmostEqual(time_weighted_return(r), 1.1 * (120 / 110) - 1)

    def test_beta_known(self):
        market = pd.Series([0.01, -0.02, 0.015, 0.005, -0.01, 0.02])
        self.assertAlmostEqual(calculate_beta(1.5 * market, market), 1.5)
        self.assertIsNone(calculate_beta(market, market * 0))

    def test_drawdown_and_sharpe(self):
        self.assertAlmostEqual(max_drawdown(pd.Series([100, 120, 90, 130])), -0.25)
        self.assertIsNone(sharpe_ratio(pd.Series([0.01, 0.01, 0.01])))
        self.assertGreater(sharpe_ratio(pd.Series([0.02, 0.01, 0.03, -0.005])), 0)


if __name__ == "__main__":
    unittest.main()
