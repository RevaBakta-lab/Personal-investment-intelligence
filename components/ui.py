"""Bantuan UI yang dipakai banyak halaman."""
import streamlit as st

from services.market_data_service import refresh_all_prices, refresh_history
from services.portfolio_service import list_assets


def flash(message, kind="success"):
    """Simpan pesan agar tetap tampil setelah st.rerun(). kind: success/info/warning/error."""
    st.session_state["_flash"] = (kind, message)


def show_flash():
    item = st.session_state.pop("_flash", None)
    if item:
        getattr(st, item[0])(item[1])


def asset_options(assets, include_cash=True):
    """{label: asset_id} untuk selectbox."""
    return {f"{r.ticker} - {r.name}": int(r.id) for r in assets.itertuples()
            if include_cash or r.category != "Cash"}


def refresh_prices_button(key):
    if st.button("Refresh market data", key=key):
        with st.spinner("Mengambil harga terbaru..."):
            results = refresh_all_prices()
        failed = [f"{r['ticker']} ({r['message']})" for r in results if not r["ok"]]
        if not results:
            flash("Belum ada aset non-cash untuk diperbarui.", "info")
        elif failed:
            flash(f"{len(results) - len(failed)} harga diperbarui. Gagal: " + "; ".join(failed)
                  + ". Kamu bisa mengisi harga manual di halaman Portfolio.", "warning")
        else:
            flash(f"{len(results)} harga berhasil diperbarui.")
        st.rerun()


def fetch_history_button(key):
    if st.button("Ambil data historis (2 tahun)", key=key):
        notes, assets = [], list_assets().to_dict("records")
        with st.spinner("Mengambil data historis..."):
            for asset in assets:
                if asset["category"] != "Cash":
                    ok, message = refresh_history(asset)
                    notes.append(f"{asset['ticker']}: {message}" if not ok else "")
        problems = [n for n in notes if n]
        flash("Data historis selesai diambil." if not problems else
              "Sebagian gagal: " + "; ".join(problems), "warning" if problems else "success")
        st.rerun()
