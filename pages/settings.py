"""Settings: base currency, kurs, pengaturan data, backup/restore, dan ekspor."""
import tempfile
from pathlib import Path

import streamlit as st

from components.ui import flash, show_flash
from database.db import get_db_path, get_schema_version, get_setting, set_setting, table_counts
from services.backup_service import backup_database, list_backups, restore_database
from services.currency_service import fetch_fx_rate_online, get_fx_info, set_fx_rate
from services.market_data_service import get_refresh_settings, set_refresh_settings
from services.portfolio_service import get_positions, list_assets
from services.transaction_service import export_csv, list_transactions
from utils.validators import SUPPORTED_CURRENCIES

show_flash()
st.title("Settings")
base = get_setting("base_currency", "IDR")
tab_general, tab_fx, tab_data = st.tabs(["Umum", "Kurs", "Data & backup"])

with tab_general:
    choice = st.selectbox("Base currency", SUPPORTED_CURRENCIES,
                          index=SUPPORTED_CURRENCIES.index(base) if base in SUPPORTED_CURRENCIES else 0)
    if table_counts()["transactions"] and choice != base:
        st.warning("Sudah ada transaksi. Kurs historis pada transaksi tetap mengacu ke base currency "
                   "lama, jadi angka cost dan P/L bisa tidak konsisten. Ubah hanya jika memahami dampaknya.")
    if st.button("Simpan base currency"):
        set_setting("base_currency", choice)
        flash(f"Base currency disimpan: {choice}")
        st.rerun()

    st.subheader("Pembaruan data pasar")
    refresh = get_refresh_settings()
    hours = st.number_input("Harga dianggap stale setelah (jam)", min_value=1, max_value=720,
                            value=int(refresh["stale_after_hours"]))
    if st.button("Simpan pengaturan data"):
        set_refresh_settings({**refresh, "stale_after_hours": int(hours)})
        flash("Pengaturan disimpan.")
        st.rerun()
    st.caption(f"Database: {get_db_path()} (schema v{get_schema_version()})")

with tab_fx:
    st.caption(f"Kurs dipakai untuk mengonversi nilai aset ke {base}. Harga asli aset tidak diubah. "
               "Jika kurs belum diisi, aplikasi memakai kurs dari transaksi terakhir dan memberi peringatan.")
    assets = list_assets()
    needed = sorted(set(assets.currency) - {base}) if not assets.empty else []
    if not needed:
        st.info(f"Belum ada aset dengan mata uang selain {base}.")
    for cur in needed:
        info = get_fx_info(cur, base)
        st.markdown(f"**{cur} / {base}**")
        st.caption(f"Kurs tersimpan: {info['rate']:,.4f} ({info['source']}, {info['timestamp']})"
                   if info else "Belum ada kurs tersimpan.")
        c1, c2, c3 = st.columns([2, 1, 1])
        rate = c1.number_input(f"1 {cur} = ... {base}", min_value=0.0,
                               value=float(info["rate"]) if info else 0.0, format="%.4f", key=f"fx_{cur}")
        if c2.button("Simpan manual", key=f"fxs_{cur}"):
            try:
                set_fx_rate(cur, base, rate)
                flash(f"Kurs {cur}/{base} disimpan.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
        if c3.button("Ambil online", key=f"fxo_{cur}"):
            value, error = fetch_fx_rate_online(cur, base)
            if error:
                st.error(error + " Isi kurs secara manual.")
            else:
                flash(f"Kurs {cur}/{base} diperbarui: {value:,.4f}")
                st.rerun()

with tab_data:
    st.subheader("Backup")
    if st.button("Buat backup sekarang"):
        flash(f"Backup dibuat: {backup_database().name}")
        st.rerun()
    backups = list_backups()
    st.caption(f"{len(backups)} backup tersimpan di folder data/backups." if backups
               else "Belum ada backup.")
    for path in backups[:5]:
        st.write(f"- {path.name}")

    st.subheader("Restore")
    st.warning("Restore mengganti SELURUH data saat ini. Database yang sekarang dibackup otomatis dulu.")
    upload = st.file_uploader("File backup (.db)", type="db")
    confirm = st.checkbox("Saya yakin ingin mengganti data dengan file ini")
    if upload is not None and st.button("Restore") and confirm:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "restore.db"
            path.write_bytes(upload.getvalue())
            try:
                safety = restore_database(path)
                flash(f"Restore berhasil. Data lama disimpan di {safety.name}.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

    st.subheader("Ekspor data")
    positions, _ = get_positions(base)
    st.download_button("Export portfolio (CSV)", positions.to_csv(index=False).encode("utf-8"),
                       "portfolio.csv", "text/csv")
    transactions = list_transactions()
    if not transactions.empty:
        st.download_button("Export semua transaksi (CSV)", export_csv(transactions),
                           "transactions.csv", "text/csv")
