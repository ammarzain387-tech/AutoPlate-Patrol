import hashlib
import os
import random
import time
from datetime import datetime

import cv2
import easyocr
import numpy as np
import pandas as pd
import requests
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

    section[data-testid="stSidebar"] {
        background: rgba(8, 14, 28, 0.88) !important;
        backdrop-filter: blur(14px);
        border-right: 1px solid rgba(0, 212, 255, 0.22);
    }

    header[data-testid="stHeader"] {
        background: transparent !important;
    }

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

    div[data-testid="stForm"], div[data-testid="stMetric"] {
        background: rgba(11, 20, 40, 0.72);
        border: 1px solid rgba(0, 212, 255, 0.22);
        border-radius: 14px;
        padding: 20px;
        backdrop-filter: blur(10px);
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
    }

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
# SECURITY, DATABASE & BREVO OTP HELPERS
# ==========================================
OTP_RESEND_COOLDOWN = 60
OTP_EXPIRY_SECONDS = 600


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


def get_brevo_credentials():
    api_key = (
        st.secrets["BREVO_API_KEY"]
        if "BREVO_API_KEY" in st.secrets
        else os.getenv("BREVO_API_KEY")
    )
    sender_email = (
        st.secrets["BREVO_SENDER_EMAIL"]
        if "BREVO_SENDER_EMAIL" in st.secrets
        else os.getenv("BREVO_SENDER_EMAIL")
    )
    return api_key, sender_email


def send_otp_email(to_email: str, otp_code: str):
    api_key, sender_email = get_brevo_credentials()
    if not api_key or not sender_email:
        return False, "Brevo is not configured. Add BREVO_API_KEY and BREVO_SENDER_EMAIL to Streamlit Secrets."

    url = "https://api.brevo.com/v3/smtp/email"
    headers = {
        "accept": "application/json",
        "api-key": api_key.strip(),
        "content-type": "application/json",
    }
    payload = {
        "sender": {"name": "AutoPlate Patrol", "email": sender_email.strip()},
        "to": [{"email": to_email}],
        "subject": "AutoPlate Patrol — Password Reset OTP",
        "textContent": (
            f"Hello,\n\n"
            f"Your One-Time Password (OTP) to reset your AutoPlate Patrol account password is:\n\n"
            f"    {otp_code}\n\n"
            f"This code is valid for 10 minutes. Do not share it with anyone.\n\n"
            f"If you did not request a password reset, please ignore this email.\n"
        ),
    }

    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=15)
        if resp.status_code in (200, 201, 202):
            return True, "OTP sent successfully."
        return False, f"Brevo error ({resp.status_code}): {resp.text}"
    except Exception as e:
        return False, f"Failed to send email: {e}"
def send_username_email(to_email: str, username: str):
    api_key, sender_email = get_brevo_credentials()
    if not api_key or not sender_email:
        return False, "Brevo is not configured. Add BREVO_API_KEY and BREVO_SENDER_EMAIL to Streamlit Secrets."

    url = "https://api.brevo.com/v3/smtp/email"
    headers = {
        "accept": "application/json",
        "api-key": api_key.strip(),
        "content-type": "application/json",
    }
    payload = {
        "sender": {"name": "AutoPlate Patrol", "email": sender_email.strip()},
        "to": [{"email": to_email}],
        "subject": "AutoPlate Patrol — Username Recovery",
        "textContent": (
            f"Hello,\n\n"
            f"You requested your username for AutoPlate Patrol.\n\n"
            f"Your registered username is: {username}\n\n"
            f"If you did not request this, please ignore this email.\n"
        ),
    }

    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=15)
        if resp.status_code in (200, 201, 202):
            return True, "Username sent to your email."
        return False, f"Brevo error ({resp.status_code}): {resp.text}"
    except Exception as e:
        return False, f"Failed to send email: {e}"

def issue_and_send_otp(email: str):
    otp_code = f"{random.randint(100000, 999999)}"
    now_ts = int(time.time())
    expires_ts = now_ts + OTP_EXPIRY_SECONDS

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(f"DELETE FROM password_resets WHERE email = {ph()}", (email,))
    cur.execute(
        f"""
        INSERT INTO password_resets (email, otp_code, created_at, expires_at)
        VALUES ({ph()}, {ph()}, {ph()}, {ph()})
        """,
        (email, otp_code, now_ts, expires_ts),
    )
    conn.commit()
    conn.close()

    sent, message = send_otp_email(email, otp_code)
    return sent, message, now_ts


