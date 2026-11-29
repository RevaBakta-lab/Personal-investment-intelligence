"""Aset, posisi, ringkasan portofolio, dan riwayat nilai portofolio."""
import sqlite3

import numpy as np
import pandas as pd

from database.db import connection, get_setting, query_df
from services.currency_service import get_fx_rate
from services.market_data_service import (get_latest_price, get_price_series,
                                          get_refresh_settings, is_stale)
from services.transaction_service import load_all_transactions
from utils.calculations import average_cost, replay_transactions
from utils.validators import ASSET_CATEGORIES, normalize_ticker

POSITION_COLUMNS = [
    "asset_id", "ticker", "name", "category", "market", "country", "sector", "currency",
    "quantity", "avg_cost", "price", "price_source", "price_time", "stale", "fx_rate",
    "market_value", "cost_base", "unrealized_pl", "unrealized_pct", "realized_pl",
    "bought_base", "allocation_pct"]


# ---------- aset ----------
def list_assets():
    return query_df("SELECT * FROM assets ORDER BY category, ticker")


def add_asset(ticker, name, category, currency, market="", country="", sector=""):
    ticker = normalize_ticker(ticker)
    if not ticker or not name.strip():
        raise ValueError("Ticker dan nama aset wajib diisi.")
    if category not in ASSET_CATEGORIES:
        raise ValueError("Kategori aset tidak valid.")
    try:
        with connection() as conn:
            cur = conn.execute(
                "INSERT INTO assets (ticker, name, category, market, currency, country, sector) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (ticker, name.strip(), category, market.strip(), currency.strip().upper(),
                 country.strip(), sector.strip()))
            return cur.lastrowid
    except sqlite3.IntegrityError:
        raise ValueError(f"Ticker {ticker} sudah ada.")


def update_asset(asset_id, name, category, market="", country="", sector=""):
    if category not in ASSET_CATEGORIES:
        raise ValueError("Kategori aset tidak valid.")
    with connection() as conn:
        conn.execute("UPDATE assets SET name=?, category=?, market=?, country=?, sector=? "
                     "WHERE id=?", (name.strip(), category, market.strip(), country.strip(),
                                    sector.strip(), asset_id))


def delete_asset(asset_id):
    with connection() as conn:
        used = conn.execute(
            "SELECT (SELECT COUNT(*) FROM transactions WHERE asset_id = ?) + "
            "(SELECT COUNT(*) FROM dividends WHERE asset_id = ?)", (asset_id, asset_id)).fetchone()[0]
        if used:
            raise ValueError("Aset masih punya transaksi atau dividen. Hapus itu dulu.")
        conn.execute("DELETE FROM assets WHERE id = ?", (asset_id,))


# ---------- dividen (dibaca di sini agar total return bisa dihitung) ----------
def dividends_by_asset_base(base_currency):
    """Total dividen bersih (setelah pajak) per aset, dikonversi ke base currency."""
    rows = query_df("SELECT asset_id, amount - tax AS net, currency FROM dividends")
    totals = {}
    for r in rows.itertuples():
        rate = get_fx_rate(r.currency, base_currency) or 1.0
        totals[r.asset_id] = totals.get(r.asset_id, 0.0) + r.net * rate
    return totals


# ---------- posisi ----------
def get_positions(base_currency=None):
    """Satu baris per aset yang punya transaksi. -> (DataFrame, daftar_peringatan)."""
    base = base_currency or get_setting("base_currency", "IDR")
    stale_hours = get_refresh_settings()["stale_after_hours"]
    txs = load_all_transactions()
    rows, warnings = [], []

    for asset in list_assets().to_dict("records"):
        history = txs[txs.asset_id == asset["id"]].to_dict("records")
        if not history:
            continue
        try:
            state, _ = replay_transactions(history)
        except ValueError as exc:
            warnings.append(f"{asset['ticker']}: {exc}")
            continue

        # Harga: cash = 1; lainnya dari price_history; terakhir dari harga transaksi
        if asset["category"] == "Cash":
            price, source, price_time, stale = 1.0, "cash", None, False
        else:
            latest = get_latest_price(asset["id"])
            if latest:
                price, source, price_time = latest["price"], latest["source"], latest["timestamp"]
                stale = is_stale(price_time, stale_hours)
            else:
                traded = [t["price"] for t in history if t["price"] > 0]
                price, source, price_time, stale = (traded[-1] if traded else 0.0,
                                                    "last_transaction", None, True)

        # Kurs: terbaru jika ada, jika tidak pakai kurs dari transaksi terakhir
        fx = get_fx_rate(asset["currency"], base)
        if fx is None:
            fx = history[-1]["exchange_rate"]
            warnings.append(f"Kurs {asset['currency']}/{base} belum diisi; memakai kurs transaksi "
                            f"terakhir untuk {asset['ticker']}. Isi di Settings.")

        value = state["quantity"] * price * fx
        pl = value - state["cost_base"] if state["quantity"] > 0 else 0.0
        rows.append({
            "asset_id": asset["id"], "ticker": asset["ticker"], "name": asset["name"],
            "category": asset["category"], "market": asset["market"],
            "country": asset["country"], "sector": asset["sector"], "currency": asset["currency"],
            "quantity": state["quantity"], "avg_cost": average_cost(state), "price": price,
            "price_source": source, "price_time": price_time, "stale": stale, "fx_rate": fx,
            "market_value": value, "cost_base": state["cost_base"], "unrealized_pl": pl,
            "unrealized_pct": pl / state["cost_base"] * 100 if state["cost_base"] > 0 else 0.0,
            "realized_pl": state["realized_base"], "bought_base": state["bought_base"],
            "allocation_pct": 0.0})

    df = pd.DataFrame(rows, columns=POSITION_COLUMNS)
    total_open = df.loc[df.quantity > 0, "market_value"].sum()
    if total_open > 0:
        df["allocation_pct"] = np.where(df.quantity > 0, df.market_value / total_open * 100, 0.0)
    return df, sorted(set(warnings))


