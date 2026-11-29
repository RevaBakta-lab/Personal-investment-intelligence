"""Financial Goals: target keuangan, progres, dan estimasi pencapaian."""
from datetime import date, timedelta

import streamlit as st

from components.ui import flash, show_flash
from database.db import get_setting
from services.goal_service import (add_goal, delete_goal, goal_progress, list_goals,
                                   update_goal_amount)
from services.portfolio_service import get_portfolio_summary
from utils.formatting import format_currency as money

show_flash()
st.title("Financial Goals")
base = get_setting("base_currency", "IDR")
portfolio_value = get_portfolio_summary(base)["total_value"]

with st.expander("Tambah target", expanded=list_goals().empty):
    with st.form("add_goal", clear_on_submit=True):
        g1, g2 = st.columns(2)
        name = g1.text_input("Nama target", placeholder="Dana darurat, Rp100 juta portfolio, ...")
        target = g2.number_input("Jumlah target", min_value=0.0, value=100_000_000.0, step=1_000_000.0)
        g3, g4, g5, g6 = st.columns(4)
        current = g3.number_input("Jumlah saat ini", min_value=0.0, value=float(round(portfolio_value)),
                                  step=1_000_000.0,
                                  help="Terisi otomatis dengan nilai portofolio; ubah bila target ini terpisah.")
        monthly = g4.number_input("Setoran bulanan", min_value=0.0, value=1_000_000.0, step=100_000.0)
        expected = g5.number_input("Estimasi return per tahun (%)", 0.0, 50.0, 8.0, 0.5) / 100
        deadline = g6.date_input("Tanggal target", value=date.today() + timedelta(days=5 * 365))
        if st.form_submit_button("Simpan target"):
            try:
                add_goal(name, target, deadline.isoformat(), monthly, current, expected)
                flash("Target tersimpan.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

goals = list_goals()
if goals.empty:
    st.info("Belum ada target keuangan.")
for goal in goals.to_dict("records"):
    p = goal_progress(goal)
    st.subheader(goal["name"])
    st.progress(p["progress_pct"] / 100, text=f"{p['progress_pct']:.1f}% dari {money(goal['target_amount'], base)}")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Jumlah saat ini", money(goal["current_amount"], base))
    k2.metric("Sisa", money(p["remaining"], base))
    k3.metric("Estimasi tercapai", p["estimated_date"].strftime("%b %Y") if p["estimated_date"]
              else ("Tercapai" if p["remaining"] == 0 else "> 100 tahun"))
    k4.metric("Setoran dibutuhkan/bulan",
              money(p["required_monthly"], base) if p["required_monthly"] is not None else "-")
    st.caption(f"Dengan setoran {money(goal['monthly_contribution'], base)}/bulan dan return "
               f"{goal['expected_return'] * 100:.1f}%/tahun. Tanggal target: {goal['target_date'] or '-'}. "
               "Ini estimasi, bukan jaminan.")
    b1, b2, b3 = st.columns([1, 1, 2])
    if b1.button("Isi dari nilai portofolio", key=f"sync_{goal['id']}"):
        update_goal_amount(int(goal["id"]), float(portfolio_value))
        flash("Jumlah saat ini diperbarui dari nilai portofolio.")
        st.rerun()
    ok = b3.checkbox("Saya yakin ingin menghapus", key=f"ok_{goal['id']}")
    if b2.button("Hapus target", key=f"del_{goal['id']}") and ok:
        delete_goal(int(goal["id"]))
        flash("Target dihapus.")
        st.rerun()
