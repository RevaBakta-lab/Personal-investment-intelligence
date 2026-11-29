"""Investment Simulator: DCA, Monte Carlo, dan kalkulator dana pensiun.

Semua hasil adalah SIMULASI berdasarkan asumsi yang kamu isi, bukan jaminan hasil investasi.
"""
import pandas as pd
import streamlit as st

from components import charts
from components.tables import style_table
from components.ui import show_flash
from database.db import get_setting
from services import simulator_service as sim
from utils.formatting import format_currency as money

show_flash()
st.title("Investment Simulator")
st.caption("Hasil simulasi bukan jaminan atau prediksi. Hasil sangat bergantung pada asumsi "
           "return dan volatilitas yang kamu masukkan.")
base = get_setting("base_currency", "IDR")
tab_dca, tab_mc, tab_ret = st.tabs(["DCA", "Monte Carlo", "Pensiun"])

with tab_dca:
    c1, c2, c3, c4 = st.columns(4)
    initial = c1.number_input("Investasi awal", min_value=0.0, value=0.0, step=1_000_000.0, key="d_init")
    monthly = c2.number_input("Setoran bulanan", min_value=0.0, value=800_000.0, step=100_000.0, key="d_m")
    years = c3.number_input("Durasi (tahun)", min_value=1, max_value=60, value=20, key="d_y")
    increase = c4.number_input("Kenaikan setoran per tahun (%)", 0.0, 50.0, 0.0, 1.0, key="d_inc") / 100
    st.markdown("**Asumsi return tahunan per skenario (%)**")
    r1, r2, r3 = st.columns(3)
    assumptions = {"Conservative": r1.number_input("Conservative", -10.0, 50.0, 5.0, 0.5, key="r1"),
                   "Moderate": r2.number_input("Moderate", -10.0, 50.0, 8.0, 0.5, key="r2"),
                   "Optimistic": r3.number_input("Optimistic", -10.0, 50.0, 12.0, 0.5, key="r3")}
    results = {name: sim.dca_projection(initial, monthly, pct / 100, years, increase)
               for name, pct in assumptions.items()}
    summary = [{"Skenario": name, "Return/tahun": f"{assumptions[name]:.1f}%",
                "Total kontribusi": df.contributed.iloc[-1], "Estimasi nilai": df.value.iloc[-1],
                "Estimasi profit": df.profit.iloc[-1]} for name, df in results.items()]
    st.dataframe(style_table(pd.DataFrame(summary), money=["Total kontribusi", "Estimasi nilai",
                                                           "Estimasi profit"], base=base))
    pick = st.radio("Tampilkan grafik skenario", list(results), index=1, horizontal=True)
    chart = results[pick].set_index("month")
    chart.index = chart.index / 12
    chart = chart.rename(columns={"contributed": "Modal disetor", "value": "Nilai investasi"})
    st.plotly_chart(charts.line_chart(chart[["Modal disetor", "Nilai investasi"]],
                                      f"Pertumbuhan ({pick}) - sumbu X: tahun"))
    with st.expander("Hitung return gabungan dari alokasi aset"):
        st.caption("Isi bobot dan asumsi return tiap kelas; hasilnya bisa dipakai sebagai asumsi di atas.")
        total_weight, blended = 0.0, 0.0
        for label, w_default, r_default in (("Saham", 60, 10.0), ("Obligasi", 25, 6.0),
                                            ("Emas", 10, 5.0), ("Cash", 5, 3.0)):
            w_col, r_col = st.columns(2)
            weight = w_col.number_input(f"Bobot {label} (%)", 0.0, 100.0, float(w_default), key=f"w_{label}")
            ret = r_col.number_input(f"Return {label} (%/tahun)", -20.0, 50.0, r_default, key=f"rr_{label}")
            total_weight += weight
            blended += weight * ret
        if total_weight:
            st.write(f"Return gabungan: **{blended / total_weight:.2f}% per tahun** "
                     f"(total bobot {total_weight:.0f}%{'' if abs(total_weight - 100) < 0.01 else ', idealnya 100%'})")

