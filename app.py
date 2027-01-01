import hashlib
import os
import random
import smtplib
import time
from datetime import datetime
from email.message import EmailMessage

import cv2
import easyocr
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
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
# SECURITY, DATABASE & EMAIL OTP HELPERS
# ==========================================
OTP_RESEND_COOLDOWN = 60      # 1 minute resend timer
OTP_EXPIRY_SECONDS = 600      # 10 minutes validity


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


def get_smtp_credentials():
    smtp_email = st.secrets["SMTP_EMAIL"] if "SMTP_EMAIL" in st.secrets else os.getenv("SMTP_EMAIL")
    smtp_pass = (
        st.secrets["SMTP_APP_PASSWORD"]
        if "SMTP_APP_PASSWORD" in st.secrets
        else os.getenv("SMTP_APP_PASSWORD")
    )
    return smtp_email, smtp_pass


def send_otp_email(to_email: str, otp_code: str):
    smtp_email, smtp_pass = get_smtp_credentials()
    if not smtp_email or not smtp_pass:
        return False, "SMTP is not configured. Add SMTP_EMAIL and SMTP_APP_PASSWORD to Streamlit Secrets."

    smtp_email = smtp_email.strip()
    smtp_pass = smtp_pass.replace(" ", "").strip()

    msg = EmailMessage()
    msg["Subject"] = "AutoPlate Patrol — Password Reset OTP"
    msg["From"] = smtp_email
    msg["To"] = to_email
    msg.set_content(
        f"Hello,\n\n"
        f"Your One-Time Password (OTP) to reset your AutoPlate Patrol account password is:\n\n"
        f"    {otp_code}\n\n"
        f"This code is valid for 10 minutes. Do not share it with anyone.\n\n"
        f"If you did not request a password reset, please ignore this email.\n"
    )

    try:
        # Try Port 587 (STARTTLS) first — works better on Streamlit Cloud
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_email, smtp_pass)
            server.send_message(msg)
        return True, "OTP sent successfully."
    except Exception:
        try:
            # Fallback to Port 465 (SSL)
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as server:
                server.login(smtp_email, smtp_pass)
                server.send_message(msg)
            return True, "OTP sent successfully."
        except Exception as e:
            return False, f"Failed to send email: {e}"


def issue_and_send_otp(email: str):
    otp_code = f"{random.randint(100000, 999999)}"
