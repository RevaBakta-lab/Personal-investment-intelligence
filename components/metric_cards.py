"""Kartu metrik di bagian atas halaman."""
import streamlit as st


def render_metric_row(items):
    """items: daftar (label, value) atau (label, value, delta)."""
    columns = st.columns(len(items))
    for column, item in zip(columns, items):
        with column:
            st.metric(*item)
