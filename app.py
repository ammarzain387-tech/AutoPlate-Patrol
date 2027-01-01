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

                    # Save scan history log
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
    # TAB: REGISTER WANTED VEHICLE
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

    # TAB: AUDIT REPORTS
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

    # TAB: STAFF MANAGEMENT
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
