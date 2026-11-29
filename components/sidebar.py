"""Bagian bawah sidebar: nama aplikasi dan status database."""
import streamlit as st

from database.db import get_schema_version, get_setting


def render_sidebar_footer():
    with st.sidebar:
        st.markdown('<div class="brand">Personal Investment Intelligence</div>',
                    unsafe_allow_html=True)
        st.markdown(
            f'<div class="muted">Base currency: {get_setting("base_currency", "IDR")}'
            f'<br>Schema v{get_schema_version()}</div>',
            unsafe_allow_html=True)
