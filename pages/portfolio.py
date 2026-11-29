"""Portfolio: kelola aset, lihat posisi, harga manual, dan data historis."""
import streamlit as st

from components.tables import positions_view, style_table
from components.ui import (asset_options, fetch_history_button, flash, refresh_prices_button,
                           show_flash)
from database.db import get_setting
from services.market_data_service import get_latest_price, save_price
from services.portfolio_service import (add_asset, delete_asset, get_positions, list_assets,
                                        update_asset)
from utils.validators import ASSET_CATEGORIES, SUPPORTED_CURRENCIES

show_flash()
st.title("Portfolio")
base = get_setting("base_currency", "IDR")
tab_pos, tab_assets, tab_price = st.tabs(["Posisi", "Kelola aset", "Harga & histori"])

with tab_pos:
    positions, warnings = get_positions(base)
    for warning in warnings:
        st.warning(warning)
    refresh_prices_button("pf_refresh")
    if (positions.quantity > 0).any():
        st.dataframe(positions_view(positions, base))
        st.caption("Avg cost dan Price memakai mata uang aset; Market value dan P/L memakai "
                   f"{base}. Status harga: OK = baru, Stale = lama, Estimasi = dari harga transaksi.")
        st.download_button("Export portfolio (CSV)", positions.to_csv(index=False).encode("utf-8"),
                           "portfolio.csv", "text/csv")
    else:
        st.info("Belum ada posisi. Tambah aset di tab Kelola aset, lalu catat transaksi BUY.")
    closed = positions[positions.quantity == 0]
    if not closed.empty:
        with st.expander("Posisi yang sudah ditutup"):
            view = closed[["ticker", "name", "realized_pl"]]
            view.columns = ["Asset", "Name", "Realized P/L"]
            st.dataframe(style_table(view, money=["Realized P/L"], color=["Realized P/L"], base=base))

with tab_assets:
    with st.form("add_asset", clear_on_submit=True):
        st.subheader("Tambah aset")
        c1, c2, c3 = st.columns(3)
        ticker = c1.text_input("Ticker", help="Contoh: BBRI, VTI, QQQ, BTC")
        name = c2.text_input("Nama aset")
        category = c3.selectbox("Kategori", ASSET_CATEGORIES)
        c4, c5, c6, c7 = st.columns(4)
        currency = c4.selectbox("Mata uang aset", SUPPORTED_CURRENCIES)
        market = c5.text_input("Market", help="Contoh: IDX, NASDAQ, CRYPTO")
        country = c6.text_input("Negara")
        sector = c7.text_input("Sektor")
        if st.form_submit_button("Tambah aset"):
            try:
                add_asset(ticker, name, category, currency, market, country, sector)
                flash(f"Aset {ticker.upper()} ditambahkan.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

    assets = list_assets()
    if assets.empty:
        st.info("Belum ada aset.")
    else:
        st.dataframe(assets[["ticker", "name", "category", "market", "currency", "country",
                             "sector"]])
        options = asset_options(assets)
        chosen = st.selectbox("Pilih aset untuk diubah/dihapus", list(options))
        row = assets[assets.id == options[chosen]].iloc[0]
        with st.form("edit_asset"):
            e1, e2 = st.columns(2)
            new_name = e1.text_input("Nama", value=row["name"], key=f"ea_name_{row['id']}")
            new_cat = e2.selectbox("Kategori", ASSET_CATEGORIES,
                                   index=ASSET_CATEGORIES.index(row["category"]),
                                   key=f"ea_cat_{row['id']}")
            e3, e4, e5 = st.columns(3)
            new_market = e3.text_input("Market", value=row["market"], key=f"ea_market_{row['id']}")
            new_country = e4.text_input("Negara", value=row["country"], key=f"ea_country_{row['id']}")
            new_sector = e5.text_input("Sektor", value=row["sector"], key=f"ea_sector_{row['id']}")
            if st.form_submit_button("Simpan perubahan"):
                update_asset(int(row["id"]), new_name, new_cat, new_market, new_country, new_sector)
                flash("Perubahan disimpan.")
                st.rerun()
        confirm = st.checkbox(f"Saya yakin ingin menghapus {row['ticker']}", key="del_asset_ok")
        if st.button("Hapus aset") and confirm:
            try:
                delete_asset(int(row["id"]))
                flash(f"{row['ticker']} dihapus.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

with tab_price:
    st.subheader("Harga manual")
    st.caption("Dipakai jika pengambilan data otomatis gagal atau untuk aset yang tidak ada di "
               "Yahoo Finance (reksa dana, dll.). Harga dalam mata uang aset.")
    assets = list_assets()
    options = asset_options(assets, include_cash=False)
    if options:
        with st.form("manual_price"):
            chosen = st.selectbox("Aset", list(options))
            price = st.number_input("Harga per unit", min_value=0.0, value=0.0, format="%.4f")
            if st.form_submit_button("Simpan harga"):
                asset = assets[assets.id == options[chosen]].iloc[0]
                if price <= 0:
                    st.error("Harga harus lebih dari 0.")
                else:
                    save_price(int(asset["id"]), price, asset["currency"], source="manual")
                    flash(f"Harga {asset['ticker']} disimpan.")
                    st.rerun()
        rows = []
        for asset in assets[assets.category != "Cash"].itertuples():
            latest = get_latest_price(int(asset.id))
            rows.append({"Asset": asset.ticker, "Price": latest["price"] if latest else None,
                         "Cur": asset.currency, "Updated": latest["timestamp"] if latest else "-",
                         "Source": latest["source"] if latest else "-"})
        st.dataframe(rows)
    else:
        st.info("Belum ada aset non-cash.")
    st.subheader("Data historis")
    st.caption("Dibutuhkan untuk grafik pertumbuhan yang akurat dan halaman Risk Analysis.")
    fetch_history_button("pf_history")
