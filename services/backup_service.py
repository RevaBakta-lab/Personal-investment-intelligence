"""Backup, restore, dan ekspor database. Semua data tetap lokal."""
import sqlite3
from datetime import datetime
from pathlib import Path

from database.db import BASE_DIR, get_db_path, init_db

BACKUP_DIR = BASE_DIR / "data" / "backups"
REQUIRED_TABLES = {"assets", "transactions", "settings", "price_history", "dividends"}


def backup_database(directory=None):
    """Salin database yang sedang dipakai ke file baru berstempel waktu."""
    directory = Path(directory or BACKUP_DIR)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"investment_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
    source, dest = sqlite3.connect(get_db_path()), sqlite3.connect(target)
    try:
        source.backup(dest)       # cara resmi SQLite: aman walau database sedang terbuka
    finally:
        source.close(); dest.close()
    return target


def list_backups(directory=None):
    directory = Path(directory or BACKUP_DIR)
    return sorted(directory.glob("investment_*.db"), reverse=True) if directory.exists() else []


def is_valid_backup(path):
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()
    except sqlite3.DatabaseError:
        return False
    return REQUIRED_TABLES.issubset(names)


def restore_database(path, backup_directory=None):
    """Ganti database aktif dengan file backup. Database lama dibackup otomatis dulu."""
    if not is_valid_backup(path):
        raise ValueError("File bukan backup database yang valid.")
    safety_copy = backup_database(backup_directory)
    source, dest = sqlite3.connect(path), sqlite3.connect(get_db_path())
    try:
        source.backup(dest)
    finally:
        source.close(); dest.close()
    init_db()                     # terapkan migrasi jika backup berasal dari versi lama
    return safety_copy
