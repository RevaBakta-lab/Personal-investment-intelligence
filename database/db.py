"""Koneksi SQLite, pembuatan database, dan migrasi sederhana.

Versi schema disimpan di database lewat PRAGMA user_version:
  0  = database baru (belum ada tabel)
  1  = schema.sql sudah diterapkan
  N  = migrations/00N_*.sql terakhir yang sudah diterapkan
"""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

try:  # python-dotenv bersifat opsional
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BASE_DIR = Path(__file__).resolve().parent.parent
SCHEMA_PATH = Path(__file__).parent / "schema.sql"
MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def get_db_path():
    """Lokasi file database. Bisa diganti lewat environment variable DB_PATH."""
    path = Path(os.environ.get("DB_PATH", BASE_DIR / "data" / "investment.db"))
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def connection(db_path=None):
    """Buka koneksi, commit jika sukses, rollback jika error, lalu tutup."""
    conn = sqlite3.connect(db_path or get_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite mematikannya secara default
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _list_migrations(directory):
    """Cari file bernama NNN_nama.sql dan urutkan berdasarkan nomor."""
    found = []
    for file in Path(directory).glob("*.sql"):
        prefix = file.name.split("_")[0]
        if prefix.isdigit():
            found.append((int(prefix), file))
    return sorted(found)


def init_db(db_path=None, schema_path=SCHEMA_PATH, migrations_dir=MIGRATIONS_DIR):
    """Buat database jika belum ada, lalu terapkan migrasi baru. Aman dipanggil berulang.

    Mengembalikan versi schema saat ini.
    """
    with connection(db_path) as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            conn.executescript(Path(schema_path).read_text(encoding="utf-8"))
            conn.execute("PRAGMA user_version = 1")
            version = 1
        for number, file in _list_migrations(migrations_dir):
            if number > version:
                conn.executescript(file.read_text(encoding="utf-8"))
                conn.execute(f"PRAGMA user_version = {number}")
                version = number
        return version


def get_schema_version(db_path=None):
    with connection(db_path) as conn:
        return conn.execute("PRAGMA user_version").fetchone()[0]


def get_setting(key, default=None, db_path=None):
    with connection(db_path) as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key, value, db_path=None):
    with connection(db_path) as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )


def table_counts(db_path=None):
    """Jumlah baris tiap tabel, dipakai untuk cek kesehatan database."""
    with connection(db_path) as conn:
        names = [r["name"] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
            "ORDER BY name")]
        return {n: conn.execute(f"SELECT COUNT(*) FROM {n}").fetchone()[0] for n in names}


def query_df(sql, params=()):
    """Jalankan SELECT dan kembalikan hasilnya sebagai pandas DataFrame."""
    import pandas as pd

    with connection() as conn:
        return pd.read_sql_query(sql, conn, params=params)
