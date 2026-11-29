"""Transactions: tambah, edit, hapus, cari, filter, import/export CSV."""
from datetime import date

import streamlit as st

from components.tables import style_table
from components.ui import asset_options, flash, show_flash
from database.db import get_setting
from services.currency_service import get_fx_rate
from services.portfolio_service import list_assets
from services.transaction_service import (CSV_COLUMNS, add_transaction, delete_transaction,
                                          export_csv, import_csv, list_transactions,
                                          update_transaction)
from utils.validators import TRANSACTION_TYPES

TYPES = [t for t in TRANSACTION_TYPES if t != "DIVIDEND"]   # dividen: halaman Dividend Tracker
HINT = ("BUY/SELL: isi quantity dan price. DEPOSIT/WITHDRAWAL: untuk aset Cash. "
        "SPLIT: quantity = rasio (2 berarti 1 lembar menjadi 2). FEE: isi kolom fee saja. "
        "Dividen dicatat di Dividend Tracker.")

show_flash()
st.title("Transactions")
base = get_setting("base_currency", "IDR")
assets = list_assets()
options = asset_options(assets)
tab_list, tab_add, tab_import = st.tabs(["Daftar", "Tambah", "Import CSV"])

with tab_list:
    f1, f2, f3 = st.columns(3)
    asset_choice = f1.selectbox("Aset", ["Semua"] + list(options))
    kinds = f2.multiselect("Jenis transaksi", TRANSACTION_TYPES)
    search = f3.text_input("Cari (ticker, nama, catatan)")
    d1, d2 = st.columns(2)
    date_from = d1.date_input("Dari tanggal", value=None)
    date_to = d2.date_input("Sampai tanggal", value=None)
    df = list_transactions(options.get(asset_choice), kinds, date_from, date_to, search)

    if df.empty:
        st.info("Tidak ada transaksi yang cocok.")
    else:
        st.dataframe(style_table(df.drop(columns=["asset_id"]),
                                 number=["quantity", "price", "fee", "exchange_rate"]))
        st.download_button("Export transaksi (CSV)", export_csv(df), "transactions.csv", "text/csv")

        st.subheader("Edit / hapus transaksi")
        tx_id = st.selectbox("Pilih transaksi", df.id.tolist(), format_func=lambda i: (
            f"#{i} - {df[df.id == i].iloc[0]['date']} {df[df.id == i].iloc[0]['ticker']} "
            f"{df[df.id == i].iloc[0]['type']}"))
        row = df[df.id == tx_id].iloc[0]
        with st.form("edit_tx"):
            e1, e2, e3 = st.columns(3)
            kind = e1.selectbox("Jenis", TYPES, index=TYPES.index(row["type"]) if row["type"] in TYPES else 0,
                               key=f"e_kind_{tx_id}")
            tx_date = e2.date_input("Tanggal", value=date.fromisoformat(row["date"]), key=f"e_date_{tx_id}")
            notes = e3.text_input("Catatan", value=row["notes"], key=f"e_notes_{tx_id}")
            e4, e5, e6, e7 = st.columns(4)
            qty = e4.number_input("Quantity", min_value=0.0, value=float(row["quantity"]), format="%.8f",
                                  key=f"e_qty_{tx_id}")
            price = e5.number_input("Price", min_value=0.0, value=float(row["price"]), format="%.4f",
                                    key=f"e_price_{tx_id}")
            fee = e6.number_input("Fee", min_value=0.0, value=float(row["fee"]), format="%.4f",
                                  key=f"e_fee_{tx_id}")
            rate = e7.number_input("Kurs ke " + base, min_value=0.0,
                                   value=float(row["exchange_rate"]), format="%.4f", key=f"e_rate_{tx_id}")
            if st.form_submit_button("Simpan perubahan"):
                try:
                    update_transaction(int(tx_id), transaction_type=kind, quantity=qty, price=price,
                                       fee=fee, currency=row["currency"], exchange_rate=rate,
                                       transaction_date=tx_date.isoformat(), notes=notes)
                    flash("Transaksi diperbarui. Perhitungan portofolio ikut diperbarui.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
        confirm = st.checkbox("Saya yakin ingin menghapus transaksi ini", key="del_tx_ok")
        if st.button("Hapus transaksi") and confirm:
            try:
                delete_transaction(int(tx_id))
                flash("Transaksi dihapus.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

with tab_add:
    if not options:
        st.info("Tambahkan aset dulu di menu Portfolio.")
    else:
        st.caption(HINT)
        with st.form("add_tx", clear_on_submit=True):
            a1, a2, a3 = st.columns(3)
            chosen = a1.selectbox("Aset", list(options))
            kind = a2.selectbox("Jenis transaksi", TYPES)
            tx_date = a3.date_input("Tanggal", value=date.today())
            b1, b2, b3, b4 = st.columns(4)
            qty = b1.number_input("Quantity", min_value=0.0, value=0.0, format="%.8f")
            price = b2.number_input("Price per unit", min_value=0.0, value=0.0, format="%.4f")
            fee = b3.number_input("Fee", min_value=0.0, value=0.0, format="%.4f")
            rate = b4.number_input(f"Kurs ke {base}", min_value=0.0, value=0.0, format="%.4f",
                                   help="Kosongkan (0) untuk memakai kurs terbaru. Diabaikan jika "
                                        "mata uang aset sama dengan base currency.")
            notes = st.text_input("Catatan")
            if st.form_submit_button("Simpan transaksi"):
                asset = assets[assets.id == options[chosen]].iloc[0]
                use_rate = rate or get_fx_rate(asset["currency"], base) or 0.0
                try:
                    add_transaction(asset_id=int(asset["id"]), transaction_type=kind, quantity=qty,
                                    price=price, fee=fee, currency=asset["currency"],
                                    exchange_rate=use_rate, transaction_date=tx_date.isoformat(),
                                    notes=notes)
                    flash(f"{kind} {asset['ticker']} tersimpan.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

with tab_import:
    st.caption("Kolom wajib: date, ticker, type, quantity, price. Kolom opsional: fee, currency, "
               "exchange_rate, notes. Ticker harus sudah ada di Portfolio. Jika ada satu baris yang "
               "salah, tidak ada transaksi yang diimpor.")
    st.download_button("Unduh template CSV", ",".join(CSV_COLUMNS) + "\n", "template_transaksi.csv",
                       "text/csv")
    upload = st.file_uploader("File CSV", type="csv")
    if upload is not None and st.button("Import"):
        count, errors = import_csv(upload)
        if errors:
            st.error("Import dibatalkan:")
            for message in errors[:20]:
                st.write(f"- {message}")
        else:
            flash(f"{count} transaksi berhasil diimpor.")
            st.rerun()
