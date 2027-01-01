import hashlib
from datetime import datetime

import cv2
import easyocr
import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image

from database import (
    get_db_connection,
    init_db,
    is_unique_violation,
    ph,
    use_postgres,
)

# ==========================================
# PAGE CONFIGURATION
# ==========================================
st.set_page_config(
    page_title="AutoPlate Patrol — ANPR Command Center",
    page_icon="🚔",
    layout="wide",
)

# ==========================================
# CUSTOM TACTICAL COMMAND CENTER THEME & GRAPHICS
# ==========================================
st.markdown(
    """
    <style>
    /* Deep cyber-command background with subtle tactical grid + radial glow */
    .stApp {
        background:
            radial-gradient(circle at 12% 18%, rgba(0, 212, 255, 0.14), transparent 32%),
            radial-gradient(circle at 88% 12%, rgba(255, 59, 92, 0.12), transparent 30%),
            radial-gradient(circle at 50% 95%, rgba(16, 185, 129, 0.08), transparent 35%),
            linear-gradient(rgba(0, 212, 255, 0.04) 1px, transparent 1px),
            linear-gradient(90deg, rgba(0, 212, 255, 0.04) 1px, transparent 1px),
            linear-gradient(135deg, #060913 0%, #0b1224 50%, #070d1a 100%);
        background-size: 100% 100%, 100% 100%, 100% 100%, 42px 42px, 42px 42px, 100% 100%;
        color: #e6f1ff;
    }

    /* Sidebar glass panel */
    section[data-testid="stSidebar"] {
        background: rgba(8, 14, 28, 0.88) !important;
        backdrop-filter: blur(14px);
        border-right: 1px solid rgba(0, 212, 255, 0.22);
    }

    /* Top header bar transparent */
    header[data-testid="stHeader"] {
        background: transparent !important;
    }

    /* Glassmorphism Command Banner */
    .anpr-banner {
        position: relative;
        padding: 24px 28px;
        border-radius: 16px;
        background: linear-gradient(120deg, rgba(10, 22, 46, 0.85), rgba(14, 30, 58, 0.65));
        border: 1px solid rgba(0, 212, 255, 0.35);
        box-shadow: 0 0 28px rgba(0, 212, 255, 0.12), inset 0 0 20px rgba(0, 212, 255, 0.05);
        overflow: hidden;
        margin-bottom: 18px;
        text-align: center;
    }
    .anpr-banner::before {
        content: "";
        position: absolute;
        top: 0;
        left: -40%;
        width: 40%;
        height: 3px;
        background: linear-gradient(90deg, transparent, #00d4ff, #ff3b5c, transparent);
        animation: patrolScan 3.5s linear infinite;
    }
    @keyframes patrolScan {
        0% { left: -40%; }
        100% { left: 100%; }
    }
    .anpr-title {
        font-size: 2rem;
        font-weight: 800;
        letter-spacing: 1.5px;
        margin: 0;
        background: linear-gradient(90deg, #ffffff, #00d4ff, #7dd3fc);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    .anpr-subtitle {
        color: #94a3b8;
        font-size: 0.9rem;
        letter-spacing: 2px;
        margin: 6px 0 0 0;
    }
    .anpr-badge {
        display: inline-block;
        margin-top: 10px;
        padding: 4px 12px;
        border-radius: 999px;
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 1px;
        color: #00f5d4;
        background: rgba(0, 245, 212, 0.1);
        border: 1px solid rgba(0, 245, 212, 0.4);
    }

    /* Centered login card header */
    .login-header {
        text-align: center;
        margin-bottom: 10px;
    }
    .login-header h2 {
        margin: 0;
        font-size: 1.45rem;
        font-weight: 700;
        color: #e6f1ff;
        letter-spacing: 0.5px;
    }
    .login-header p {
        margin: 4px 0 0 0;
        font-size: 0.85rem;
        color: #94a3b8;
    }

    /* Light-colored Forgot Password / Back link button */
    div[data-testid="stButton"] button[kind="tertiary"] {
        color: #b8dcff !important;
        font-size: 0.9rem !important;
        font-weight: 500 !important;
        text-decoration: underline;
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
    }
    div[data-testid="stButton"] button[kind="tertiary"]:hover {
        color: #ffffff !important;
        background: transparent !important;
        box-shadow: none !important;
        transform: none !important;
    }

    /* Styled Tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
        background: rgba(10, 18, 36, 0.65);
        padding: 6px;
        border-radius: 12px;
        border: 1px solid rgba(0, 212, 255, 0.18);
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 8px;
        padding: 8px 18px;
        color: #cbd5e1;
        font-weight: 600;
        transition: all 0.2s ease;
    }
    .stTabs [aria-selected="true"] {
        background: linear-gradient(90deg, rgba(0, 212, 255, 0.25), rgba(37, 99, 235, 0.35)) !important;
        color: #ffffff !important;
        border: 1px solid rgba(0, 212, 255, 0.55) !important;
    }

    /* Glass cards for forms & metrics */
    div[data-testid="stForm"], div[data-testid="stMetric"] {
        background: rgba(11, 20, 40, 0.72);
        border: 1px solid rgba(0, 212, 255, 0.22);
        border-radius: 14px;
        padding: 20px;
        backdrop-filter: blur(10px);
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
    }

    /* Glowing primary buttons */
    .stButton > button:not([kind="tertiary"]),
    div[data-testid="stFormSubmitButton"] > button {
        background: linear-gradient(90deg, #0077b6, #00b4d8);
        color: #ffffff;
        border: 1px solid rgba(0, 212, 255, 0.5);
        border-radius: 10px;
        font-weight: 700;
        letter-spacing: 0.5px;
        transition: transform 0.15s ease, box-shadow 0.2s ease;
    }
    .stButton > button:not([kind="tertiary"]):hover,
    div[data-testid="stFormSubmitButton"] > button:hover {
        box-shadow: 0 0 18px rgba(0, 212, 255, 0.55);
        transform: translateY(-1px);
        color: #ffffff;
    }

    /* Crisp dark dataframe border */
    div[data-testid="stDataFrame"] {
        border: 1px solid rgba(0, 212, 255, 0.25);
        border-radius: 12px;
        overflow: hidden;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ==========================================
# SECURITY & HELPERS
# ==========================================
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def fetch_dataframe(query: str, params=()):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(query, params)
    rows = cur.fetchall()
    columns = [desc[0] for desc in cur.description] if cur.description else []
    conn.close()
    return pd.DataFrame(rows, columns=columns)


# Initialize database once
init_db(hash_password)


# ==========================================
# OCR LOADER
# ==========================================
@st.cache_resource
def load_ocr():
    return easyocr.Reader(["en"])


reader = load_ocr()


# ==========================================
# SESSION STATE INITIALIZATION
# ==========================================
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.username = ""
    st.session_state.role = ""
    st.session_state.full_name = ""

if "auth_mode" not in st.session_state:
    st.session_state.auth_mode = "login"


# ==========================================
# UNIVERSAL HEADER BANNER
# ==========================================
st.markdown(
    """
    <div class="anpr-banner">
        <div class="anpr-title">🚔 AUTOPLATE PATROL — ANPR COMMAND CENTER</div>
        <div class="anpr-subtitle">AUTOMATED STOLEN &amp; WANTED VEHICLE RECOGNITION SYSTEM</div>
        <div class="anpr-badge">● LIVE SYSTEM ONLINE &nbsp;|&nbsp; REAL-TIME OCR ENGINE</div>
    </div>
    """,
    unsafe_allow_html=True,
)


# ==========================================
# CENTERED LOGIN & FORGOT PASSWORD SECTION
# ==========================================
db_label = "PostgreSQL (Persistent)" if use_postgres() else "SQLite (Local/Ephemeral)"

if not st.session_state.logged_in:
    _, center_col, _ = st.columns([1, 1.3, 1])

    with center_col:
        if st.session_state.auth_mode == "login":
            with st.form("centered_login_form"):
                st.markdown(
                    """
                    <div class="login-header">
                        <h2>🔒 Officer Sign In</h2>
                        <p>Enter your credentials to access the ANPR Command Center</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                u_in = st.text_input("Username / ID", placeholder="Enter your username")
                p_in = st.text_input("Password", type="password", placeholder="Enter your password")
                login_btn = st.form_submit_button("Login", use_container_width=True)

                if login_btn:
                    conn = get_db_connection()
                    cur = conn.cursor()
                    cur.execute(
                        f"SELECT username, role, full_name, password FROM users WHERE username = {ph()}",
                        (u_in.strip(),),
                    )
                    user = cur.fetchone()
                    conn.close()

                    if user and user[3] == hash_password(p_in):
                        st.session_state.logged_in = True
                        st.session_state.username = user[0]
                        st.session_state.role = user[1]
                        st.session_state.full_name = user[2]
                        st.session_state.auth_mode = "login"
                        st.rerun()
                    else:
                        st.error("Invalid username or password.")

            if st.button("Forgot Password?", type="tertiary", use_container_width=True):
                st.session_state.auth_mode = "reset"
                st.rerun()

        else:
            with st.form("centered_reset_form"):
                st.markdown(
                    """
                    <div class="login-header">
                        <h2>🔑 Reset Password</h2>
                        <p>Verify your Username and Belt / ID Number</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                r_user = st.text_input("Username / ID", key="reset_u", placeholder="Enter your username")
                r_belt = st.text_input("Belt / ID Number", key="reset_b", placeholder="Enter your belt number")
                r_new_pass = st.text_input("New Password", type="password", key="reset_p", placeholder="Enter new password")
                reset_btn = st.form_submit_button("Update Password", use_container_width=True)

                if reset_btn:
                    conn = get_db_connection()
                    cur = conn.cursor()
                    cur.execute(
                        f"SELECT id FROM users WHERE username = {ph()} AND belt_number = {ph()}",
                        (r_user.strip(), r_belt.strip()),
                    )
                    found = cur.fetchone()
                    if found and r_new_pass:
                        cur.execute(
                            f"UPDATE users SET password = {ph()} WHERE id = {ph()}",
                            (hash_password(r_new_pass), found[0]),
                        )
                        conn.commit()
                        st.success("Password updated! Return to login to sign in.")
                    else:
                        st.error("Invalid Username / Belt ID or empty password.")
                    conn.close()

            if st.button("← Back to Login", type="tertiary", use_container_width=True):
                st.session_state.auth_mode = "login"
                st.rerun()

        st.markdown(
            f"<p style='text-align:center; color:#64748b; font-size:0.78rem; margin-top:8px;'>Database: {db_label}</p>",
            unsafe_allow_html=True,
        )

    st.stop()


# ==========================================
# SIDEBAR (SHOWN AFTER LOGIN)
# ==========================================
if st.button("Logout", use_container_width=True):
        st.session_state.logged_in = False
        st.session_state.username = ""
        st.session_state.role = ""
        st.session_state.full_name = ""
        st.session_state.auth_mode = "login"
        st.rerun()
