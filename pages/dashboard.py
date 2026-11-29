"""Dashboard: ringkasan kondisi seluruh portofolio."""
import streamlit as st

from components import charts
from components.metric_cards import render_metric_row
from components.tables import style_table
from components.ui import refresh_prices_button, show_flash
from database.db import get_db_path, get_schema_version, table_counts
from services import analytics_service as an
from services.portfolio_service import get_portfolio_summary, portfolio_history
from utils.formatting import format_currency as money

show_flash()
st.title("Dashboard")
s = get_portfolio_summary()
base, positions = s["base"], s["positions"]
open_ = positions[positions.quantity > 0]

if open_.empty:
    st.info("Belum ada data portofolio. Tambahkan aset di menu Portfolio, lalu catat transaksi "
            "di menu Transactions.")
    with st.expander("Status sistem"):
        st.write(f"Database: {get_db_path()} (schema v{get_schema_version()})")
        st.dataframe(table_counts())
    st.stop()

render_metric_row([
    ("Total Portfolio Value", money(s["total_value"], base)),
    ("Total Invested Capital", money(s["invested"], base)),
    ("Unrealized P/L", money(s["unrealized_pl"], base), f"{s['unrealized_pct']:+.2f}%"),
    ("Realized P/L", money(s["realized_pl"], base)),
    ("Total Return", f"{s['total_return_pct']:.2f}%"),
    ("Cash Balance", money(s["cash"], base)),
])
for warning in s["warnings"]:
    st.warning(warning)
if s["stale_assets"]:
    st.warning("Harga belum diperbarui atau hanya estimasi: " + ", ".join(s["stale_assets"]))
last_update = open_.price_time.dropna().max()
left, right = st.columns([3, 1])
left.caption(f"Harga terakhir diperbarui: {last_update if last_update else 'belum pernah'} "
             "(data pasar bisa tertunda dan tidak dijamin akurat)")
with right:
    refresh_prices_button("dash_refresh")

# A. Portfolio Growth
history = portfolio_history()
period = st.radio("Periode", ["1M", "3M", "6M", "YTD", "1Y", "ALL"], index=5, horizontal=True)
view = an.filter_period(history, period)
if len(view) > 1:
    st.plotly_chart(charts.growth_chart(view))
    twr = an.period_returns(view)["total"] * 100
    st.caption(f"Performa investasi periode {period} (time-weighted, tanpa cash): {twr:+.2f}%")
else:
    st.info("Data belum cukup untuk grafik pada periode ini.")

# B. Asset Allocation dan C. Portfolio Performance
col_a, col_b = st.columns([1, 2])
with col_a:
    alloc = an.allocation(positions, "category")
    st.plotly_chart(charts.donut(alloc.group, alloc.market_value, "Asset Allocation"))
with col_b:
    st.subheader("Portfolio Performance")
    perf = open_.sort_values("unrealized_pct", ascending=False)[
        ["ticker", "market_value", "allocation_pct", "unrealized_pct", "unrealized_pl"]]
    perf.columns = ["Asset", "Market Value", "Allocation", "Return", "P/L"]
    st.dataframe(style_table(perf, money=["Market Value", "P/L"], percent=["Allocation"],
                             signed_percent=["Return"], color=["Return", "P/L"], base=base))

# D. Portfolio Summary
best, worst = an.best_worst(positions)
conc = an.concentration(positions)
st.subheader("Portfolio Summary")
c1, c2, c3 = st.columns(3)
c1.metric("Jumlah aset", len(open_))
c1.metric("Jumlah transaksi", table_counts()["transactions"])
c2.metric("Return tertinggi", f"{best.ticker} {best.unrealized_pct:+.1f}%" if best is not None else "-")
c2.metric("Return terendah", f"{worst.ticker} {worst.unrealized_pct:+.1f}%" if worst is not None else "-")
c3.metric("Persentase cash", f"{s['cash'] / s['total_value'] * 100:.1f}%" if s["total_value"] else "-")
c3.metric("Konsentrasi terbesar", f"{conc['largest']} {conc['top1']:.1f}%")
