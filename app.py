import hashlib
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
# SECURITY & HASHING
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


# ==========================================
# SIDEBAR: ACCESS CONTROL
# ==========================================
with st.sidebar:
    st.header("🔒 Access Control")
    db_label = "PostgreSQL (Persistent)" if use_postgres() else "SQLite (Local/Ephemeral)"
    st.caption(f"Database: {db_label}")

    if not st.session_state.logged_in:
        login_mode = st.radio("Select Option", ["Login", "Reset Password"])

        if login_mode == "Login":
            u_in = st.text_input("Username")
            p_in = st.text_input("Password", type="password")
            if st.button("Login", use_container_width=True):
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
                    st.rerun()
                else:
                    st.error("Invalid username or password.")
        else:
            st.subheader("Belt ID Verification")
            r_user = st.text_input("Username", key="reset_u")
            r_belt = st.text_input("Belt / ID Number", key="reset_b")
            r_new_pass = st.text_input("New Password", type="password", key="reset_p")
            if st.button("Update Password", use_container_width=True):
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
                    st.success("Password updated! You can now log in.")
                else:
                    st.error("Invalid Username / Belt ID or empty password.")
                conn.close()
    else:
        st.success(f"Logged in as: **{st.session_state.username}** ({st.session_state.role})")
        if st.button("Logout", use_container_width=True):
            st.session_state.logged_in = False
            st.session_state.username = ""
            st.session_state.role = ""
            st.session_state.full_name = ""
            st.rerun()


# ==========================================
# UNIVERSAL HEADER BANNER
# ==========================================
st.markdown(
    """
    <div style="padding:10px 0 5px 0;">
        <h1>🚔 AUTOPLATE PATROL — ANPR COMMAND CENTER</h1>
        <p style="color:gray;">AUTOMATED STOLEN & WANTED VEHICLE RECOGNITION SYSTEM</p>
    </div>
    """,
    unsafe_allow_html=True,
)
st.markdown("---")

if not st.session_state.logged_in:
    st.info("Please log in from the sidebar to access the ANPR Command Center.")
    st.stop()

if st.session_state.role == "ADMIN":
    tab1, tab2, tab3, tab4 = st.tabs([
        "🔍 Scan Vehicle Image",
        "📝 Register Wanted Vehicle",
        "📊 Audit Reports",
        "👥 Staff Management",
    ])
else:
    tab1, tab2, tab3 = st.tabs([
        "🔍 Scan Vehicle Image",
        "📝 Register Wanted Vehicle",
        "📊 Audit Reports",
    ])

# ------------------------------------------
# TAB 1: SCAN VEHICLE IMAGE (UPLOAD OR LIVE CAMERA)
# ------------------------------------------
with tab1:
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
                    cur.execute("SELECT * FROM stolen_vehicles")
                    all_records = cur.fetchall()
                    conn.close()

                    matched_record = None
                    clean_detected = detected_text.replace(" ", "").replace("-", "")
                    for rec in all_records:
                        clean_plate = (rec[1] or "").upper().replace(" ", "").replace("-", "")
                        if clean_plate and clean_plate in clean_detected:
                            matched_record = rec
                            break

                    if matched_record:
                        st.error("🚨 ALERT: STOLEN / WANTED VEHICLE DETECTED!")
                        st.write(f"**Plate Number:** {matched_record[1]}")
                        st.write(f"**Model:** {matched_record[2]}")
                        st.write(f"**Color:** {matched_record[3]}")
                        st.write(f"**Engine No:** {matched_record[4]}")
                        st.write(f"**Chassis No:** {matched_record[5]}")
                        st.write(f"**Owner:** {matched_record[6]}")
                        st.write(f"**FIR Reference:** {matched_record[7]}")
                    else:
                        st.success("✅ Vehicle status clean (not found in wanted registry).")
                else:
                    st.warning("No license plate text detected. Try a clearer angle or better lighting.")

# ------------------------------------------
