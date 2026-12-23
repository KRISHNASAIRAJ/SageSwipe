import streamlit as st
from common import apply_theme, sidebar_auth, api, inr

apply_theme()
if not sidebar_auth():
    st.stop()

st.title("Month plan & split purchase")
st.subheader("F1 · Allocate expected spend")
month = st.text_input("Month (YYYY-MM)", "2026-12")
n = st.number_input("Number of spend buckets", 1, 20, 3)
items = []
for i in range(int(n)):
    c1, c2 = st.columns(2)
    cat = c1.selectbox(f"Category {i+1}", ["groceries", "amazon", "fuel", "dining", "travel", "general"], key=f"cat{i}")
    amt = c2.number_input(f"Amount ₹ {i+1}", 100.0, step=500.0, key=f"amt{i}")
    items.append({"id": f"plan_{i}", "category": cat, "amount_paise": int(amt * 100)})
if st.button("Solve optimal plan"):
    res = api("POST", "/plan", json={"month": month, "items": items})
    st.metric("Expected reward", inr(res["expected_reward_paise"]), res["solver_status"])
    st.dataframe([{"Bucket": a["item_id"], "Category": a["category"],
                   "Card": a["card_id"][:8], "Amount": inr(a["allocated_paise"])}
                  for a in res["allocations"]], use_container_width=True)

st.divider()
st.subheader("F2 · Split one purchase")
c1, c2 = st.columns(2)
amt = c1.number_input("Purchase amount (₹)", 1000.0, step=1000.0)
cat = c2.selectbox("Category", ["amazon", "electronics", "groceries", "travel", "general"])
if st.button("Check split"):
    res = api("POST", "/split", json={"amount_rupees": amt, "category": cat})
    st.metric("Split reward", inr(res["split_reward_paise"]),
              f"vs best single {inr(res['best_single_card_paise'])}")
    st.dataframe([{"Card": s["card_id"][:8], "Amount": inr(s["amount_paise"])} for s in res["slices"]])
    st.write(res["explanation"])