def get_portfolio_summary(base_currency=None):
    base = base_currency or get_setting("base_currency", "IDR")
    positions, warnings = get_positions(base)
    open_ = positions[positions.quantity > 0]
    risky = open_[open_.category != "Cash"]
    non_cash_all = positions[positions.category != "Cash"]

    cash = open_.loc[open_.category == "Cash", "market_value"].sum()
    invested = risky.cost_base.sum()
    market_risky = risky.market_value.sum()
    unrealized = market_risky - invested
    realized = non_cash_all.realized_pl.sum()
    dividends = sum(dividends_by_asset_base(base).values())
    bought = non_cash_all.bought_base.sum()
    total_pl = unrealized + realized + dividends
    return {
        "base": base, "positions": positions, "warnings": warnings,
        "total_value": market_risky + cash, "invested": invested, "unrealized_pl": unrealized,
        "unrealized_pct": unrealized / invested * 100 if invested else 0.0,
        "realized_pl": realized, "dividends": dividends, "cash": cash,
        "total_return_pct": total_pl / bought * 100 if bought else 0.0,
        "stale_assets": risky.loc[risky.stale, "ticker"].tolist()}


# ---------- riwayat nilai portofolio ----------
def _price_series(asset, trades, days):
    if asset["category"] == "Cash":
        return pd.Series(1.0, index=days)
    trades = trades[trades.transaction_type.isin(["BUY", "SELL"]) & (trades.price > 0)]
    prices = pd.Series(trades.price.values, index=pd.to_datetime(trades.transaction_date))
    stored = get_price_series(asset["id"])
    if not stored.empty:
        prices = pd.concat([prices, stored])        # harga tersimpan menimpa harga transaksi
    prices = prices[~prices.index.duplicated(keep="last")].sort_index()
    if prices.empty:
        return pd.Series(0.0, index=days)
    return prices.reindex(prices.index.union(days)).ffill().reindex(days).bfill()


def portfolio_history(base_currency=None):
    """Nilai harian investasi (TANPA cash) dan modal yang ditanam.

    Kolom: value, invested, flows. flows = uang masuk (+) / keluar (-) ke investasi hari itu.
    Kurs memakai nilai terbaru (atau kurs transaksi terakhir), jadi pergerakan kurs
    historis tidak ikut tergambar.
    """
    base = base_currency or get_setting("base_currency", "IDR")
    txs = load_all_transactions()
    empty = pd.DataFrame(columns=["value", "invested", "flows"], dtype=float)
    if txs.empty:
        return empty
    days = pd.date_range(pd.to_datetime(txs.transaction_date.min()), pd.Timestamp.today().normalize())
    value, invested = pd.Series(0.0, index=days), pd.Series(0.0, index=days)

    for asset in list_assets().to_dict("records"):
        if asset["category"] == "Cash":
            continue
        trades = txs[txs.asset_id == asset["id"]]
        if trades.empty:
            continue
        try:
            _, history = replay_transactions(trades.to_dict("records"))
        except ValueError:
            continue
        state = pd.DataFrame([{"date": pd.Timestamp(d), "quantity": s["quantity"],
                               "cost_base": s["cost_base"]} for d, s in history])
        state = state.groupby("date").last()
        state = state.reindex(state.index.union(days)).ffill().reindex(days).fillna(0.0)
        fx = get_fx_rate(asset["currency"], base) or trades.exchange_rate.iloc[-1]
        value += state.quantity * _price_series(asset, trades, days) * fx
        invested += state.cost_base

    txs = txs.merge(list_assets()[["id", "category"]], left_on="asset_id", right_on="id")
    txs = txs[txs.category != "Cash"]
    amount = np.where(txs.transaction_type == "BUY",
                      (txs.quantity * txs.price + txs.fee) * txs.exchange_rate,
                      np.where(txs.transaction_type == "SELL",
                               -(txs.quantity * txs.price - txs.fee) * txs.exchange_rate, 0.0))
    flows = (pd.Series(amount, index=pd.to_datetime(txs.transaction_date))
             .groupby(level=0).sum().reindex(days, fill_value=0.0))
    return pd.DataFrame({"value": value, "invested": invested, "flows": flows})
