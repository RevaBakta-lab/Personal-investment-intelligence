"""Analisis portofolio: alokasi, return per periode, kontribusi, konsentrasi, XIRR."""
import pandas as pd

from services.portfolio_service import dividends_by_asset_base, portfolio_history
from services.transaction_service import load_all_transactions
from utils.calculations import daily_returns, time_weighted_return, xirr

ALLOCATION_KEYS = {"Asset": "ticker", "Asset class": "category", "Country": "country",
                   "Currency": "currency", "Sector": "sector"}


def open_positions(positions):
    return positions[positions.quantity > 0]


def allocation(positions, by):
    """Alokasi nilai pasar (base currency) berdasarkan kolom `by`."""
    open_ = open_positions(positions)
    if open_.empty:
        return pd.DataFrame(columns=["group", "market_value", "pct"])
    column = open_[by].replace("", "Tidak diisi")
    table = open_.assign(group=column).groupby("group", as_index=False).market_value.sum()
    table["pct"] = table.market_value / table.market_value.sum() * 100
    return table.sort_values("market_value", ascending=False).reset_index(drop=True)


def filter_period(df, label, today=None):
    """Potong DataFrame berindeks tanggal: 1M, 3M, 6M, YTD, 1Y, ALL."""
    today = pd.Timestamp(today or pd.Timestamp.today()).normalize()
    starts = {"1M": today - pd.DateOffset(months=1), "3M": today - pd.DateOffset(months=3),
              "6M": today - pd.DateOffset(months=6), "1Y": today - pd.DateOffset(years=1),
              "YTD": pd.Timestamp(today.year, 1, 1)}
    return df if label == "ALL" else df[df.index >= starts[label]]


def period_returns(history):
    """TWR harian/bulanan/tahunan dari riwayat nilai (setoran tidak dihitung sebagai return)."""
    if history.empty:
        return {"daily": pd.Series(dtype=float), "monthly": pd.Series(dtype=float),
                "yearly": pd.Series(dtype=float), "total": 0.0}
    daily = daily_returns(history.value, history.flows)
    compound = lambda freq: (1 + daily).resample(freq).prod() - 1
    return {"daily": daily, "monthly": compound("ME"), "yearly": compound("YE"),
            "total": time_weighted_return(daily)}


def contribution_table(positions, base):
    """Kontribusi tiap aset terhadap total return (unrealized + realized + dividen)."""
    risky = positions[positions.category != "Cash"].copy()
    if risky.empty:
        return risky
    dividends = dividends_by_asset_base(base)
    risky["dividends"] = risky.asset_id.map(dividends).fillna(0.0)
    risky["total_pl"] = risky.unrealized_pl + risky.realized_pl + risky.dividends
    total_bought = risky.bought_base.sum()
    risky["contribution_pct"] = risky.total_pl / total_bought * 100 if total_bought else 0.0
    return risky.sort_values("total_pl", ascending=False)[
        ["ticker", "name", "unrealized_pl", "realized_pl", "dividends", "total_pl",
         "contribution_pct"]].reset_index(drop=True)


def concentration(positions):
    open_ = open_positions(positions).sort_values("market_value", ascending=False)
    pct = open_.allocation_pct
    return {"top1": pct.head(1).sum(), "top3": pct.head(3).sum(), "top5": pct.head(5).sum(),
            "largest": open_.ticker.iloc[0] if len(open_) else "-",
            "top_holdings": open_[["ticker", "name", "allocation_pct"]].head(5)}


def best_worst(positions):
    risky = open_positions(positions)
    risky = risky[risky.category != "Cash"]
    if risky.empty:
        return None, None
    ranked = risky.sort_values("unrealized_pct")
    return ranked.iloc[-1], ranked.iloc[0]


def portfolio_xirr(base, current_value):
    """Money-Weighted Return tahunan: BUY = uang keluar, SELL/dividen = masuk,
    ditambah nilai investasi saat ini sebagai arus kas akhir."""
    txs = load_all_transactions()
    if txs.empty:
        return None
    from services.portfolio_service import list_assets
    txs = txs.merge(list_assets()[["id", "category"]], left_on="asset_id", right_on="id")
    flows = []
    for t in txs[txs.category != "Cash"].itertuples():
        if t.transaction_type == "BUY":
            flows.append((t.transaction_date, -(t.quantity * t.price + t.fee) * t.exchange_rate))
        elif t.transaction_type == "SELL":
            flows.append((t.transaction_date, (t.quantity * t.price - t.fee) * t.exchange_rate))
    from database.db import query_df
    from services.currency_service import get_fx_rate
    for d in query_df("SELECT received_date, amount - tax AS net, currency FROM dividends").itertuples():
        flows.append((d.received_date, d.net * (get_fx_rate(d.currency, base) or 1.0)))
    flows.append((pd.Timestamp.today().normalize(), current_value))
    return xirr(flows)
