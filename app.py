import hashlib
import html
import os
import secrets
import time
import hmac
import re
import base64
import binascii
from datetime import datetime

import cv2
import easyocr
import numpy as np
import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image

from backup import create_encrypted_backup
from database import (
    get_db_connection,
    init_db,
    is_unique_violation,
    is_valid_username,
    normalize_plate,
    ph,
    use_postgres,
)
from redis_cache import (
    cached_dataframe,
    invalidate_query_cache,
    is_redis_configured,
)

# ==========================================
# PAGE CONFIGURATION
# ==========================================
st.set_page_config(
    page_title="AutoPlate Patrol — ANPR Operations",
    page_icon="◉",
    layout="wide",
)

# ==========================================
# AUTOPLATE OPERATIONS-MAP THEME
# ==========================================
st.markdown(
    """
    <!--
    THESIS: A midnight operations map for fast ANPR decisions, replacing the generic tactical dashboard.
    OWN-WORLD: Midnight-blue enamel, porcelain labels, disciplined linework, and scarlet/amber/cobalt status routes.
    STORY: Officers see the source, scan, result, and record in one clear operational route.
    FIRST VIEWPORT: A compact command masthead anchors the page above a single navigation rail and the active work surface.
    FORM: Checkpoint transit-map direction; direct route-line staging with precise, data-led controls.
    -->
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Archivo:wght@400;500;600;700;800&family=Azeret+Mono:wght@500;600&display=swap');

    :root {
        --navy-950: #07111f;
        --navy-900: #0a1728;
        --navy-850: #0d1b2d;
        --navy-800: #11243a;
        --porcelain: #edf5f7;
        --mist: #aebdc8;
        --line: #31516b;
        --scarlet: #e05a47;
        --amber: #e7b85b;
        --cobalt: #4d82db;
        --green: #56b98b;
    }

    html, body, [class*="css"] {
        font-family: "Archivo", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }

    .stApp {
        background: linear-gradient(135deg, #07111f 0%, #091525 58%, #07101d 100%);
        color: var(--porcelain);
    }

    .block-container {
        position: relative;
        z-index: 1;
        max-width: 1440px;
        padding-top: 1.25rem;
        padding-bottom: 3rem;
    }

    .patrol-wallpaper {
        position: fixed;
        z-index: 0;
        inset: 0;
        overflow: hidden;
        pointer-events: none;
        background:
            radial-gradient(ellipse at 84% 17%, rgba(77, 130, 219, 0.15), transparent 34%),
            radial-gradient(ellipse at 10% 78%, rgba(224, 90, 71, 0.08), transparent 31%),
            linear-gradient(135deg, #07111f 0%, #091525 58%, #07101d 100%);
    }

    .patrol-wallpaper__routes {
        position: absolute;
        inset: 0;
        width: 100%;
        height: 100%;
        opacity: 0.58;
    }

    .patrol-wallpaper__route {
        fill: none;
        stroke: rgba(91, 145, 197, 0.28);
        stroke-width: 1.15;
        vector-effect: non-scaling-stroke;
    }

    .patrol-wallpaper__route--active {
        stroke: rgba(224, 90, 71, 0.4);
        stroke-width: 1.5;
        stroke-dasharray: 9 22;
        animation: patrol-route-flow 34s linear infinite;
    }

    .patrol-wallpaper__station {
        fill: #0a1728;
        stroke: rgba(174, 189, 200, 0.55);
        stroke-width: 1.5;
        vector-effect: non-scaling-stroke;
    }

    .patrol-wallpaper__station--active {
        fill: var(--amber);
        stroke: rgba(231, 184, 91, 0.3);
        transform-box: fill-box;
        transform-origin: center;
        animation: patrol-station-pulse 4.8s ease-in-out infinite;
    }

    .patrol-wallpaper__beam {
        position: absolute;
        top: -30%;
        bottom: -30%;
        left: -32%;
        width: 22%;
        opacity: 0.42;
        transform: skewX(-18deg);
        background: linear-gradient(
            90deg,
            transparent,
            rgba(77, 130, 219, 0.025) 28%,
            rgba(77, 130, 219, 0.075) 50%,
            rgba(77, 130, 219, 0.025) 72%,
            transparent
        );
        animation: patrol-map-sweep 28s cubic-bezier(0.45, 0, 0.55, 1) infinite alternate;
    }

    @keyframes patrol-route-flow {
        to { stroke-dashoffset: -310; }
    }

    @keyframes patrol-station-pulse {
        0%, 100% { opacity: 0.65; transform: scale(0.82); }
        50% { opacity: 1; transform: scale(1.2); }
    }

    @keyframes patrol-map-sweep {
        from { transform: translateX(0) skewX(-18deg); }
        to { transform: translateX(690%) skewX(-18deg); }
    }

    @keyframes patrol-panel-arrive {
        from { opacity: 0; transform: translateY(4px); }
        to { opacity: 1; transform: translateY(0); }
    }

    @keyframes patrol-skeleton-shimmer {
        to { background-position: -200% 0; }
    }

    section[data-testid="stSidebar"] {
        background: rgba(7, 17, 31, 0.96) !important;
        border-right: 1px solid var(--line);
    }

    section[data-testid="stSidebar"] > div {
        padding-top: 1.25rem;
    }

    header[data-testid="stHeader"] {
        background: transparent !important;
    }

    .operations-header {
        position: relative;
        display: flex;
        align-items: center;
        justify-content: space-between;
        min-height: 104px;
        margin-bottom: 18px;
        padding: 18px 22px;
        border: 1px solid var(--line);
        border-radius: 4px;
        background:
            linear-gradient(90deg, transparent 0 68%, rgba(224, 90, 71, 0.09) 68% 68.35%, transparent 68.35%),
            linear-gradient(135deg, rgba(17, 36, 58, 0.96), rgba(9, 21, 37, 0.96));
        box-shadow: 0 18px 44px rgba(0, 0, 0, 0.24);
        overflow: hidden;
    }

    .operations-header::after {
        content: "";
        position: absolute;
        width: 240px;
        height: 240px;
        right: -70px;
        bottom: -174px;
        border: 28px solid rgba(77, 130, 219, 0.12);
        border-radius: 50%;
    }

    .patrol-arrival {
        position: relative;
        height: 38px;
        margin: -7px 0 16px;
        overflow: hidden;
        border-bottom: 1px solid rgba(49, 81, 107, 0.55);
    }

    .patrol-arrival::before {
        content: "";
        position: absolute;
        top: 18px;
        right: 0;
        left: 0;
        height: 1px;
        background: repeating-linear-gradient(
            90deg,
            rgba(91, 145, 197, 0.5) 0 8px,
            transparent 8px 18px
        );
    }

    .patrol-arrival::after {
        content: "";
        position: absolute;
        top: 14px;
        left: 50%;
        width: 7px;
        height: 7px;
        border: 1px solid var(--amber);
        border-radius: 50%;
        background: var(--navy-900);
        box-shadow: 0 0 0 4px rgba(231, 184, 91, 0.12);
    }

    .patrol-arrival__vehicle {
        position: absolute;
        z-index: 1;
        top: 1px;
        left: 50%;
        width: 58px;
        height: 34px;
        transform: translateX(-50%);
    }

    .patrol-arrival--intro .patrol-arrival__vehicle {
        animation: patrol-car-arrival 1.9s cubic-bezier(0.16, 1, 0.3, 1) both;
    }

    @keyframes patrol-car-arrival {
        from {
            opacity: 0;
            transform: translateX(calc(50vw - 50%));
        }
        14% { opacity: 1; }
        to {
            opacity: 1;
            transform: translateX(-50%);
        }
    }

    .operations-brand {
        display: flex;
        align-items: center;
        gap: 16px;
        position: relative;
        z-index: 1;
    }

    .operations-mark {
        width: 62px;
        height: 62px;
        display: grid;
        place-items: center;
        border: 1px solid var(--porcelain);
        border-radius: 50%;
        position: relative;
    }

    .operations-mark::before,
    .operations-mark::after {
        content: "";
        position: absolute;
        border-radius: 50%;
    }

    .operations-mark::before {
        width: 42px;
        height: 42px;
        border: 5px solid var(--scarlet);
    }

    .operations-mark::after {
        width: 8px;
        height: 8px;
        background: var(--amber);
    }

    .operations-eyebrow,
    .operations-status,
    .login-header p,
    [data-testid="stCaptionContainer"] {
        font-family: "Azeret Mono", monospace;
        letter-spacing: 0.08em;
        text-transform: uppercase;
    }

    .operations-eyebrow {
        color: var(--amber);
        font-size: 0.68rem;
        margin-bottom: 5px;
    }

    .operations-name {
        margin: 0;
        font-size: clamp(1.55rem, 3vw, 2.35rem);
        line-height: 1;
        letter-spacing: -0.04em;
        font-weight: 800;
    }

    .operations-status {
        display: flex;
        gap: 18px;
        position: relative;
        z-index: 1;
        color: var(--mist);
        font-size: 0.66rem;
    }

    .operations-status span {
        display: flex;
        flex-direction: column;
        gap: 4px;
    }

    .operations-status b {
        color: var(--porcelain);
        font-size: 0.75rem;
    }

    .operations-status .active {
        color: var(--green);
    }

    .login-header {
        text-align: center;
        margin-bottom: 18px;
    }
    .login-header h2 {
        margin: 0;
        font-size: 1.25rem;
        font-weight: 800;
        color: var(--porcelain);
        letter-spacing: -0.02em;
    }
    .login-header p {
        margin: 4px 0 0 0;
        color: var(--mist);
        font-size: 0.68rem;
    }

    div[data-testid="stButton"] button[kind="tertiary"] {
        color: var(--mist) !important;
        font-size: 0.82rem !important;
        font-weight: 700 !important;
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
    }
    div[data-testid="stButton"] button[kind="tertiary"]:hover {
        color: var(--porcelain) !important;
        background: transparent !important;
        box-shadow: none !important;
        transform: none !important;
    }

    .stTabs [data-baseweb="tab-list"] {
        gap: 0;
        background: transparent;
        padding: 0 0 8px 0;
        border-radius: 0;
        border-bottom: 1px solid var(--line);
        margin-bottom: 16px;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 0;
        padding: 12px 18px;
        color: var(--mist);
        font-weight: 600;
        transition: all 0.2s ease;
        border-bottom: 2px solid transparent;
    }
    .stTabs [aria-selected="true"] {
        background: transparent !important;
        color: var(--porcelain) !important;
        border: 0 !important;
        border-bottom: 2px solid var(--scarlet) !important;
    }
    .stTabs [role="tabpanel"] {
        animation: patrol-panel-arrive 180ms cubic-bezier(0.16, 1, 0.3, 1) both;
    }

    div[data-testid="stForm"], div[data-testid="stMetric"] {
        background: rgba(13, 27, 45, 0.92);
        border: 1px solid var(--line);
        border-radius: 4px;
        padding: 20px;
        box-shadow: 0 14px 34px rgba(0, 0, 0, 0.18);
    }

    div[data-testid="stMetric"] {
        position: relative;
        overflow: hidden;
    }

    div[data-testid="stMetric"]::after {
        content: "";
        position: absolute;
        left: 20px;
        right: 20px;
        bottom: 0;
        height: 3px;
        background: var(--cobalt);
    }

    [data-testid="stMetricLabel"] {
        color: var(--mist);
        font-family: "Azeret Mono", monospace;
        text-transform: uppercase;
        letter-spacing: 0.06em;
    }

    [data-testid="stMetricValue"] {
        color: var(--porcelain);
        font-weight: 800;
    }

    .stButton > button:not([kind="tertiary"]),
    div[data-testid="stFormSubmitButton"] > button {
        background: var(--scarlet);
        color: #ffffff;
        border: 1px solid #f07a67;
        border-radius: 3px;
        font-weight: 700;
        letter-spacing: 0.02em;
        transition: background 0.16s ease, transform 0.16s ease;
    }
    .stButton > button:not([kind="tertiary"]):hover,
    div[data-testid="stFormSubmitButton"] > button:hover {
        background: #ef6955;
        transform: translateY(-1px);
        color: #ffffff;
    }

    div[data-testid="stDataFrame"] {
        border: 1px solid var(--line);
        border-radius: 4px;
        overflow: hidden;
    }

    .loading-skeleton {
        display: grid;
        align-content: start;
        gap: 12px;
        min-height: 9rem;
        padding: 18px;
        border: 1px solid var(--line);
        border-radius: 4px;
        background: rgba(13, 27, 45, 0.72);
    }

    .loading-skeleton__line {
        display: block;
        height: 13px;
        border-radius: 2px;
        background: linear-gradient(
            90deg,
            rgba(49, 81, 107, 0.35) 20%,
            rgba(91, 145, 197, 0.48) 48%,
            rgba(49, 81, 107, 0.35) 76%
        );
        background-size: 200% 100%;
        animation: patrol-skeleton-shimmer 1.2s ease-in-out infinite;
    }

    .loading-skeleton__line:nth-child(3) { width: 82%; }
    .loading-skeleton__line:nth-child(4) { width: 56%; }

    .loading-skeleton__sr-only {
        position: absolute;
        width: 1px;
        height: 1px;
        padding: 0;
        margin: -1px;
        overflow: hidden;
        clip: rect(0, 0, 0, 0);
        white-space: nowrap;
        border: 0;
    }

    .st-key-scan_output {
        min-height: 9rem;
    }

    div[data-testid="stImage"] {
        display: grid;
        min-height: clamp(16rem, 36vw, 24rem);
        place-items: center;
    }

    div[data-testid="stImage"] img {
        max-height: 55vh;
        object-fit: contain;
    }

    [data-testid="stFileUploader"],
    [data-testid="stCameraInput"] {
        border: 1px dashed var(--line);
        border-radius: 4px;
        background: rgba(17, 36, 58, 0.45);
        padding: 12px;
    }

    .stTextInput input,
    .stTextArea textarea,
    .stSelectbox [data-baseweb="select"] > div {
        background: rgba(7, 17, 31, 0.92) !important;
        border-color: var(--line) !important;
        border-radius: 3px !important;
        color: var(--porcelain) !important;
    }

    [role="radiogroup"] label {
        background: rgba(17, 36, 58, 0.48);
        border: 1px solid var(--line);
        border-radius: 3px;
        padding: 8px 12px;
    }

    .stAlert {
        border-radius: 3px;
    }

    hr {
        border-color: var(--line);
    }

    @media (max-width: 760px) {
        .operations-header {
            align-items: flex-start;
            min-height: 92px;
            padding: 16px;
        }
        .operations-mark {
            width: 48px;
            height: 48px;
        }
        .operations-mark::before {
            width: 32px;
            height: 32px;
            border-width: 4px;
        }
        .operations-status {
            display: none;
        }
        .block-container {
            padding-left: 1rem;
            padding-right: 1rem;
        }
        .stTabs [data-baseweb="tab-list"] {
            flex-wrap: nowrap;
            overflow-x: auto;
            scrollbar-width: thin;
        }
        .stTabs [data-baseweb="tab"] {
            min-height: 44px;
            padding: 10px 12px;
            white-space: nowrap;
        }
        div[data-testid="stForm"] {
            padding: 16px;
        }
        div[data-testid="stImage"] {
            min-height: clamp(14rem, 54vw, 21rem);
        }
        div[data-testid="stImage"] img {
            max-height: 50vh;
        }
        .patrol-arrival {
            height: 34px;
            margin-top: -5px;
        }
        .patrol-arrival__vehicle {
            width: 50px;
            height: 30px;
        }
    }

    @media (max-width: 480px) {
        .operations-header {
            padding: 12px;
        }
        .operations-brand {
            gap: 10px;
        }
        .operations-name {
            font-size: clamp(1.35rem, 7vw, 1.8rem);
            line-height: 1.08;
        }
        .stTabs [data-baseweb="tab"] {
            padding: 9px 10px;
        }
        [role="radiogroup"] {
            flex-wrap: wrap;
        }
    }

    @media (prefers-reduced-motion: reduce) {
        * {
            transition-duration: 0.01ms !important;
            animation-duration: 0.01ms !important;
        }
        .patrol-wallpaper__route--active,
        .patrol-wallpaper__station--active,
        .patrol-wallpaper__beam {
            animation: none !important;
        }
        .patrol-arrival--intro .patrol-arrival__vehicle {
            animation: none !important;
            opacity: 1;
            transform: translateX(-50%);
        }
        .loading-skeleton__line {
            animation: none !important;
            background-position: 0 0;
        }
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
TABLE_PAGE_SIZE = 50


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 240_000)
    return "pbkdf2_sha256$240000$" + base64.urlsafe_b64encode(salt).decode("ascii").rstrip("=") + "$" + base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def verify_password(password: str, stored: str) -> bool:
    if not stored:
        return False
    if stored.startswith("pbkdf2_sha256$"):
        try:
            _, iterations_text, salt_text, digest_text = stored.split("$", 3)
            iterations = int(iterations_text)
            salt = base64.urlsafe_b64decode(salt_text + "=" * (-len(salt_text) % 4))
            expected = base64.urlsafe_b64decode(digest_text + "=" * (-len(digest_text) % 4))
            actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
            return hmac.compare_digest(actual, expected)
        except (ValueError, binascii.Error):
            return False
    return hmac.compare_digest(hashlib.sha256(password.encode("utf-8")).hexdigest(), stored)


def fetch_dataframe(query: str, params=()):
    def load():
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            cur.execute(query, params)
            rows = cur.fetchall()
            columns = [desc[0] for desc in cur.description] if cur.description else []
            return pd.DataFrame(rows, columns=columns)
        finally:
            conn.close()

    return cached_dataframe(query, params, load)


def fetch_paginated_dataframe(query: str, params=(), page: int = 0, page_size: int = TABLE_PAGE_SIZE):
    page = max(0, int(page))
    page_size = min(200, max(1, int(page_size)))
    order_position = query.upper().rfind("ORDER BY")
    count_source = query[:order_position] if order_position >= 0 else query
    count_df = fetch_dataframe(
        f"SELECT COUNT(*) AS total FROM ({count_source}) AS paginated_records",
        params,
    )
    total = int(count_df.iloc[0]["total"]) if not count_df.empty else 0
    page = min(page, max(0, (total - 1) // page_size))
    page_query = f"{query} LIMIT {ph()} OFFSET {ph()}"
    page_df = fetch_dataframe(
        page_query,
        tuple(params) + (page_size, page * page_size),
    )
    return page_df, total


def render_loading_skeleton(placeholder, label: str, rows: int = 4):
    safe_label = html.escape(label, quote=True)
    line_count = min(8, max(2, int(rows)))
    skeleton_lines = "\n".join(
        '<span class="loading-skeleton__line" aria-hidden="true"></span>'
        for _ in range(line_count)
    )
    placeholder.markdown(
        f"""
        <div class="loading-skeleton" role="status" aria-busy="true" aria-label="{safe_label}">
            <span class="loading-skeleton__sr-only">{safe_label}</span>
            {skeleton_lines}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_pagination_controls(total: int, state_key: str, page_size: int = TABLE_PAGE_SIZE):
    if total <= 0:
        return
    page_count = max(1, (total + page_size - 1) // page_size)
    page = min(max(0, int(st.session_state.get(state_key, 0))), page_count - 1)
    st.session_state[state_key] = page
    previous_col, caption_col, next_col = st.columns([1, 2, 1])
    with previous_col:
        if st.button(
            "Previous",
            disabled=page == 0,
            key=f"{state_key}_previous",
            use_container_width=True,
        ):
            st.session_state[state_key] = page - 1
            st.session_state[f"{state_key}_loading"] = True
            st.rerun()
    with caption_col:
        st.caption(f"Page {page + 1} of {page_count} · {total:,} records")
    with next_col:
        if st.button(
            "Next",
            disabled=page >= page_count - 1,
            key=f"{state_key}_next",
            use_container_width=True,
        ):
            st.session_state[state_key] = page + 1
            st.session_state[f"{state_key}_loading"] = True
            st.rerun()


def commit_database_change(conn):
    conn.commit()
    invalidate_query_cache()


def get_brevo_credentials():
    api_key = None
    sender_email = None
    try:
        api_key = st.secrets.get("BREVO_API_KEY")
        sender_email = st.secrets.get("BREVO_SENDER_EMAIL")
    except Exception:
        pass
    api_key = str(api_key).strip() if api_key else os.getenv("BREVO_API_KEY")
    sender_email = str(sender_email).strip() if sender_email else os.getenv("BREVO_SENDER_EMAIL")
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
    otp_code = f"{secrets.randbelow(900000) + 100000}"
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
    commit_database_change(conn)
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
                    el.innerHTML = "Ready to resend. Use <strong style='color:#56b98b;'>Resend OTP</strong> below.";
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


reader = None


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
    <div class="operations-header">
        <div class="operations-brand">
            <div class="operations-mark"></div>
            <div>
                <div class="operations-eyebrow">ANPR Operations Desk</div>
                <h1 class="operations-name">AutoPlate Patrol</h1>
            </div>
        </div>
        <div class="operations-status">
            <span>Engine <b class="active">● Active</b></span>
            <span>Mode <b>Recognition</b></span>
            <span>Registry <b>Connected</b></span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

patrol_intro = "patrol_intro_shown" not in st.session_state
st.session_state.patrol_intro_shown = True
patrol_arrival_class = "patrol-arrival--intro" if patrol_intro else ""
st.markdown(
    f"""
    <div class="patrol-arrival {patrol_arrival_class}" aria-hidden="true">
        <svg class="patrol-arrival__vehicle" viewBox="0 0 112 56" role="presentation">
            <path d="M10 35 18 32 27 20Q30 16 37 16H72Q78 16 83 21L94 31 103 34Q107 35 107 40V44H7V39Q7 36 10 35Z" fill="#edf5f7"/>
            <path d="m29 22 4-5h19v13H24z" fill="#4d82db"/>
            <path d="M55 17h17q5 0 9 5l7 8H55z" fill="#31516b"/>
            <path d="M54 17v14M22 33h72" fill="none" stroke="#0a1728" stroke-width="2"/>
            <path d="M41 32v10M72 32v10" stroke="#0a1728" stroke-width="1.5"/>
            <rect x="45" y="12" width="23" height="4" rx="1" fill="#edf5f7"/>
            <rect x="46" y="10" width="10" height="3" rx="1" fill="#e05a47"/>
            <rect x="57" y="10" width="10" height="3" rx="1" fill="#4d82db"/>
            <path d="M8 36h5M102 36h4" stroke="#e7b85b" stroke-width="2" stroke-linecap="round"/>
            <circle cx="27" cy="43" r="7" fill="#07111f"/>
            <circle cx="27" cy="43" r="3" fill="#aebdc8"/>
            <circle cx="85" cy="43" r="7" fill="#07111f"/>
            <circle cx="85" cy="43" r="3" fill="#aebdc8"/>
        </svg>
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
                        <h2>Officer Sign In</h2>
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

                    if user and verify_password(p_in, user[3]):
                        if not str(user[3]).startswith("pbkdf2_sha256$"):
                            cur = conn.cursor()
                            cur.execute(
                                f"UPDATE users SET password = {ph()} WHERE username = {ph()}",
                                (hash_password(p_in), user[0]),
                            )
                            commit_database_change(conn)
                        conn.close()
                        st.session_state.logged_in = True
                        st.session_state.username = user[0]
                        st.session_state.role = user[1]
                        st.session_state.full_name = user[2]
                        st.session_state.auth_mode = "login"
                        st.session_state.otp_step = "email"
                        st.rerun()
                    else:
                        conn.close()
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
                        <h2>Recover Username</h2>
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
                            <h2>Verify OTP</h2>
                            <p>A 6-digit OTP was sent to <strong>{html.escape(st.session_state.reset_email)}</strong></p>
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
                            elif not hmac.compare_digest(str(otp_input.strip()), str(otp_row[1])):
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
                                commit_database_change(conn)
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

st.markdown(
    """
    <div class="patrol-wallpaper" aria-hidden="true">
        <svg class="patrol-wallpaper__routes" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">
            <path class="patrol-wallpaper__route" d="M-90 160H250L380 290H650L790 150H1110L1280 320H1530" />
            <path class="patrol-wallpaper__route" d="M-100 690H230L390 530H600L760 690H990L1140 540H1510" />
            <path class="patrol-wallpaper__route" d="M190 -80V210L340 360V610L210 740V990" />
            <path class="patrol-wallpaper__route" d="M1160 -100V170L1020 310V540L1200 720V1000" />
            <path class="patrol-wallpaper__route patrol-wallpaper__route--active" d="M-80 420H310L470 260H820L960 400H1210L1530 80" />
            <path class="patrol-wallpaper__route patrol-wallpaper__route--active" d="M80 980V740L250 570H510L650 430H910L1080 260H1470" />
            <circle class="patrol-wallpaper__station" cx="310" cy="420" r="5" />
            <circle class="patrol-wallpaper__station" cx="820" cy="260" r="5" />
            <circle class="patrol-wallpaper__station patrol-wallpaper__station--active" cx="960" cy="400" r="5" />
            <circle class="patrol-wallpaper__station" cx="510" cy="570" r="5" />
            <circle class="patrol-wallpaper__station patrol-wallpaper__station--active" cx="1080" cy="260" r="5" />
        </svg>
        <div class="patrol-wallpaper__beam"></div>
    </div>
    """,
    unsafe_allow_html=True,
)


# ==========================================
# SIDEBAR (SHOWN AFTER LOGIN)
# ==========================================
with st.sidebar:
    st.header("Access Control")
    st.caption(f"Database: {db_label}")
    st.caption(
        "Redis cache: configured" if is_redis_configured() else "Redis cache: off"
    )
    st.text(f"Logged in as: {st.session_state.username} ({st.session_state.role})")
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
        "Scan Vehicle",
        "Wanted Registry",
        "Audit Reports",
        "Staff",
    ])
else:
    tab_scan, tab_history = st.tabs([
        "Scan Vehicle",
        "Search History",
    ])


# ------------------------------------------
# TAB: SCAN VEHICLE IMAGE (ALL ROLES)
# ------------------------------------------
with tab_scan:
    st.subheader("Automated License Plate Detection")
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

    image = Image.open(image_source).convert("RGB") if image_source is not None else None
    if image is not None and input_mode == "📁 Upload Image":
        st.image(image, caption="Uploaded Vehicle Image", use_container_width=True)

    scan_requested = image is not None and st.button(
        "Scan License Plate",
        use_container_width=True,
    )
    with st.container(key="scan_output"):
        scan_output = st.empty()
        if not scan_requested:
            if image is None:
                scan_output.info(
                    "Upload a vehicle photo or capture a plate with the camera to begin a scan."
                )
            else:
                scan_output.caption(
                    "Your scan result and registry match will appear here after scanning."
                )
        else:
            render_loading_skeleton(scan_output, "Reading the plate and checking the registry")
            with st.spinner("Running OCR Engine..."):
                img_np = np.array(image)
                gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
                if reader is None:
                    reader = load_ocr()
                results = reader.readtext(gray)
                detected_texts = [
                    res[1].upper().strip() for res in results if res[2] > 0.3
                ]

            if detected_texts:
                detected_text = " ".join(detected_texts)
                with scan_output.container():
                    st.text(f"Detected Text: {detected_text}")
                    with st.status(
                        "Checking the wanted registry and saving this scan...",
                        expanded=False,
                    ) as save_status:
                        conn = get_db_connection()
                        try:
                            cur = conn.cursor()
                            matched_record = None
                            clean_detected = normalize_plate(detected_text)
                            if 3 <= len(clean_detected) <= 40:
                                candidates = sorted(
                                    {
                                        clean_detected[start:start + length]
                                        for length in range(3, len(clean_detected) + 1)
                                        for start in range(len(clean_detected) - length + 1)
                                    },
                                    key=lambda candidate: (-len(candidate), candidate),
                                )
                                if candidates:
                                    placeholders = ", ".join(ph() for _ in candidates)
                                    cur.execute(
                                        f"""
                                        SELECT plate_number, vehicle_type, vehicle_model, vehicle_color,
                                               engine_number, chassis_number, owner_name, fir_number, status
                                        FROM stolen_vehicles
                                        WHERE normalized_plate IN ({placeholders})
                                        ORDER BY LENGTH(normalized_plate) DESC
                                        LIMIT 1
                                        """,
                                        tuple(candidates),
                                    )
                                    matched_record = cur.fetchone()
                            elif len(clean_detected) > 40:
                                cur.execute(
                                    f"""
                                    SELECT plate_number, vehicle_type, vehicle_model, vehicle_color,
                                           engine_number, chassis_number, owner_name, fir_number, status
                                    FROM stolen_vehicles
                                    WHERE normalized_plate <> ''
                                      AND {ph()} LIKE '%' || normalized_plate || '%'
                                    ORDER BY LENGTH(normalized_plate) DESC
                                    LIMIT 1
                                    """,
                                    (clean_detected,),
                                )
                                matched_record = cur.fetchone()

                            logged_plate = matched_record[0] if matched_record else detected_text
                            scan_status = (
                                (matched_record[8] or "WANTED")
                                if matched_record
                                else "NOT WANTED"
                            )
                            scan_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                            cur.execute(
                                f"""
                                INSERT INTO scan_logs (username, plate_number, status, scanned_at)
                                VALUES ({ph()}, {ph()}, {ph()}, {ph()})
                                """,
                                (
                                    st.session_state.username,
                                    logged_plate,
                                    scan_status,
                                    scan_time,
                                ),
                            )
                            commit_database_change(conn)
                        except Exception:
                            conn.rollback()
                            save_status.update(
                                label="Could not save this scan to the audit log.",
                                state="error",
                            )
                            raise
                        finally:
                            conn.close()

                        save_status.update(
                            label="Scan saved to the audit log.",
                            state="complete",
                        )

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
                scan_output.warning(
                    "No license plate text detected. Try a clearer angle or better lighting."
                )


# ------------------------------------------
# STAFF ONLY: MY SEARCH HISTORY
# ------------------------------------------
if st.session_state.role != "ADMIN":
    with tab_history:
        st.subheader("My Vehicle Search History")
        with st.form("history_search_form"):
            st.text_input(
                "Filter by plate or status",
                key="history_search_input",
                placeholder="Enter a plate number or status",
            )
            history_search_submitted = st.form_submit_button("Apply filter")

        if history_search_submitted:
            st.session_state.history_search_query = st.session_state.history_search_input.strip()
            st.session_state.history_page = 0

        history_search = st.session_state.get("history_search_query", "")
        history_where = f"WHERE username = {ph()}"
        history_params = [st.session_state.username]
        if history_search:
            history_where += (
                f" AND (plate_number LIKE {ph()} OR status LIKE {ph()})"
            )
            history_params.extend([f"%{history_search}%", f"%{history_search}%"])

        history_query = (
            f"""
            SELECT plate_number AS "Plate Number",
                   status AS "Status",
                   scanned_at AS "Date & Time"
            FROM scan_logs
            {history_where}
            ORDER BY id DESC
            """
        )
        history_params = tuple(history_params)
        history_page = st.session_state.get("history_page", 0)
        history_page_loading = bool(st.session_state.pop("history_page_loading", False))
        history_show_loading = (
            history_search_submitted
            or history_page_loading
            or not st.session_state.get("_history_table_loaded", False)
        )
        history_loading_slot = st.empty()
        if history_show_loading:
            render_loading_skeleton(
                history_loading_slot,
                "Loading your scan history",
                rows=5,
            )
        df_history, history_total = fetch_paginated_dataframe(
            history_query,
            history_params,
            history_page,
        )
        if history_show_loading:
            history_loading_slot.empty()
        st.session_state["_history_table_loaded"] = True

        if df_history.empty:
            if history_search:
                st.info(
                    "No scan records match that filter. Try a different plate or status."
                )
            else:
                st.info(
                    "No scans yet. Open the Scan Vehicle tab to check a plate; "
                    "completed scans will appear here."
                )
        else:
            history_metrics = fetch_dataframe(
                f"""
                SELECT COUNT(*) AS total_checked,
                       SUM(CASE WHEN status = 'NOT WANTED' THEN 1 ELSE 0 END) AS total_not_wanted
                FROM scan_logs
                {history_where}
                """,
                history_params,
            ).iloc[0]
            total_checked = int(history_metrics["total_checked"] or 0)
            total_not_wanted = int(history_metrics["total_not_wanted"] or 0)
            total_wanted = total_checked - total_not_wanted

            c1, c2, c3 = st.columns(3)
            c1.metric("Total Vehicles Checked", total_checked)
            c2.metric("Wanted / Flagged", total_wanted)
            c3.metric("Not Wanted (Clean)", total_not_wanted)

            st.dataframe(df_history, use_container_width=True)
            render_pagination_controls(history_total, "history_page")


# ------------------------------------------
# ADMIN ONLY TABS
# ------------------------------------------
if st.session_state.role == "ADMIN":
    with tab_register:
        st.subheader("Register Wanted / Stolen Vehicle")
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
                    save_status = None
                    try:
                        with st.status("Saving wanted vehicle record...", expanded=False) as save_status:
                            cur.execute(
                                f"""
                                INSERT INTO stolen_vehicles
                                (plate_number, normalized_plate, vehicle_type, vehicle_model, vehicle_color,
                                 engine_number, chassis_number, owner_name, fir_number, status)
                                VALUES ({ph()}, {ph()}, {ph()}, {ph()}, {ph()}, {ph()}, {ph()}, {ph()}, {ph()}, {ph()})
                                """,
                                (
                                    clean_plate,
                                    normalize_plate(clean_plate),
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
                            commit_database_change(conn)
                            save_status.update(
                                label="Vehicle registered successfully.",
                                state="complete",
                            )
                    except Exception as e:
                        conn.rollback()
                        if save_status is not None:
                            save_status.update(
                                label="Vehicle record was not saved.",
                                state="error",
                            )
                        if is_unique_violation(e):
                            st.error("This Plate Number is already registered.")
                        else:
                            st.error(f"Database error: {e}")
                    finally:
                        conn.close()

    with tab_audit:
        st.subheader("Wanted Vehicle Registry & Audit Report")
        with st.form("registry_search_form"):
            st.text_input(
                "Search plate, owner, or FIR",
                key="registry_search_input",
                placeholder="Type a plate, owner name, or FIR reference",
            )
            registry_search_submitted = st.form_submit_button("Apply filter")

        if registry_search_submitted:
            st.session_state.registry_search_query = st.session_state.registry_search_input.strip()
            st.session_state.registry_page = 0
            st.session_state.pop("registry_export_csv", None)

        registry_search = st.session_state.get("registry_search_query", "")
        registry_where = ""
        registry_params = ()
        if registry_search:
            registry_where = (
                f" WHERE plate_number LIKE {ph()} "
                f"OR owner_name LIKE {ph()} OR fir_number LIKE {ph()}"
            )
            registry_params = (
                f"%{registry_search}%",
                f"%{registry_search}%",
                f"%{registry_search}%",
            )
        registry_query = (
            "SELECT id, plate_number, vehicle_type, vehicle_model, vehicle_color, "
            "engine_number, chassis_number, owner_name, fir_number, status "
            "FROM stolen_vehicles"
            + registry_where
            + " ORDER BY id DESC"
        )
        registry_page = st.session_state.get("registry_page", 0)
        registry_page_loading = bool(st.session_state.pop("registry_page_loading", False))
        registry_show_loading = (
            registry_search_submitted
            or registry_page_loading
            or not st.session_state.get("_registry_table_loaded", False)
        )
        registry_loading_slot = st.empty()
        if registry_show_loading:
            render_loading_skeleton(
                registry_loading_slot,
                "Loading wanted vehicle records",
                rows=5,
            )
        df_vehicles, vehicle_total = fetch_paginated_dataframe(
            registry_query,
            registry_params,
            registry_page,
        )
        if registry_show_loading:
            registry_loading_slot.empty()
        st.session_state["_registry_table_loaded"] = True

        if df_vehicles.empty:
            if registry_search:
                st.info(
                    "No registry records match that search. Adjust or clear the filter to see more."
                )
            else:
                st.info(
                    "The wanted registry is empty. Use the registration form above "
                    "to add a vehicle."
                )
        else:
            st.dataframe(df_vehicles, use_container_width=True)
            render_pagination_controls(vehicle_total, "registry_page")

        with st.form("prepare_registry_export_form"):
            prepare_export = st.form_submit_button("Prepare full filtered CSV export")
        if prepare_export:
            export_df = fetch_dataframe(registry_query, registry_params)
            st.session_state.registry_export_csv = export_df.to_csv(index=False).encode("utf-8")
        if st.session_state.get("registry_export_csv"):
            st.download_button(
                label="📥 Download Audit Report (CSV)",
                data=st.session_state.registry_export_csv,
                file_name="autoplate_audit_report.csv",
                mime="text/csv",
                use_container_width=True,
            )

        st.markdown("---")
        st.subheader("All Staff Scan Logs")
        with st.form("scan_logs_search_form"):
            st.text_input(
                "Search scan logs",
                key="scan_logs_search_input",
                placeholder="Filter by staff username, plate, or status",
            )
            logs_search_submitted = st.form_submit_button("Apply log filter")

        if logs_search_submitted:
            st.session_state.scan_logs_search_query = st.session_state.scan_logs_search_input.strip()
            st.session_state.scan_logs_page = 0

        logs_search = st.session_state.get("scan_logs_search_query", "")
        logs_where = ""
        logs_params = ()
        if logs_search:
            logs_where = (
                f" WHERE username LIKE {ph()} "
                f"OR plate_number LIKE {ph()} OR status LIKE {ph()}"
            )
            logs_params = (
                f"%{logs_search}%",
                f"%{logs_search}%",
                f"%{logs_search}%",
            )
        logs_query = (
            """
            SELECT id, username AS "Staff Username",
                   plate_number AS "Plate Number",
                   status AS "Status",
                   scanned_at AS "Date & Time"
            FROM scan_logs
            """
            + logs_where
            + " ORDER BY id DESC"
        )
        logs_page = st.session_state.get("scan_logs_page", 0)
        logs_page_loading = bool(st.session_state.pop("scan_logs_page_loading", False))
        logs_show_loading = (
            logs_search_submitted
            or logs_page_loading
            or not st.session_state.get("_scan_logs_table_loaded", False)
        )
        logs_loading_slot = st.empty()
        if logs_show_loading:
            render_loading_skeleton(
                logs_loading_slot,
                "Loading scan audit logs",
                rows=5,
            )
        df_logs, logs_total = fetch_paginated_dataframe(
            logs_query,
            logs_params,
            logs_page,
        )
        if logs_show_loading:
            logs_loading_slot.empty()
        st.session_state["_scan_logs_table_loaded"] = True
        if df_logs.empty:
            if logs_search:
                st.info(
                    "No scan logs match that search. Try another username, plate, or status."
                )
            else:
                st.info(
                    "No scans have been logged yet. Completed plate checks will appear here."
                )
        else:
            st.dataframe(df_logs, use_container_width=True)
            render_pagination_controls(logs_total, "scan_logs_page")

        st.markdown("---")
        st.subheader("Encrypted Database Backup")
        st.caption(
            "The backup contains vehicle records, staff account hashes, and scan logs. "
            "It excludes active password-reset codes. Keep the download and passphrase secure."
        )
        if not use_postgres():
            st.warning(
                "SQLite on the Streamlit host may be ephemeral. Configure DATABASE_URL "
                "with a managed PostgreSQL database to preserve records across redeployments."
            )
        backup_password = st.text_input(
            "Backup passphrase (at least 14 characters)",
            type="password",
            key="backup_passphrase",
        )
        backup_confirmation = st.text_input(
            "Confirm backup passphrase",
            type="password",
            key="backup_passphrase_confirmation",
        )
        if st.button("Create Encrypted Backup", key="create_encrypted_backup"):
            if len(backup_password) < 14:
                st.error("Use a backup passphrase with at least 14 characters.")
                st.session_state.pop("encrypted_backup_data", None)
            elif backup_password != backup_confirmation:
                st.error("The backup passphrases do not match.")
                st.session_state.pop("encrypted_backup_data", None)
            else:
                try:
                    st.session_state.encrypted_backup_data = create_encrypted_backup(
                        get_db_connection,
                        backup_password,
                    )
                    st.session_state.encrypted_backup_name = (
                        f"autoplate-backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}.apbackup"
                    )
                    st.success("Encrypted backup created. Download it and store it securely.")
                except Exception as exc:
                    st.session_state.pop("encrypted_backup_data", None)
                    st.error(f"Backup failed: {exc}")

        if st.session_state.get("encrypted_backup_data"):
            st.download_button(
                "Download Encrypted Backup",
                data=st.session_state.encrypted_backup_data,
                file_name=st.session_state.encrypted_backup_name,
                mime="application/octet-stream",
                key="download_encrypted_backup",
            )

    with tab_staff:
        st.subheader("Staff Management")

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
                elif not is_valid_username(new_user.strip()):
                    st.warning(
                        "Username must be 3–20 characters and contain only letters, "
                        "numbers, underscores, or periods."
                    )
                else:
                    conn = get_db_connection()
                    cur = conn.cursor()
                    save_status = None
                    try:
                        with st.status("Creating staff account...", expanded=False) as save_status:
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
                            commit_database_change(conn)
                            save_status.update(
                                label="Staff account created successfully.",
                                state="complete",
                            )
                    except Exception as e:
                        conn.rollback()
                        if save_status is not None:
                            save_status.update(
                                label="Staff account was not created.",
                                state="error",
                            )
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
        else:
            st.info("No staff accounts are registered yet. Create one using the form above.")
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
                        save_status = None
                        try:
                            with st.status("Saving account changes...", expanded=False) as save_status:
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
                                commit_database_change(conn)
                                save_status.update(
                                    label="Account updated successfully.",
                                    state="complete",
                                )
                        except Exception as e:
                            conn.rollback()
                            if save_status is not None:
                                save_status.update(
                                    label="Account changes were not saved.",
                                    state="error",
                                )
                            if is_unique_violation(e):
                                st.error("This Email Address is already used by another account.")
                            else:
                                st.error(f"Database error: {e}")
                        finally:
                            conn.close()
            
