import streamlit as st
from common import apply_theme, sidebar_auth, api

apply_theme()
if not sidebar_auth():
    st.stop()

st.title("Ask your card T&Cs")
q = st.text_input("Question", "What is the cashback cap on online shopping?")
if st.button("Answer") and q:
    with st.spinner("Retrieving clauses..."):
        try:
            res = api("POST", "/ask", json={"question": q})
            st.markdown("### Answer")
            st.write(res["answer"])
            st.caption("Cited clauses: " + ", ".join(res["clause_ids"] or ["none"]))
        except Exception as e:
            st.error(str(e))