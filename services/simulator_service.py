"""DCA, Monte Carlo, dan kalkulator target. Semua fungsi murni (tanpa database)."""
import math

import numpy as np
import pandas as pd

SCENARIOS = {"Conservative": 0.05, "Moderate": 0.08, "Optimistic": 0.12}


def monthly_rate(annual_return):
    return (1 + annual_return) ** (1 / 12) - 1


def dca_projection(initial, monthly, annual_return, years, annual_increase=0.0):
    """Proyeksi bulanan. Setoran di akhir bulan; naik `annual_increase` tiap 12 bulan."""
    rate, value, contributed, pmt = monthly_rate(annual_return), initial, initial, monthly
    rows = [(0, contributed, value)]
    for month in range(1, int(years * 12) + 1):
        value = value * (1 + rate) + pmt
        contributed += pmt
        rows.append((month, contributed, value))
        if month % 12 == 0:
            pmt *= 1 + annual_increase
    df = pd.DataFrame(rows, columns=["month", "contributed", "value"])
    df["profit"] = df.value - df.contributed
    return df


def monte_carlo(initial, monthly, annual_return, volatility, years, n_sim=5000,
                target=None, seed=42):
    """Simulasi GBM bulanan. Dengan seed sama, hasil selalu sama.

    Drift log-return dipilih agar rata-rata pertumbuhan = (1 + annual_return) per tahun;
    jika volatility = 0 hasilnya identik dengan dca_projection.
    """
    rng = np.random.default_rng(seed)
    months, dt = int(years * 12), 1 / 12
    drift = math.log(1 + annual_return) * dt - 0.5 * volatility ** 2 * dt
    growth = np.exp(drift + volatility * math.sqrt(dt) * rng.standard_normal((n_sim, months)))
    paths = np.empty((n_sim, months + 1))
    paths[:, 0] = initial
    for m in range(months):
        paths[:, m + 1] = paths[:, m] * growth[:, m] + monthly
    levels = [10, 25, 50, 75, 90]
    bands = pd.DataFrame(np.percentile(paths, levels, axis=0).T,
                         columns=[f"p{p}" for p in levels])
    return {"final": paths[:, -1], "bands": bands,
            "percentiles": {p: float(np.percentile(paths[:, -1], p)) for p in levels},
            "probability": float((paths[:, -1] >= target).mean()) if target else None}


def required_monthly(target, current, annual_return, months):
    """Setoran bulanan agar `current` tumbuh menjadi `target` dalam `months` bulan."""
    if months <= 0:
        return max(0.0, target - current)
    i = monthly_rate(annual_return)
    grown = current * (1 + i) ** months
    if i == 0:
        return max(0.0, (target - current) / months)
    return max(0.0, (target - grown) * i / ((1 + i) ** months - 1))


def months_to_target(target, current, monthly, annual_return, max_years=100):
    """Berapa bulan sampai target tercapai. None jika tidak tercapai dalam max_years."""
    i, value = monthly_rate(annual_return), current
    for month in range(0, max_years * 12 + 1):
        if value >= target:
            return month
        value = value * (1 + i) + monthly
    return None


def retirement_target(monthly_expense_today, inflation, years, withdrawal_rate=0.04):
    """Dana pensiun = pengeluaran tahunan (disesuaikan inflasi) / tingkat penarikan."""
    annual_expense = monthly_expense_today * 12 * (1 + inflation) ** years
    return annual_expense / withdrawal_rate
