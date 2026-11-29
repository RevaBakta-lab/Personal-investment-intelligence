"""Dividend Tracker: catat dividen, lihat riwayat, grafik, dan yield."""
from datetime import date

import pandas as pd
import streamlit as st

from components import charts
from components.metric_cards import render_metric_row
from components.tables import style_table
from components.ui import asset_options, flash, show_flash
from database.db import get_setting
from services.dividend_service import add_dividend, delete_dividend, dividend_summary
from services.portfolio_service import list_assets
from utils.formatting import format_currency as money

show_flash()
st.title("Dividend Tracker")
base = get_setting("base_currency", "IDR")
assets = list_assets()
options = asset_options(assets, include_cash=False)

with st.expander("Catat dividen", expanded=not dividend_summary(base)["total"]):
    if not options:
        st.info("Tambahkan aset dulu di menu Portfolio.")
    else:
        with st.form("add_dividend", clear_on_submit=True):
            a1, a2, a3, a4 = st.columns(4)
            chosen = a1.selectbox("Aset", list(options))
            received = a2.date_input("Tanggal diterima", value=date.today())
            amount = a3.number_input("Jumlah (sebelum pajak)", min_value=0.0, value=0.0, format="%.4f")
            tax = a4.number_input("Pajak", min_value=0.0, value=0.0, format="%.4f")
            st.caption("Jumlah dan pajak memakai mata uang aset.")
            if st.form_submit_button("Simpan dividen"):
                asset = assets[assets.id == options[chosen]].iloc[0]
                try:
                    add_dividend(int(asset["id"]), amount, tax, asset["currency"], received.isoformat())
                    flash("Dividen tersimpan.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

summary = dividend_summary(base)
if summary["history"].empty:
    st.info("Belum ada dividen yang dicatat.")
    st.stop()

render_metric_row([("Total dividen bersih", money(summary["total"], base)),
                   ("Jumlah penerimaan", len(summary["history"]))])
st.caption("Nilai dikonversi ke base currency dengan kurs terbaru (kurs saat dividen diterima "
           "tidak disimpan).")
c1, c2 = st.columns(2)
c1.plotly_chart(charts.bar_chart(summary["monthly"].index, summary["monthly"].values, "Dividen per bulan"))
c2.plotly_chart(charts.bar_chart(summary["yearly"].index.astype(str), summary["yearly"].values,
                                 "Dividen per tahun"))

st.subheader("Dividend yield per aset")
st.caption("Yield = dividen bersih 12 bulan terakhir dibagi biaya perolehan (on cost) atau nilai "
           "pasar saat ini (on market), hanya untuk posisi yang masih dipegang.")
table = summary["per_asset"]
if table.empty:
    st.info("Belum ada dividen untuk aset yang masih dipegang.")
else:
    table = table.copy()
    table.columns = ["Asset", "Name", "Total dividen", "12 bulan terakhir", "Yield on cost",
                     "Yield on market"]
    st.dataframe(style_table(table, money=["Total dividen", "12 bulan terakhir"],
                             percent=["Yield on cost", "Yield on market"], base=base))

st.subheader("Riwayat")
history = summary["history"].drop(columns=["asset_id", "net_base"])
st.dataframe(style_table(history, number=["amount", "tax", "net"]))
div_id = st.selectbox("Pilih dividen untuk dihapus", history.id.tolist())
confirm = st.checkbox("Saya yakin ingin menghapus dividen ini", key="del_div_ok")
if st.button("Hapus dividen") and confirm:
    delete_dividend(int(div_id))
    flash("Dividen dihapus.")
    st.rerun()
