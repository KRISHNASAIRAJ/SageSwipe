import streamlit as st
from common import apply_theme, sidebar_auth, api, inr

apply_theme()
if not sidebar_auth():
    st.info("Sign in with your Supabase account to continue.")
    st.stop()

st.title("Your documents & cards")
st.caption("Statement PDFs → transactions. T&C PDFs → searchable clauses. Raw PDFs are deleted after parsing.")

with st.expander("➕ Add a card", expanded=True):
    with st.form("card"):
        c1, c2, c3 = st.columns(3)
        issuer = c1.text_input("Issuer", "HDFC Bank")
        last4 = c2.text_input("Last 4 digits", "1234", max_chars=4)
        annual = c3.number_input("Annual fee (₹)", 0, step=100)
        if st.form_submit_button("Save card"):
            try:
                api("POST", "/cards", json={"issuer": issuer, "last4": last4,
                                            "annual_fee_paise": int(annual) * 100})
                st.success("Card saved")
            except Exception as e:
                st.error(str(e))

uploaded = st.file_uploader("Upload statement and/or card T&C PDFs",
                            type=["pdf"], accept_multiple_files=True)
if uploaded and st.button("Ingest PDFs"):
    with st.spinner("Parsing, redacting PII and indexing..."):
        try:
            res = api("POST", "/ingest/pdfs",
                      files=[("files", (f.name, f.getvalue(), "application/pdf")) for f in uploaded])
            st.json(res)
        except Exception as e:
            st.error(str(e))

st.subheader("Your cards")
try:
    st.dataframe(api("GET", "/me/cards")["cards"], use_container_width=True)
except Exception as e:
    st.warning(str(e))