with tab_mc:
    m1, m2, m3 = st.columns(3)
    mc_initial = m1.number_input("Portofolio awal", min_value=0.0, value=0.0, step=1_000_000.0, key="m_init")
    mc_monthly = m2.number_input("Setoran bulanan", min_value=0.0, value=800_000.0, step=100_000.0, key="m_m")
    mc_years = m3.number_input("Durasi (tahun)", min_value=1, max_value=60, value=20, key="m_y")
    n1, n2, n3 = st.columns(3)
    mc_return = n1.number_input("Ekspektasi return per tahun (%)", -10.0, 50.0, 8.0, 0.5, key="m_r") / 100
    mc_vol = n2.number_input("Volatilitas per tahun (%)", 0.0, 100.0, 15.0, 0.5, key="m_v") / 100
    n_sim = n3.selectbox("Jumlah simulasi", [1000, 5000, 10000], index=1)
    t1, t2 = st.columns(2)
    target = t1.number_input("Target nilai portofolio", min_value=0.0, value=500_000_000.0,
                             step=10_000_000.0, key="m_t")
    seed = t2.number_input("Random seed", min_value=0, value=42, step=1,
                           help="Seed yang sama menghasilkan hasil yang sama persis.")
    mc = sim.monte_carlo(mc_initial, mc_monthly, mc_return, mc_vol, int(mc_years), int(n_sim),
                         target or None, int(seed))
    cols = st.columns(5)
    for column, p in zip(cols, (10, 25, 50, 75, 90)):
        column.metric(f"Persentil ke-{p}" if p != 50 else "Median", money(mc["percentiles"][p], base))
    if mc["probability"] is not None:
        st.metric(f"Probabilitas mencapai {money(target, base)}", f"{mc['probability'] * 100:.1f}%")
    st.plotly_chart(charts.fan_chart(mc["bands"]))
    st.plotly_chart(charts.histogram(mc["final"], "Distribusi nilai akhir", target or None))
    st.caption("Model: pergerakan acak lognormal bulanan dengan return dan volatilitas konstan. "
               "Pasar nyata bisa jauh berbeda (krisis, inflasi, perubahan regulasi).")

with tab_ret:
    p1, p2, p3 = st.columns(3)
    age = p1.number_input("Usia sekarang", 15, 80, 21)
    retire_age = p2.number_input("Usia pensiun", 30, 90, 55)
    expense = p3.number_input("Pengeluaran bulanan saat ini", min_value=0.0, value=5_000_000.0,
                              step=500_000.0)
    q1, q2, q3, q4 = st.columns(4)
    inflation = q1.number_input("Inflasi per tahun (%)", 0.0, 20.0, 4.0, 0.5) / 100
    ret_return = q2.number_input("Return investasi (%)", 0.0, 30.0, 8.0, 0.5, key="rt_r") / 100
    withdrawal = q3.number_input("Tingkat penarikan (%)", 1.0, 10.0, 4.0, 0.5) / 100
    saved = q4.number_input("Tabungan/investasi saat ini", min_value=0.0, value=0.0, step=1_000_000.0)
    if retire_age <= age:
        st.error("Usia pensiun harus lebih besar dari usia sekarang.")
    else:
        horizon = retire_age - age
        goal = sim.retirement_target(expense, inflation, horizon, withdrawal)
        need = sim.required_monthly(goal, saved, ret_return, horizon * 12)
        k1, k2 = st.columns(2)
        k1.metric("Dana pensiun yang dibutuhkan", money(goal, base))
        k2.metric("Setoran bulanan yang dibutuhkan", money(need, base))
        st.caption(f"Dalam {horizon} tahun, pengeluaran {money(expense, base)}/bulan menjadi "
                   f"{money(expense * (1 + inflation) ** horizon, base)}/bulan. Aturan penarikan "
                   f"{withdrawal * 100:.1f}% per tahun adalah patokan kasar, bukan jaminan.")
