"""CRUD transaksi, validasi, dan import/export CSV.

Integritas data: setiap perubahan diikuti PUTAR ULANG seluruh riwayat aset itu.
Jika hasilnya tidak valid (mis. jual melebihi kepemilikan), semua perubahan dibatalkan.
"""
import io
from datetime import date

import pandas as pd

from database.db import connection, get_setting, query_df
from utils.calculations import replay_transactions
from utils.validators import TRANSACTION_TYPES

NEEDS_QUANTITY = {"BUY", "SELL", "DEPOSIT", "WITHDRAWAL", "SPLIT"}
CSV_COLUMNS = ["date", "ticker", "type", "quantity", "price", "fee",
               "currency", "exchange_rate", "notes"]


def _number(value, name, default=0.0):
    if value is None or (isinstance(value, float) and pd.isna(value)) or str(value).strip() == "":
        return default
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        raise ValueError(f"{name} harus berupa angka (nilai: {value!r}).")


def _clean(conn, f):
    """Validasi satu transaksi dan kembalikan dict bersih. Melempar ValueError jika salah."""
    kind = str(f.get("transaction_type", "")).strip().upper()
    if kind == "DIVIDEND":
        raise ValueError("Dividen dicatat di halaman Dividend Tracker, bukan di Transactions.")
    if kind not in TRANSACTION_TYPES:
        raise ValueError(f"Jenis transaksi tidak dikenal: {kind!r}.")
    asset = conn.execute("SELECT * FROM assets WHERE id = ?", (f.get("asset_id"),)).fetchone()
    if asset is None:
        raise ValueError("Aset tidak ditemukan.")

    q, p = _number(f.get("quantity"), "quantity"), _number(f.get("price"), "price")
    fee = _number(f.get("fee"), "fee")
    if min(q, p, fee) < 0:
        raise ValueError("quantity, price, dan fee tidak boleh negatif.")
    if kind in NEEDS_QUANTITY and q <= 0:
        raise ValueError(f"{kind} membutuhkan quantity lebih dari 0.")
    if kind == "FEE" and fee <= 0:
        raise ValueError("FEE membutuhkan nilai fee lebih dari 0.")
    if kind in ("DEPOSIT", "WITHDRAWAL") and p == 0 and asset["category"] == "Cash":
        p = 1.0  # saldo cash: harga per unit = 1
    if kind in ("BUY", "SELL") and p <= 0:
        raise ValueError(f"{kind} membutuhkan price lebih dari 0.")

    currency = (str(f.get("currency") or asset["currency"])).strip().upper()
    if currency != asset["currency"]:
        raise ValueError(f"Mata uang transaksi ({currency}) harus sama dengan mata uang aset "
                         f"({asset['currency']}).")
    base = get_setting("base_currency", "IDR")
    fx = _number(f.get("exchange_rate"), "exchange_rate", default=0.0)
    if currency == base:
        fx = 1.0
    elif fx <= 0:
        raise ValueError(f"Kurs {currency}/{base} wajib diisi untuk mata uang selain base.")

    try:
        tx_date = date.fromisoformat(str(f.get("transaction_date"))[:10]).isoformat()
    except ValueError:
        raise ValueError("Tanggal harus berformat YYYY-MM-DD.")
    return {"asset_id": asset["id"], "transaction_type": kind, "quantity": q, "price": p,
            "fee": fee, "currency": currency, "exchange_rate": fx,
            "transaction_date": tx_date, "notes": str(f.get("notes") or "").strip()}


def _history(conn, asset_id):
    rows = conn.execute("SELECT * FROM transactions WHERE asset_id = ? "
                        "ORDER BY transaction_date, id", (asset_id,)).fetchall()
    return [dict(r) for r in rows]


def _check_history(conn, asset_id):
    replay_transactions(_history(conn, asset_id))  # ValueError -> pemanggil membatalkan


COLUMNS = "(asset_id, transaction_type, quantity, price, fee, currency, exchange_rate, " \
          "transaction_date, notes)"


def _insert(conn, c):
    cur = conn.execute(f"INSERT INTO transactions {COLUMNS} VALUES (?,?,?,?,?,?,?,?,?)",
                       (c["asset_id"], c["transaction_type"], c["quantity"], c["price"], c["fee"],
                        c["currency"], c["exchange_rate"], c["transaction_date"], c["notes"]))
    return cur.lastrowid


