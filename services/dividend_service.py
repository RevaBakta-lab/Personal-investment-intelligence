"""Pencatatan dividen dan perhitungan yield."""
from datetime import date, timedelta

import pandas as pd

from database.db import connection, query_df
from services.currency_service import get_fx_rate
from services.portfolio_service import get_positions


def add_dividend(asset_id, amount, tax, currency, received_date):
    if amount <= 0:
        raise ValueError("Jumlah dividen harus lebih dari 0.")
    if tax < 0 or tax > amount:
        raise ValueError("Pajak tidak boleh negatif atau lebih besar dari dividen.")
    try:
        received = date.fromisoformat(str(received_date)[:10]).isoformat()
    except ValueError:
        raise ValueError("Tanggal harus berformat YYYY-MM-DD.")
    with connection() as conn:
        asset = conn.execute("SELECT currency FROM assets WHERE id = ?", (asset_id,)).fetchone()
        if asset is None:
            raise ValueError("Aset tidak ditemukan.")
        if currency.upper() != asset["currency"]:
            raise ValueError(f"Mata uang dividen harus {asset['currency']} (sama dengan aset).")
        conn.execute("INSERT INTO dividends (asset_id, amount, tax, currency, received_date) "
                     "VALUES (?, ?, ?, ?, ?)", (asset_id, amount, tax, currency.upper(), received))


def delete_dividend(dividend_id):
    with connection() as conn:
        conn.execute("DELETE FROM dividends WHERE id = ?", (dividend_id,))


def list_dividends():
    return query_df(
        "SELECT d.id, d.received_date AS date, a.ticker, a.name, d.amount, d.tax, "
        "d.amount - d.tax AS net, d.currency, d.asset_id FROM dividends d "
        "JOIN assets a ON a.id = d.asset_id ORDER BY d.received_date DESC, d.id DESC")


def dividend_summary(base):
    """Ringkasan dalam base currency: total, per bulan, per tahun, dan yield per aset."""
    df = list_dividends()
    empty = {"history": df, "total": 0.0, "monthly": pd.Series(dtype=float),
             "yearly": pd.Series(dtype=float), "per_asset": pd.DataFrame()}
    if df.empty:
        return empty
    df["net_base"] = df.net * df.currency.map(lambda c: get_fx_rate(c, base) or 1.0)
    when = pd.to_datetime(df.date)
    monthly = df.groupby(when.dt.to_period("M").astype(str)).net_base.sum().sort_index()
    yearly = df.groupby(when.dt.year).net_base.sum().sort_index()

    cutoff = (date.today() - timedelta(days=365)).isoformat()
    ttm = df[df.date >= cutoff].groupby("asset_id").net_base.sum()      # 12 bulan terakhir
    positions, _ = get_positions(base)
    table = positions[positions.quantity > 0].copy()
    table["total_net"] = table.asset_id.map(df.groupby("asset_id").net_base.sum()).fillna(0.0)
    table["ttm_net"] = table.asset_id.map(ttm).fillna(0.0)
    table["yield_on_cost"] = table.ttm_net / table.cost_base.where(table.cost_base > 0) * 100
    table["yield_on_market"] = table.ttm_net / table.market_value.where(table.market_value > 0) * 100
    per_asset = table[table.total_net > 0][
        ["ticker", "name", "total_net", "ttm_net", "yield_on_cost", "yield_on_market"]]
    return {"history": df, "total": float(df.net_base.sum()), "monthly": monthly,
            "yearly": yearly, "per_asset": per_asset.fillna(0.0).reset_index(drop=True)}
