"""Risk Analysis: volatilitas, drawdown, Sharpe, beta, korelasi, dan stress test."""
import streamlit as st

from components import charts
from components.metric_cards import render_metric_row
from components.tables import style_table
from components.ui import fetch_history_button, show_flash
from services import risk_service as rs
from services.market_data_service import fetch_history
from services.portfolio_service import get_portfolio_summary
from utils.formatting import format_currency as money


@st.cache_data(ttl=3600)
def load_benchmark(symbol):
    return fetch_history(symbol, "2y")


show_flash()
st.title("Risk Analysis")
s = get_portfolio_summary()
base, positions = s["base"], s["positions"]
if (positions.quantity > 0).sum() == 0:
    st.info("Belum ada posisi untuk dianalisis.")
    st.stop()

st.subheader("Metrik risiko")
returns, skipped = rs.asset_returns(positions)
if skipped:
    st.warning("Data historis belum cukup (minimal 30 hari) untuk: " + ", ".join(skipped))
    fetch_history_button("risk_history")

if returns.empty:
    st.info("Metrik risiko membutuhkan data historis. Klik tombol di atas untuk mengambilnya.")
else:
    risk_free = st.number_input("Suku bunga bebas risiko per tahun (%)", 0.0, 30.0, 4.0, 0.25) / 100
    port = rs.portfolio_returns(returns, positions)
    m = rs.risk_metrics(port, risk_free)
    render_metric_row([
        ("Annualized volatility", f"{m['volatility'] * 100:.2f}%"),
        ("Maximum drawdown", f"{m['max_drawdown'] * 100:.2f}%"),
        ("Sharpe ratio", f"{m['sharpe']:.2f}" if m["sharpe"] is not None else "-"),
        ("Jumlah observasi", m["observations"]),
    ])
    st.caption(f"Dihitung dari {', '.join(returns.columns)} dengan bobot nilai pasar saat ini, "
               "return harian dalam mata uang asli aset (pengaruh kurs tidak termasuk).")

    st.subheader("Beta terhadap benchmark")
    name = st.selectbox("Benchmark", list(rs.BENCHMARKS))
    prices, error = load_benchmark(rs.BENCHMARKS[name])
    if error:
        st.warning(error)
    else:
        beta = rs.beta_vs_benchmark(port, prices)
        st.metric(f"Beta vs {name}", f"{beta:.2f}" if beta is not None else "-")
        st.caption("Beta dari data masa lalu; tidak menjamin perilaku di masa depan.")

    st.subheader("Correlation matrix")
    if returns.shape[1] >= 2:
        st.plotly_chart(charts.heatmap(returns.corr()))
    else:
        st.info("Butuh minimal 2 aset dengan data historis.")

st.subheader("Stress test")
st.caption("Simulasi nilai portofolio jika turun sekian persen. Ini bukan prediksi.")
table = rs.stress_test(s["total_value"])
st.plotly_chart(charts.bar_chart(table.scenario, -table.loss, f"Potensi kerugian ({base})", signed=True))
table.columns = ["Skenario", "Estimasi nilai", "Kerugian"]
st.dataframe(style_table(table, money=["Estimasi nilai", "Kerugian"], base=base))
st.write(f"Nilai portofolio saat ini: **{money(s['total_value'], base)}**")
