"""Kurs mata uang. Kurs disimpan di tabel fx_rates, terpisah dari harga aset."""
from database.db import connection
from services.market_data_service import fetch_latest_price, now_str


class MissingRateError(ValueError):
    """Kurs belum tersedia dan harus diisi manual."""


def set_fx_rate(base, quote, rate, source="manual"):
    """Simpan kurs: 1 base = rate quote (contoh: 1 USD = 16000 IDR)."""
    if rate is None or rate <= 0:
        raise ValueError("Kurs harus lebih besar dari 0.")
    with connection() as conn:
        conn.execute("INSERT INTO fx_rates (base, quote, rate, timestamp, source) "
                     "VALUES (?, ?, ?, ?, ?)", (base, quote, float(rate), now_str(), source))


def _latest(conn, base, quote):
    return conn.execute(
        "SELECT rate, timestamp, source FROM fx_rates WHERE base = ? AND quote = ? "
        "ORDER BY timestamp DESC, id DESC LIMIT 1", (base, quote)).fetchone()


def get_fx_info(base, quote):
    """Kurs terbaru dari pasangan langsung atau kebalikannya. None jika tidak ada."""
    if base == quote:
        return {"rate": 1.0, "timestamp": None, "source": "identity"}
    with connection() as conn:
        direct, inverse = _latest(conn, base, quote), _latest(conn, quote, base)
    candidates = []
    if direct:
        candidates.append((direct["timestamp"], direct["rate"], direct["source"]))
    if inverse:
        candidates.append((inverse["timestamp"], 1 / inverse["rate"], inverse["source"]))
    if not candidates:
        return None
    timestamp, rate, source = max(candidates)
    return {"rate": rate, "timestamp": timestamp, "source": source}


def get_fx_rate(base, quote):
    info = get_fx_info(base, quote)
    return info["rate"] if info else None


def convert(amount, base, quote):
    rate = get_fx_rate(base, quote)
    if rate is None:
        raise MissingRateError(f"Kurs {base}/{quote} belum tersedia. Isi manual di Settings.")
    return amount * rate


def fetch_fx_rate_online(base, quote):
    """Ambil kurs dari yfinance (simbol seperti USDIDR=X) dan simpan. -> (rate, error)."""
    rate, error = fetch_latest_price(f"{base}{quote}=X")
    if error:
        return None, error
    set_fx_rate(base, quote, rate, source="yfinance")
    return rate, None
