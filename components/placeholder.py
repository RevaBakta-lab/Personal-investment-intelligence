"""Tampilan halaman yang fiturnya belum dibangun."""
import streamlit as st


def coming_soon(title, phase, features):
    st.title(title)
    st.info(f"Halaman ini akan dibangun pada Phase {phase}.")
    st.markdown("**Rencana fitur:**")
    for feature in features:
        st.markdown(f"- {feature}")
