"""Shared Streamlit helpers: Supabase Auth login, API client, dark styling."""
import os
import httpx
import streamlit as st
from dotenv import load_dotenv

load_dotenv()   # reads .env locally; on Streamlit Cloud, st.secrets / env vars win

API_BASE = os.getenv("API_BASE", "http://localhost:8000/api/v1")
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "")


def apply_theme() -> None:
    st.set_page_config(page_title="SageSwipe", page_icon="◈", layout="wide")
    st.markdown("<style>"
        "body{background:#070b11;color:#e6eef7}"
        ".stApp{background:#070b11}"
        "[data-testid='stMetricValue']{color:#2dd4bf}"
        "</style>", unsafe_allow_html=True)


def sign_in(email: str, password: str) -> str:
    """Exchange email/password for a Supabase JWT (official Auth REST endpoint)."""
    r = httpx.post(
        f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
        headers={"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"},
        json={"email": email, "password": password}, timeout=15,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def api(method: str, path: str, **kwargs) -> dict:
    """Forward the user's JWT so Postgres RLS applies to the backend query."""
    token = st.session_state.get("token", "")
    if not token:
        raise RuntimeError("Sign in first")
    resp = httpx.request(
        method, f"{API_BASE}{path}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=90, **kwargs,
    )
    resp.raise_for_status()
    return resp.json()


def sidebar_auth() -> bool:
    with st.sidebar:
        st.title("◈ SageSwipe")
        if "token" in st.session_state:
            st.success("Signed in")
            if st.button("Sign out"):
                del st.session_state["token"]
                st.rerun()
            return True
        with st.form("login"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Sign in"):
                try:
                    st.session_state["token"] = sign_in(email, password)
                    st.rerun()
                except Exception as e:
                    st.error(f"Login failed: {e}")
        return False


def inr(paise: int) -> str:
    return f"₹{paise / 100:,.2f}"