def render_resend_countdown(remaining_seconds: int):
    components.html(
        f"""
        <div id="otp-timer" style="
            font-family: sans-serif;
            font-size: 13px;
            color: #94a3b8;
            text-align: center;
            padding: 4px 0;
        "></div>
        <script>
            let timeLeft = {int(remaining_seconds)};
            const el = document.getElementById("otp-timer");
            function tick() {{
                if (timeLeft > 0) {{
                    el.innerHTML = "⏳ Resend OTP available in <strong style='color:#00d4ff;'>" + timeLeft + "s</strong>";
                    timeLeft -= 1;
                    setTimeout(tick, 1000);
                }} else {{
                    el.innerHTML = "✅ You can now click <strong style='color:#00f5d4;'>Resend OTP</strong> below.";
                }}
            }}
            tick();
        </script>
        """,
        height=30,
    )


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

if "otp_step" not in st.session_state:
    st.session_state.otp_step = "email"

if "reset_email" not in st.session_state:
    st.session_state.reset_email = ""

if "otp_sent_at" not in st.session_state:
    st.session_state.otp_sent_at = 0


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
# CENTERED LOGIN & FORGOT PASSWORD (BREVO OTP)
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
                        st.session_state.otp_step = "email"
                        st.rerun()
                    else:
                        st.error("Invalid username or password.")

            col_fp, col_fu = st.columns(2)
            with col_fp:
                if st.button("Forgot Password?", type="tertiary", use_container_width=True):
                    st.session_state.auth_mode = "reset"
                    st.session_state.otp_step = "email"
                    st.rerun()
            with col_fu:
                if st.button("Forgot Username?", type="tertiary", use_container_width=True):
                    st.session_state.auth_mode = "forgot_username"
                    st.rerun()

        elif st.session_state.auth_mode == "forgot_username":
            with st.form("forgot_username_form"):
                st.markdown(
                    """
                    <div class="login-header">
                        <h2>🆔 Recover Username</h2>
                        <p>Enter your registered email to receive your username</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                fu_email = st.text_input("Registered Email", placeholder="officer@example.com")
                fu_btn = st.form_submit_button("Send Username", use_container_width=True)

                if fu_btn:
                    clean_email = fu_email.strip().lower()
                    if not clean_email:
                        st.warning("Please enter your email address.")
                    else:
                        conn = get_db_connection()
                        cur = conn.cursor()
                        cur.execute(
                            f"SELECT username FROM users WHERE LOWER(email) = {ph()}",
                            (clean_email,),
                        )
                        found_user = cur.fetchone()
                        conn.close()

                        if not found_user:
                            st.error("No account found with this email address.")
                        else:
                            with st.spinner("Sending username to your email..."):
                                sent, msg = send_username_email(clean_email, found_user[0])
                            if sent:
                                st.success("Your username has been sent to your registered email.")
                            else:
                                st.error(msg)

            if st.button("← Back to Login", type="tertiary", use_container_width=True):
                st.session_state.auth_mode = "login"
                st.rerun()

        else:
            if st.session_state.otp_step == "email":
                with st.form("send_otp_form"):
                    st.markdown(
                        """
                        <div class="login-header">
                            <h2>🔑 Reset Password</h2>
                            <p>Enter your registered email address to receive a 6-digit OTP</p>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    r_email = st.text_input("Registered Email", placeholder="officer@example.com")
                    send_btn = st.form_submit_button("Send OTP", use_container_width=True)

                    if send_btn:
                        clean_email = r_email.strip().lower()
                        if not clean_email:
                            st.warning("Please enter your email address.")
                        else:
                            conn = get_db_connection()
                            cur = conn.cursor()
                            cur.execute(
                                f"SELECT id FROM users WHERE LOWER(email) = {ph()}",
                                (clean_email,),
                            )
                            found_user = cur.fetchone()
                            conn.close()

                            if not found_user:
                                st.error("No account found with this email address.")
                            else:
                                with st.spinner("Sending OTP to your email..."):
                                    sent, msg, sent_ts = issue_and_send_otp(clean_email)
                                if sent:
                                    st.session_state.reset_email = clean_email
                                    st.session_state.otp_sent_at = sent_ts
                                    st.session_state.otp_step = "verify"
                                    st.rerun()
                                else:
                                    st.error(msg)

            else:
                with st.form("verify_otp_form"):
                    st.markdown(
                        f"""
                        <div class="login-header">
                            <h2>📩 Verify OTP</h2>
                            <p>A 6-digit OTP was sent to <strong>{st.session_state.reset_email}</strong></p>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    otp_input = st.text_input("Enter 6-Digit OTP", max_chars=6, placeholder="123456")
                    new_pass = st.text_input("New Password", type="password", placeholder="Enter new password")
                    confirm_pass = st.text_input("Confirm New Password", type="password", placeholder="Re-enter new password")
                    verify_btn = st.form_submit_button("Verify OTP & Update Password", use_container_width=True)

                    if verify_btn:
                        if not otp_input.strip() or not new_pass:
                            st.warning("OTP and new password are required.")
                        elif new_pass != confirm_pass:
                            st.error("Passwords do not match.")
                        else:
                            now_ts = int(time.time())
                            conn = get_db_connection()
                            cur = conn.cursor()
                            cur.execute(
                                f"""
                                SELECT id, otp_code, expires_at
                                FROM password_resets
                                WHERE LOWER(email) = {ph()}
                                ORDER BY id DESC
                                LIMIT 1
                                """,
                                (st.session_state.reset_email,),
                            )
                            otp_row = cur.fetchone()

                            if not otp_row:
                                st.error("No active OTP found. Please resend OTP.")
                            elif now_ts > otp_row[2]:
                                st.error("OTP has expired. Please click Resend OTP.")
                            elif otp_input.strip() != otp_row[1]:
                                st.error("Invalid OTP code. Please try again.")
                            else:
                                cur.execute(
                                    f"UPDATE users SET password = {ph()} WHERE LOWER(email) = {ph()}",
                                    (hash_password(new_pass), st.session_state.reset_email),
                                )
                                cur.execute(
                                    f"DELETE FROM password_resets WHERE LOWER(email) = {ph()}",
                                    (st.session_state.reset_email,),
                                )
                                conn.commit()
                                st.success("Password updated successfully! Return to login to sign in.")
                                st.session_state.otp_step = "email"
                                st.session_state.reset_email = ""
                                st.session_state.otp_sent_at = 0
                            conn.close()

                elapsed = int(time.time()) - int(st.session_state.otp_sent_at)
                remaining = max(0, OTP_RESEND_COOLDOWN - elapsed)
                render_resend_countdown(remaining)

                if st.button("Resend OTP", use_container_width=True):
                    now_ts = int(time.time())
                    wait_left = max(0, OTP_RESEND_COOLDOWN - (now_ts - int(st.session_state.otp_sent_at)))
                    if wait_left > 0:
                        st.warning(f"Please wait {wait_left} seconds before resending OTP.")
                    else:
                        with st.spinner("Resending OTP..."):
                            sent, msg, sent_ts = issue_and_send_otp(st.session_state.reset_email)
                        if sent:
                            st.session_state.otp_sent_at = sent_ts
                            st.success("A new OTP has been sent to your email.")
                            st.rerun()
                        else:
                            st.error(msg)

                if st.button("Change Email", type="tertiary", use_container_width=True):
                    st.session_state.otp_step = "email"
                    st.session_state.reset_email = ""
                    st.session_state.otp_sent_at = 0
                    st.rerun()

            if st.button("← Back to Login", type="tertiary", use_container_width=True):
                st.session_state.auth_mode = "login"
                st.session_state.otp_step = "email"
                st.session_state.reset_email = ""
                st.session_state.otp_sent_at = 0
                st.rerun()

        st.markdown(
            f"<p style='text-align:center; color:#64748b; font-size:0.78rem; margin-top:8px;'>Database: {db_label}</p>",
            unsafe_allow_html=True,
        )

    st.stop()


# ==========================================
# SIDEBAR (SHOWN AFTER LOGIN)
# ==========================================
with st.sidebar:
    st.header("🔒 Access Control")
    st.caption(f"Database: {db_label}")
    st.success(f"Logged in as: **{st.session_state.username}** ({st.session_state.role})")
    if st.button("Logout", use_container_width=True):
        st.session_state.logged_in = False
        st.session_state.username = ""
        st.session_state.role = ""
        st.session_state.full_name = ""
        st.session_state.auth_mode = "login"
        st.session_state.otp_step = "email"
        st.rerun()


# ==========================================
# ROLE-BASED NAVIGATION TABS
# ==========================================
if st.session_state.role == "ADMIN":
    tab_scan, tab_register, tab_audit, tab_staff = st.tabs([
        "🔍 Scan Vehicle Image",
        "📝 Register Wanted Vehicle",
        "📊 Audit Reports",
        "👥 Staff Management",
    ])
else:
    tab_scan, tab_history = st.tabs([
        "🔍 Scan Vehicle Image",
        "🕒 My Search History",
    ])


# ------------------------------------------
# TAB: SCAN VEHICLE IMAGE (ALL ROLES)
# ------------------------------------------
with tab_scan:
    st.subheader("🔍 Automated License Plate Detection")
    input_mode = st.radio(
        "Select Input Source",
        ["📁 Upload Image", "📷 Live Camera"],
        horizontal=True,
    )

    image_source = None
    if input_mode == "📁 Upload Image":
        image_source = st.file_uploader("Upload Vehicle Image", type=["jpg", "jpeg", "png"])
    else:
        image_source = st.camera_input("Capture Vehicle Plate via Camera")

    if image_source is not None:
        image = Image.open(image_source).convert("RGB")
        if input_mode == "📁 Upload Image":
            st.image(image, caption="Uploaded Vehicle Image", use_container_width=True)

        if st.button("Scan License Plate", use_container_width=True):
            with st.spinner("Running OCR Engine..."):
                img_np = np.array(image)
                gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
                results = reader.readtext(gray)

                detected_texts = [res[1].upper().strip() for res in results if res[2] > 0.3]

                if detected_texts:
                    detected_text = " ".join(detected_texts)
                    st.write(f"**Detected Text:** `{detected_text}`")

                    conn = get_db_connection()
                    cur = conn.cursor()
                    cur.execute(
                        """
                        SELECT plate_number, vehicle_type, vehicle_model, vehicle_color,
                               engine_number, chassis_number, owner_name, fir_number, status
                        FROM stolen_vehicles
                        """
                    )
                    all_records = cur.fetchall()

                    matched_record = None
                    clean_detected = detected_text.replace(" ", "").replace("-", "")
                    for rec in all_records:
                        clean_plate = (rec[0] or "").upper().replace(" ", "").replace("-", "")
                        if clean_plate and clean_plate in clean_detected:
                            matched_record = rec
                            break

                    logged_plate = matched_record[0] if matched_record else detected_text
                    scan_status = (matched_record[8] or "WANTED") if matched_record else "NOT WANTED"
                    scan_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                    cur.execute(
                        f"""
                        INSERT INTO scan_logs (username, plate_number, status, scanned_at)
                        VALUES ({ph()}, {ph()}, {ph()}, {ph()})
                        """,
                        (st.session_state.username, logged_plate, scan_status, scan_time),
                    )
                    conn.commit()
                    conn.close()

                    if matched_record:
                        st.error("🚨 ALERT: STOLEN / WANTED VEHICLE DETECTED!")
                        st.write(f"**Plate Number:** {matched_record[0]}")
                        st.write(f"**Vehicle Type:** {matched_record[1] or 'N/A'}")
                        st.write(f"**Model:** {matched_record[2] or 'N/A'}")
                        st.write(f"**Color:** {matched_record[3] or 'N/A'}")
                        st.write(f"**Engine No:** {matched_record[4] or 'N/A'}")
                        st.write(f"**Chassis No:** {matched_record[5] or 'N/A'}")
                        st.write(f"**Owner:** {matched_record[6] or 'N/A'}")
                        st.write(f"**FIR Reference:** {matched_record[7] or 'N/A'}")
                        st.write(f"**Status:** {matched_record[8] or 'WANTED'}")
                    else:
                        st.success("✅ Vehicle status clean (not found in wanted registry).")
                else:
                    st.warning("No license plate text detected. Try a clearer angle or better lighting.")


# ------------------------------------------
# STAFF ONLY: MY SEARCH HISTORY
# ------------------------------------------
if st.session_state.role != "ADMIN":
    with tab_history:
        st.subheader("🕒 My Vehicle Search History")
        df_history = fetch_dataframe(
            f"""
            SELECT plate_number AS "Plate Number",
                   status AS "Status",
                   scanned_at AS "Date & Time"
            FROM scan_logs
            WHERE username = {ph()}
            ORDER BY id DESC
            """,
            (st.session_state.username,),
        )

        if df_history.empty:
            st.info("You have not scanned any vehicles yet.")
        else:
            total_checked = len(df_history)
            total_not_wanted = int((df_history["Status"] == "NOT WANTED").sum())
            total_wanted = total_checked - total_not_wanted

            c1, c2, c3 = st.columns(3)
            c1.metric("Total Vehicles Checked", total_checked)
            c2.metric("Wanted / Flagged", total_wanted)
            c3.metric("Not Wanted (Clean)", total_not_wanted)

            st.dataframe(df_history, use_container_width=True)


# ------------------------------------------
# ADMIN ONLY TABS
# ------------------------------------------
if st.session_state.role == "ADMIN":
    with tab_register:
        st.subheader("📝 Register Wanted / Stolen Vehicle")
        with st.form("register_vehicle_form", clear_on_submit=True):
            col1, col2 = st.columns(2)
            with col1:
                plate_no = st.text_input("Plate Number (e.g., QWE-456)")
                vehicle_type = st.selectbox(
                    "Vehicle Type",
                    [
                        "Motorcycle",
                        "Car",
                        "Truck",
                        "Bus",
                        "SUV / Jeep",
                        "Van / Hiace",
                        "Rickshaw / Chingchi",
                        "Tractor",
                        "Other",
                    ],
                )
                vehicle_model = st.text_input("Vehicle Model (e.g., Honda CD 70, Suzuki Alto, Hino Truck)")
                vehicle_color = st.text_input("Color (e.g., Black, White, Silver, Red)")
            with col2:
                engine_number = st.text_input("Engine Number")
                chassis_number = st.text_input("Chassis Number")
                owner_name = st.text_input("Owner Name")
                fir_number = st.text_input("FIR Reference")
                status = st.selectbox("Status", ["WANTED", "STOLEN", "RECOVERED"])

            submitted = st.form_submit_button("Register Vehicle", use_container_width=True)
            if submitted:
                clean_plate = plate_no.strip().upper()
                if not clean_plate or not fir_number.strip():
                    st.warning("Plate Number and FIR Reference are required.")
                else:
                    conn = get_db_connection()
                    cur = conn.cursor()
                    try:
                        cur.execute(
                            f"""
                            INSERT INTO stolen_vehicles
                            (plate_number, vehicle_type, vehicle_model, vehicle_color,
                             engine_number, chassis_number, owner_name, fir_number, status)
                            VALUES ({ph()}, {ph()}, {ph()}, {ph()}, {ph()}, {ph()}, {ph()}, {ph()}, {ph()})
                            """,
                            (
                                clean_plate,
                                vehicle_type,
                                vehicle_model.strip(),
                                vehicle_color.strip(),
                                engine_number.strip(),
                                chassis_number.strip(),
                                owner_name.strip(),
                                fir_number.strip(),
                                status,
                            ),
                        )
                        conn.commit()
                        st.success(f"{vehicle_type} **{clean_plate}** has been registered successfully.")
                    except Exception as e:
                        conn.rollback()
                        if is_unique_violation(e):
                            st.error("This Plate Number is already registered.")
                        else:
                            st.error(f"Database error: {e}")
                    finally:
                        conn.close()

    with tab_audit:
        st.subheader("📊 Wanted Vehicle Registry & Audit Report")
        df_vehicles = fetch_dataframe("SELECT * FROM stolen_vehicles ORDER BY id DESC")

        if df_vehicles.empty:
            st.info("No vehicle records found in the registry yet.")
        else:
            st.dataframe(df_vehicles, use_container_width=True)
            csv_data = df_vehicles.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="📥 Download Audit Report (CSV)",
                data=csv_data,
                file_name="autoplate_audit_report.csv",
                mime="text/csv",
                use_container_width=True,
            )

        st.markdown("---")
        st.subheader("🕒 All Staff Scan Logs")
        df_logs = fetch_dataframe(
            """
            SELECT id, username AS "Staff Username",
                   plate_number AS "Plate Number",
                   status AS "Status",
                   scanned_at AS "Date & Time"
            FROM scan_logs
            ORDER BY id DESC
            """
        )
        if df_logs.empty:
            st.info("No vehicle scans have been logged yet.")
        else:
            st.dataframe(df_logs, use_container_width=True)

    with tab_staff:
        st.subheader("👥 Staff Management")

        with st.form("add_staff_form", clear_on_submit=True):
            st.markdown("**Add New Staff Member**")
            c1, c2 = st.columns(2)
            with c1:
                new_user = st.text_input("Username")
                new_name = st.text_input("Full Name")
                new_email = st.text_input("Email Address")
            with c2:
                new_belt = st.text_input("Belt / ID Number")
                new_pass = st.text_input("Temporary Password", type="password")
                new_role = st.selectbox("Role", ["STAFF", "ADMIN"])

            add_btn = st.form_submit_button("Create Account", use_container_width=True)
            if add_btn:
                if not new_user.strip() or not new_email.strip() or not new_pass or not new_belt.strip():
                    st.warning("Username, Email, Belt ID, and Password are required.")
                else:
                    conn = get_db_connection()
                    cur = conn.cursor()
                    try:
                        cur.execute(
                            f"""
                            INSERT INTO users (username, password, role, full_name, belt_number, email)
                            VALUES ({ph()}, {ph()}, {ph()}, {ph()}, {ph()}, {ph()})
                            """,
                            (
                                new_user.strip(),
                                hash_password(new_pass),
                                new_role,
                                new_name.strip(),
                                new_belt.strip(),
                                new_email.strip().lower(),
                            ),
                        )
                        conn.commit()
                        st.success(f"Account **{new_user.strip()}** created successfully.")
                    except Exception as e:
                        conn.rollback()
                        if is_unique_violation(e):
                            st.error("This Username or Email already exists.")
                        else:
                            st.error(f"Database error: {e}")
                    finally:
                        conn.close()

        st.markdown("---")
        st.markdown("**Registered Staff Accounts**")
        df_users = fetch_dataframe(
            "SELECT id, username, full_name, email, role, belt_number FROM users ORDER BY id"
        )
        if not df_users.empty:
            st.dataframe(df_users, use_container_width=True)
            st.markdown("---")
        st.markdown("**✏️ Edit / Update Account Info (Admin & Staff)**")
        if not df_users.empty:
            user_list = df_users["username"].tolist()
            selected_username = st.selectbox("Select User to Edit", user_list)
            selected_row = df_users[df_users["username"] == selected_username].iloc[0]

            with st.form("edit_user_form"):
                ec1, ec2 = st.columns(2)
                with ec1:
                    edit_name = st.text_input("Full Name", value=str(selected_row["full_name"] or ""))
                    edit_email = st.text_input("Email Address", value=str(selected_row["email"] or ""))
                with ec2:
                    edit_belt = st.text_input("Belt / ID Number", value=str(selected_row["belt_number"] or ""))
                    current_role = selected_row["role"] if selected_row["role"] in ["STAFF", "ADMIN"] else "STAFF"
                    edit_role = st.selectbox("Role", ["STAFF", "ADMIN"], index=0 if current_role == "STAFF" else 1)

                edit_pass = st.text_input(
                    "New Password (optional — leave blank to keep current)",
                    type="password",
                )
                update_btn = st.form_submit_button("Update Account", use_container_width=True)

                if update_btn:
                    if not edit_name.strip() or not edit_email.strip() or not edit_belt.strip():
                        st.warning("Full Name, Email, and Belt / ID Number are required.")
                    else:
                        conn = get_db_connection()
                        cur = conn.cursor()
                        try:
                            if edit_pass:
                                cur.execute(
                                    f"""
                                    UPDATE users
                                    SET full_name = {ph()}, email = {ph()}, belt_number = {ph()},
                                        role = {ph()}, password = {ph()}
                                    WHERE id = {ph()}
                                    """,
                                    (
                                        edit_name.strip(),
                                        edit_email.strip().lower(),
                                        edit_belt.strip(),
                                        edit_role,
                                        hash_password(edit_pass),
                                        int(selected_row["id"]),
                                    ),
                                )
                            else:
                                cur.execute(
                                    f"""
                                    UPDATE users
                                    SET full_name = {ph()}, email = {ph()}, belt_number = {ph()}, role = {ph()}
                                    WHERE id = {ph()}
                                    """,
                                    (
                                        edit_name.strip(),
                                        edit_email.strip().lower(),
                                        edit_belt.strip(),
                                        edit_role,
                                        int(selected_row["id"]),
                                    ),
                                )
                            conn.commit()
                            st.success(f"Account **{selected_username}** updated successfully.")
                        except Exception as e:
                            conn.rollback()
                            if is_unique_violation(e):
                                st.error("This Email Address is already used by another account.")
                            else:
                                st.error(f"Database error: {e}")
                        finally:
                            conn.close()
            
