"""Analytics: alokasi, performa, kontribusi, dan konsentrasi."""
import streamlit as st

from components import charts
from components.tables import style_table
from components.ui import show_flash
from services import analytics_service as an
from services.portfolio_service import get_portfolio_summary, portfolio_history
from utils.formatting import format_currency as money

show_flash()
st.title("Analytics")
s = get_portfolio_summary()
base, positions = s["base"], s["positions"]
if (positions.quantity > 0).sum() == 0:
    st.info("Belum ada posisi untuk dianalisis.")
    st.stop()

tab_alloc, tab_perf, tab_contrib, tab_conc = st.tabs(
    ["Alokasi", "Performa", "Kontribusi", "Konsentrasi"])

with tab_alloc:
    by = st.selectbox("Kelompokkan berdasarkan", list(an.ALLOCATION_KEYS))
    table = an.allocation(positions, an.ALLOCATION_KEYS[by])
    left, right = st.columns([1, 1])
    left.plotly_chart(charts.donut(table.group, table.market_value, f"Alokasi per {by}"))
    table.columns = [by, "Market value", "Porsi"]
    right.dataframe(style_table(table, money=["Market value"], percent=["Porsi"], base=base))
    if by in ("Country", "Sector"):
        st.caption("Isi kolom Negara/Sektor di Portfolio > Kelola aset agar analisis ini lengkap.")

with tab_perf:
    history = portfolio_history()
    returns = an.period_returns(history)
    xirr_value = an.portfolio_xirr(base, s["total_value"] - s["cash"])
    best, worst = an.best_worst(positions)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total return (TWR)", f"{returns['total'] * 100:.2f}%")
    m2.metric("XIRR (tahunan)", f"{xirr_value * 100:.2f}%" if xirr_value is not None else "-")
    m3.metric("Aset terbaik", f"{best.ticker} {best.unrealized_pct:+.1f}%" if best is not None else "-")
    m4.metric("Aset terburuk", f"{worst.ticker} {worst.unrealized_pct:+.1f}%" if worst is not None else "-")
    st.caption("TWR tidak terpengaruh waktu setoran; XIRR memperhitungkan kapan uang masuk/keluar. "
               "Keduanya hanya mencakup investasi non-cash, dan XIRR pada periode pendek bisa "
               "terlihat ekstrem karena dihitung per tahun.")
    for label, key in (("Return bulanan", "monthly"), ("Return tahunan", "yearly")):
        series = returns[key] * 100
        if len(series):
            names = series.index.strftime("%Y-%m" if key == "monthly" else "%Y")
            st.plotly_chart(charts.bar_chart(names, series.values, label + " (%)", signed=True))
    if len(returns["daily"]):
        st.plotly_chart(charts.bar_chart(returns["daily"].tail(60).index.strftime("%d %b"),
                                         returns["daily"].tail(60).values * 100,
                                         "Return harian, 60 hari terakhir (%)", signed=True))

with tab_contrib:
    table = an.contribution_table(positions, base)
    if table.empty:
        st.info("Belum ada aset non-cash.")
    else:
        st.plotly_chart(charts.bar_chart(table.ticker, table.total_pl, f"Total P/L per aset ({base})",
                                         signed=True))
        table.columns = ["Asset", "Name", "Unrealized", "Realized", "Dividends", "Total P/L",
                         "Contribution"]
        st.dataframe(style_table(table, money=["Unrealized", "Realized", "Dividends", "Total P/L"],
                                 signed_percent=["Contribution"],
                                 color=["Total P/L", "Contribution"], base=base))
        st.caption("Contribution = P/L aset dibagi total biaya semua pembelian; jumlahnya sama "
                   "dengan total return portofolio.")

with tab_conc:
    conc = an.concentration(positions)
    c1, c2, c3 = st.columns(3)
    c1.metric("Aset terbesar", f"{conc['largest']} ({conc['top1']:.1f}%)")
    c2.metric("Top 3 holdings", f"{conc['top3']:.1f}%")
    c3.metric("Top 5 holdings", f"{conc['top5']:.1f}%")
    view = conc["top_holdings"].copy()
    view.columns = ["Asset", "Name", "Allocation"]
    st.dataframe(style_table(view, percent=["Allocation"]))
    d1, d2 = st.columns(2)
    for column, key, label in ((d1, "currency", "mata uang"), (d2, "sector", "sektor")):
        table = an.allocation(positions, key)
        column.plotly_chart(charts.donut(table.group, table.market_value, f"Konsentrasi {label}"))
