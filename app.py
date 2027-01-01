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
# HELPER: ENSURE VEHICLE TABLE COLUMNS EXIST
# ------------------------------------------
def ensure_vehicle_columns(conn):
    required_columns = [
        ("vehicle_type", "TEXT"),
        ("model", "TEXT"),
        ("color", "TEXT"),
        ("engine_no", "TEXT"),
        ("chassis_no", "TEXT"),
        ("owner_name", "TEXT"),
        ("fir_number", "TEXT"),
    ]
    cur = conn.cursor()
    if use_postgres():
        for col_name, col_type in required_columns:
            cur.execute(
                f"ALTER TABLE stolen_vehicles ADD COLUMN IF NOT EXISTS {col_name} {col_type}"
            )
    else:
        cur.execute("PRAGMA table_info(stolen_vehicles)")
        existing_cols = {row[1] for row in cur.fetchall()}
        for col_name, col_type in required_columns:
            if col_name not in existing_cols:
                cur.execute(
                    f"ALTER TABLE stolen_vehicles ADD COLUMN {col_name} {col_type}"
                )
    conn.commit()


# ------------------------------------------
# TAB 2: REGISTER WANTED VEHICLE
# ------------------------------------------
with tab2:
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
            model = st.text_input("Vehicle Model (e.g., Honda CD 70, Suzuki Alto, Hino Truck)")
            color = st.text_input("Color (e.g., Black, White, Silver, Red)")
        with col2:
            engine_no = st.text_input("Engine Number")
            chassis_no = st.text_input("Chassis Number")
            owner_name = st.text_input("Owner Name")
            fir_ref = st.text_input("FIR Reference")

        submitted = st.form_submit_button("Register Vehicle", use_container_width=True)
        if submitted:
            clean_plate = plate_no.strip().upper()
            if not clean_plate or not fir_ref.strip():
                st.warning("Plate Number and FIR Reference are required.")
            else:
                conn = get_db_connection()
                try:
                    ensure_vehicle_columns(conn)
                    cur = conn.cursor()
                    cur.execute(
                        f"""
                        INSERT INTO stolen_vehicles
                        (plate_number, vehicle_type, model, color, engine_no, chassis_no, owner_name, fir_number)
                        VALUES ({ph()}, {ph()}, {ph()}, {ph()}, {ph()}, {ph()}, {ph()}, {ph()})
                        """,
                        (
                            clean_plate,
                            vehicle_type,
                            model.strip(),
                            color.strip(),
                            engine_no.strip(),
                            chassis_no.strip(),
                            owner_name.strip(),
                            fir_ref.strip(),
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

# ------------------------------------------
# TAB 4: STAFF MANAGEMENT (ADMIN ONLY)
# ------------------------------------------
if st.session_state.role == "ADMIN":
    with tab4:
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
                                new_email.strip(),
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
