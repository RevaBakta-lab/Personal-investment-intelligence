"""Analisis risiko dari data harga historis yang tersimpan di price_history.

Catatan: return dihitung dalam mata uang asli tiap aset (pengaruh kurs tidak termasuk).
"""
import pandas as pd

from services.market_data_service import get_price_series
from utils.calculations import (annualized_volatility, calculate_beta, max_drawdown,
                                sharpe_ratio)

BENCHMARKS = {"S&P 500": "^GSPC", "Nasdaq 100": "^NDX", "IHSG": "^JKSE", "Bitcoin": "BTC-USD"}
MIN_POINTS = 30


def asset_returns(positions):
    """Return harian tiap aset non-cash. -> (DataFrame, daftar aset yang dilewati)."""
    held = positions[(positions.quantity > 0) & (positions.category != "Cash")]
    columns, skipped = {}, []
    for row in held.itertuples():
        prices = get_price_series(row.asset_id)
        if len(prices) < MIN_POINTS:
            skipped.append(row.ticker)
        else:
            columns[row.ticker] = prices.pct_change().dropna()
    if not columns:
        return pd.DataFrame(), skipped
    return pd.concat(columns, axis=1, join="inner").dropna(), skipped


def portfolio_returns(returns, positions):
    """Return portofolio = rata-rata tertimbang return aset (bobot nilai pasar saat ini)."""
    weights = positions.set_index("ticker").market_value.reindex(returns.columns)
    return (returns * (weights / weights.sum())).sum(axis=1)


def risk_metrics(port_returns, risk_free_annual=0.0):
    index = (1 + port_returns).cumprod()
    return {"volatility": annualized_volatility(port_returns),
            "max_drawdown": max_drawdown(index),
            "sharpe": sharpe_ratio(port_returns, risk_free_annual),
            "observations": len(port_returns)}


def beta_vs_benchmark(port_returns, benchmark_prices):
    benchmark_returns = benchmark_prices.pct_change().dropna()
    return calculate_beta(port_returns, benchmark_returns)


def stress_test(total_value, drops=(5, 10, 20, 30)):
    """Simulasi (BUKAN prediksi): nilai portofolio jika turun sekian persen."""
    return pd.DataFrame([{"scenario": f"-{d}%", "estimated_value": total_value * (1 - d / 100),
                          "loss": total_value * d / 100} for d in drops])
