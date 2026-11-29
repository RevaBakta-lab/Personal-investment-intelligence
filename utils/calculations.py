"""Rumus keuangan murni (tanpa database dan tanpa Streamlit) supaya mudah diuji.

Metode biaya: AVERAGE COST. Setiap posisi dilacak dalam dua mata uang sekaligus:
  - mata uang asli aset (cost_local), dan
  - base currency (cost_base) memakai kurs yang tercatat saat transaksi.
"""
import numpy as np
import pandas as pd

EPS = 1e-9


def replay_transactions(transactions):
    """Putar ulang transaksi satu aset (urut tanggal, lalu id).

    Tiap transaksi adalah dict dengan kunci: transaction_type, quantity, price, fee,
    exchange_rate, transaction_date.
    Mengembalikan (state_akhir, riwayat) dengan riwayat = [(tanggal, state), ...].
    Melempar ValueError jika ada penjualan melebihi kepemilikan.

    Aturan per jenis transaksi:
      BUY / DEPOSIT      : tambah quantity; biaya = quantity x price + fee
      SELL               : realized = hasil bersih jual - (average cost x quantity)
      WITHDRAWAL         : kurangi quantity dan biaya, TIDAK dihitung sebagai realized
      SPLIT              : quantity dikali rasio (quantity di transaksi = rasio split)
      FEE                : biaya mandiri, mengurangi realized P/L
      DIVIDEND           : diabaikan di sini (dividen dicatat di tabel dividends)
    """
    s = {"quantity": 0.0, "cost_local": 0.0, "cost_base": 0.0,
         "realized_local": 0.0, "realized_base": 0.0, "bought_base": 0.0}
    history = []
    for t in transactions:
        kind = t["transaction_type"]
        q, p = float(t["quantity"]), float(t["price"])
        fee, fx = float(t["fee"]), float(t["exchange_rate"])

        if kind in ("BUY", "DEPOSIT"):
            cost = q * p + fee
            s["quantity"] += q
            s["cost_local"] += cost
            s["cost_base"] += cost * fx
            if kind == "BUY":
                s["bought_base"] += cost * fx

        elif kind in ("SELL", "WITHDRAWAL"):
            if q > s["quantity"] + EPS:
                raise ValueError(
                    f"{kind} {q:g} pada {t['transaction_date']} melebihi kepemilikan "
                    f"({s['quantity']:g}).")
            fraction = q / s["quantity"] if s["quantity"] else 0.0
            cost_out_local = s["cost_local"] * fraction   # bagian biaya yang ikut keluar
            cost_out_base = s["cost_base"] * fraction
            if kind == "SELL":
                proceeds = q * p - fee
                s["realized_local"] += proceeds - cost_out_local
                s["realized_base"] += proceeds * fx - cost_out_base
            s["quantity"] -= q
            s["cost_local"] -= cost_out_local
            s["cost_base"] -= cost_out_base
            if s["quantity"] < EPS:  # posisi habis: bersihkan sisa pembulatan
                s["quantity"] = s["cost_local"] = s["cost_base"] = 0.0

        elif kind == "SPLIT":
            s["quantity"] *= q

        elif kind == "FEE":
            s["realized_local"] -= fee
            s["realized_base"] -= fee * fx

        history.append((t["transaction_date"], dict(s)))
    return s, history


def average_cost(state):
    """Harga rata-rata per unit (mata uang asli)."""
    return state["cost_local"] / state["quantity"] if state["quantity"] > 0 else 0.0


def xirr(cashflows):
    """Money-Weighted Return tahunan. cashflows: [(tanggal, jumlah)], keluar < 0, masuk > 0.

    Mengembalikan None jika tidak bisa dihitung (misalnya arus kas hanya satu arah).
    Dicari dengan bisection: r yang membuat total nilai sekarang = 0.
    """
    flows = [(pd.Timestamp(d), float(a)) for d, a in cashflows if a]
    if len(flows) < 2 or not any(a > 0 for _, a in flows) or not any(a < 0 for _, a in flows):
        return None
    t0 = min(d for d, _ in flows)

    def npv(rate):
        return sum(a / (1 + rate) ** ((d - t0).days / 365.0) for d, a in flows)

    low, high = -0.99, 10.0
    if npv(low) * npv(high) > 0:
        return None
    for _ in range(200):
        mid = (low + high) / 2
        if npv(low) * npv(mid) <= 0:
            high = mid
        else:
            low = mid
    return (low + high) / 2


def daily_returns(values, flows):
    """Return harian yang tidak terpengaruh setoran/penarikan.

    return_t = (nilai_t - arus_kas_t) / nilai_(t-1) - 1
    values: Series nilai akhir hari. flows: Series arus kas masuk (+) / keluar (-).
    """
    flows = flows.reindex(values.index).fillna(0.0)
    previous = values.shift(1)
    returns = (values - flows) / previous - 1
    return returns[previous > 0].dropna()


def time_weighted_return(returns):
    """TWR = hasil kali (1 + return) di semua periode, dikurangi 1."""
    return float((1 + returns).prod() - 1) if len(returns) else 0.0


def calculate_beta(asset_returns, market_returns):
    """Beta = kovarians(aset, pasar) / varians(pasar). None jika data kurang."""
    data = pd.concat([asset_returns, market_returns], axis=1, join="inner").dropna()
    if len(data) < 3:
        return None
    variance = np.var(data.iloc[:, 1], ddof=1)
    if variance == 0:
        return None
    return float(np.cov(data.iloc[:, 0], data.iloc[:, 1], ddof=1)[0, 1] / variance)


def annualized_volatility(returns, periods=252):
    return float(returns.std(ddof=1) * np.sqrt(periods))


def max_drawdown(values):
    """Penurunan terbesar dari puncak ke lembah (nilai negatif, mis. -0.25 = -25%)."""
    return float((values / values.cummax() - 1).min())


def sharpe_ratio(returns, risk_free_annual=0.0, periods=252):
    excess = returns - risk_free_annual / periods
    std = excess.std(ddof=1)
    return None if not std else float(excess.mean() / std * np.sqrt(periods))
