import streamlit as st
import plotly.express as px
from common import apply_theme, sidebar_auth, api, inr

apply_theme()
if not sidebar_auth():
    st.stop()

st.title("F3 · Prove the gain")
month = st.text_input("Month (YYYY-MM) or 'all'", "all")
if st.button("Replay"):
    res = api("POST", "/prove", json={"month": month})
    if "error" in res:
        st.warning(res["error"])
    else:
        t = res["totals"]
        st.error(res["headline"])
        c1, c2, c3 = st.columns(3)
        c1.metric("Actual", inr(t["actual_paise"]))
        c2.metric("Greedy", inr(t["greedy_paise"]))
        c3.metric("SageSwipe plan", inr(t["planned_paise"]),
                  f"+{inr(t['missed_vs_actual_paise'])}")
        ci = res["bootstrap_ci"]
        st.caption(f"95% bootstrap CI for total gain: {inr(ci['lo_paise'])} to {inr(ci['hi_paise'])}")
        fig = px.bar(x=["Actual", "Greedy", "Planned"],
                     y=[t["actual_paise"]/100, t["greedy_paise"]/100, t["planned_paise"]/100],
                     labels={"x": "Strategy", "y": "Reward (₹)"}, title="Counterfactual replay")
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe([{k: (inr(v) if k.endswith("paise") else v) for k, v in r.items()}
                      for r in res["rows"]], use_container_width=True)