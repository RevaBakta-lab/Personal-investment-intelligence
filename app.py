"""Titik masuk aplikasi. Jalankan dengan: streamlit run app.py"""
from pathlib import Path

import streamlit as st

from components.sidebar import render_sidebar_footer
from database.db import init_db

st.set_page_config(page_title="Personal Investment Intelligence",
                   page_icon=":material/monitoring:", layout="wide")

# CSS tambahan
css = Path(__file__).parent / "assets" / "style.css"
st.markdown(f"<style>{css.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

# Buat database / terapkan migrasi (cepat dan aman dipanggil di setiap rerun)
init_db()

navigation = st.navigation([
    st.Page("pages/dashboard.py", title="Dashboard", icon=":material/dashboard:", default=True),
    st.Page("pages/portfolio.py", title="Portfolio", icon=":material/account_balance_wallet:"),
    st.Page("pages/transactions.py", title="Transactions", icon=":material/receipt_long:"),
    st.Page("pages/analytics.py", title="Analytics", icon=":material/analytics:"),
    st.Page("pages/risk_analysis.py", title="Risk Analysis", icon=":material/shield:"),
    st.Page("pages/simulator.py", title="Investment Simulator", icon=":material/trending_up:"),
    st.Page("pages/dividends.py", title="Dividend Tracker", icon=":material/payments:"),
    st.Page("pages/financial_goals.py", title="Financial Goals", icon=":material/flag:"),
    st.Page("pages/settings.py", title="Settings", icon=":material/settings:"),
])
render_sidebar_footer()
navigation.run()
