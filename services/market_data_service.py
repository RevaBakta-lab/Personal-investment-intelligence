"""Harga pasar: ambil dari yfinance, simpan di price_history, dan sediakan fallback manual.

Aturan penting: kegagalan API TIDAK boleh membuat aplikasi crash. Semua fungsi fetch
mengembalikan (hasil, pesan_error).
"""
import json
from datetime import datetime

import pandas as pd

from database.db import connection, get_setting, set_setting

DEFAULT_REFRESH = {"auto_refresh": False, "interval_minutes": 60, "stale_after_hours": 72}


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_refresh_settings():
    try:
        stored = json.loads(get_setting("data_refresh_settings", "{}"))
    except ValueError:
        stored = {}
    return {**DEFAULT_REFRESH, **stored}


def set_refresh_settings(settings):
    set_setting("data_refresh_settings", json.dumps({**DEFAULT_REFRESH, **settings}))


def yahoo_symbol(ticker, category):
    """BBRI (Indonesian stocks) -> BBRI.JK, BTC (Cryptocurrency) -> BTC-USD."""
    ticker = ticker.strip().upper()
    if category == "Indonesian stocks" and "." not in ticker:
        return ticker + ".JK"
    if category == "Cryptocurrency" and "-" not in ticker:
        return ticker + "-USD"
    return ticker


def is_stale(timestamp, hours=None):
    """True jika harga lebih tua dari batas (default 72 jam, aman untuk akhir pekan)."""
    hours = hours or get_refresh_settings()["stale_after_hours"]
    try:
        age = datetime.now() - datetime.fromisoformat(timestamp)
    except (TypeError, ValueError):
        return True
    return age.total_seconds() > hours * 3600


# ---------- mengambil dari internet ----------
def _load_yfinance():
    try:
        import yfinance as yf
        return yf, None
    except ImportError:
        return None, "yfinance belum terpasang (jalankan: pip install yfinance)"


def fetch_latest_price(symbol):
    yf, error = _load_yfinance()
    if error:
        return None, error
    try:
        closes = yf.Ticker(symbol).history(period="5d")["Close"].dropna()
        if closes.empty:
            return None, f"Tidak ada data harga untuk {symbol}"
        return float(closes.iloc[-1]), None
    except Exception as exc:  # jaringan putus, ticker salah, dll.
        return None, f"Gagal mengambil {symbol}: {exc}"


def fetch_history(symbol, period="2y"):
    """Harga penutupan harian sebagai Series (index tanggal tanpa zona waktu)."""
    yf, error = _load_yfinance()
    if error:
        return None, error
    try:
        closes = yf.Ticker(symbol).history(period=period)["Close"].dropna()
        if closes.empty:
            return None, f"Tidak ada data historis untuk {symbol}"
        closes.index = pd.DatetimeIndex(closes.index).tz_localize(None).normalize()
        return closes.astype(float), None
    except Exception as exc:
        return None, f"Gagal mengambil histori {symbol}: {exc}"


# ---------- database ----------
def save_price(asset_id, price, currency, source="manual", timestamp=None):
    with connection() as conn:
        conn.execute(
            "INSERT INTO price_history (asset_id, price, currency, timestamp, source) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(asset_id, timestamp, source) "
            "DO UPDATE SET price = excluded.price",
            (asset_id, float(price), currency, timestamp or now_str(), source))


def save_history(asset_id, series, currency, source="yfinance"):
    rows = [(asset_id, float(v), currency, d.strftime("%Y-%m-%d"), source)
            for d, v in series.items()]
    with connection() as conn:
        conn.executemany(
            "INSERT INTO price_history (asset_id, price, currency, timestamp, source) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(asset_id, timestamp, source) "
            "DO UPDATE SET price = excluded.price", rows)
    return len(rows)


def get_latest_price(asset_id):
    with connection() as conn:
        row = conn.execute(
            "SELECT price, currency, timestamp, source FROM price_history "
            "WHERE asset_id = ? ORDER BY timestamp DESC, id DESC LIMIT 1", (asset_id,)).fetchone()
    return dict(row) if row else None


def get_price_series(asset_id):
    """Seluruh harga tersimpan sebagai Series harian (satu nilai terakhir per hari)."""
    with connection() as conn:
        rows = conn.execute(
            "SELECT price, timestamp FROM price_history WHERE asset_id = ? "
            "ORDER BY timestamp, id", (asset_id,)).fetchall()
    if not rows:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    series = pd.Series([r["price"] for r in rows],
                       index=pd.to_datetime([r["timestamp"] for r in rows], format="ISO8601").normalize())
    return series[~series.index.duplicated(keep="last")]


def _non_cash_assets():
    with connection() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM assets WHERE category != 'Cash' ORDER BY ticker")]


def refresh_asset(asset):
    """Ambil harga terbaru satu aset. Mengembalikan (berhasil, pesan)."""
    price, error = fetch_latest_price(yahoo_symbol(asset["ticker"], asset["category"]))
    if error:
        return False, error
    save_price(asset["id"], price, asset["currency"], source="yfinance")
    return True, f"{price:,.4f} {asset['currency']}"


def refresh_all_prices():
    """Perbarui semua aset non-cash. Satu kegagalan tidak menghentikan yang lain."""
    results = []
    for asset in _non_cash_assets():
        ok, message = refresh_asset(asset)
        results.append({"ticker": asset["ticker"], "ok": ok, "message": message})
    return results


def refresh_history(asset, period="2y"):
    series, error = fetch_history(yahoo_symbol(asset["ticker"], asset["category"]), period)
    if error:
        return False, error
    return True, f"{save_history(asset['id'], series, asset['currency'])} hari tersimpan"
