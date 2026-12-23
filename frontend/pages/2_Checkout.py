import streamlit as st
from common import apply_theme, sidebar_auth, api, inr

apply_theme()
if not sidebar_auth():
    st.stop()

st.title("Checkout: which card?")
tab1, tab2 = st.tabs(["Scan UPI QR", "Enter manually"])

with tab1:
    img = st.file_uploader("QR image", type=["png", "jpg", "jpeg"])
    if img and st.button("Decode & rank"):
        with st.spinner("Decoding QR..."):
            res = api("POST", "/checkout/qr",
                      files={"file": (img.name, img.getvalue(), img.type)})
            st.session_state["checkout"] = res

with tab2:
    with st.form("manual"):
        c1, c2, c3 = st.columns(3)
        merchant = c1.text_input("Merchant", "BigBasket")
        amount = c2.number_input("Amount (₹)", 1.0, step=100.0)
        category = c3.selectbox("Category", ["groceries", "amazon", "fuel", "dining", "travel", "electronics", "shopping", "general"])
        if st.form_submit_button("Rank cards"):
            st.session_state["checkout"] = api("POST", "/checkout/manual", json={
                "merchant": merchant, "amount_rupees": amount, "category": category})

res = st.session_state.get("checkout")
if res:
    if res.get("ambiguous_mcc"):
        st.warning("QR has an ambiguous MCC — please confirm the category manually.")
    st.markdown(f"### {res['merchant']} · {inr(res['amount_paise'])} · {res['category']}")
    rows = [{
        "Card": f"{r['issuer']} ••••{r['last4']}",
        "Reward": inr(r["reward_paise"]),
        "Status": "⚠️ capped" if r["capped"] else ("⛔ excluded" if r["excluded"] else "✓"),
        "Clause": r.get("source_clause", ""),
        "Why": r["reason"],
    } for r in res["ranked"]]
    st.dataframe(rows, use_container_width=True)
    if res.get("best"):
        st.success(f"Use {res['best']['issuer']} ••••{res['best']['last4']} — {res['best']['reason']}")