def add_transaction(**fields):
    with connection() as conn:
        clean = _clean(conn, fields)
        new_id = _insert(conn, clean)
        _check_history(conn, clean["asset_id"])
    return new_id


def update_transaction(tx_id, **fields):
    with connection() as conn:
        old = conn.execute("SELECT asset_id FROM transactions WHERE id = ?", (tx_id,)).fetchone()
        if old is None:
            raise ValueError("Transaksi tidak ditemukan.")
        clean = _clean(conn, {**fields, "asset_id": old["asset_id"]})  # aset tidak boleh diganti
        conn.execute("UPDATE transactions SET transaction_type=?, quantity=?, price=?, fee=?, "
                     "currency=?, exchange_rate=?, transaction_date=?, notes=? WHERE id=?",
                     (clean["transaction_type"], clean["quantity"], clean["price"], clean["fee"],
                      clean["currency"], clean["exchange_rate"], clean["transaction_date"],
                      clean["notes"], tx_id))
        _check_history(conn, clean["asset_id"])


def delete_transaction(tx_id):
    with connection() as conn:
        row = conn.execute("SELECT asset_id FROM transactions WHERE id = ?", (tx_id,)).fetchone()
        if row is None:
            raise ValueError("Transaksi tidak ditemukan.")
        conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
        _check_history(conn, row["asset_id"])


def load_all_transactions():
    return query_df("SELECT * FROM transactions ORDER BY transaction_date, id")


def list_transactions(asset_id=None, kinds=None, date_from=None, date_to=None, search=""):
    sql = ("SELECT t.id, t.transaction_date AS date, a.ticker, a.name, t.transaction_type AS type, "
           "t.quantity, t.price, t.fee, t.currency, t.exchange_rate, t.notes, t.asset_id "
           "FROM transactions t JOIN assets a ON a.id = t.asset_id WHERE 1=1")
    params = []
    if asset_id:
        sql += " AND t.asset_id = ?"; params.append(asset_id)
    if kinds:
        sql += f" AND t.transaction_type IN ({','.join('?' * len(kinds))})"; params += list(kinds)
    if date_from:
        sql += " AND t.transaction_date >= ?"; params.append(str(date_from))
    if date_to:
        sql += " AND t.transaction_date <= ?"; params.append(str(date_to))
    if search:
        sql += " AND (a.ticker LIKE ? OR a.name LIKE ? OR t.notes LIKE ?)"
        params += [f"%{search}%"] * 3
    return query_df(sql + " ORDER BY t.transaction_date DESC, t.id DESC", tuple(params))


def export_csv(df):
    out = df.rename(columns={"transaction_date": "date"})[CSV_COLUMNS]
    return out.to_csv(index=False).encode("utf-8")


def import_csv(file_obj):
    """Import transaksi dari CSV. SEMUA ATAU TIDAK SAMA SEKALI. -> (jumlah, daftar_error)."""
    try:
        frame = pd.read_csv(file_obj, dtype=str).rename(columns=str.lower)
    except Exception as exc:
        return 0, [f"File CSV tidak bisa dibaca: {exc}"]
    missing = {"date", "ticker", "type", "quantity", "price"} - set(frame.columns)
    if missing:
        return 0, [f"Kolom wajib tidak ada: {', '.join(sorted(missing))}"]
    try:
        with connection() as conn:
            cleaned, errors = [], []
            for line, row in enumerate(frame.to_dict("records"), start=2):
                asset = conn.execute("SELECT id FROM assets WHERE ticker = ?",
                                     (str(row.get("ticker", "")).strip().upper(),)).fetchone()
                try:
                    if asset is None:
                        raise ValueError(f"Ticker {row.get('ticker')!r} belum ada di Portfolio.")
                    cleaned.append(_clean(conn, {
                        "asset_id": asset["id"], "transaction_type": row.get("type"),
                        "quantity": row.get("quantity"), "price": row.get("price"),
                        "fee": row.get("fee"), "currency": row.get("currency"),
                        "exchange_rate": row.get("exchange_rate"),
                        "transaction_date": row.get("date"), "notes": row.get("notes")}))
                except ValueError as exc:
                    errors.append(f"Baris {line}: {exc}")
            if errors:
                return 0, errors
            for c in cleaned:
                _insert(conn, c)
            for asset_id in {c["asset_id"] for c in cleaned}:
                _check_history(conn, asset_id)
    except ValueError as exc:
        return 0, [str(exc)]
    return len(cleaned), []
