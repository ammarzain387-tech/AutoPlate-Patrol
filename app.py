import streamlit as st
import sqlite3
import hashlib
import pandas as pd
import numpy as np
import cv2
import easyocr
from PIL import Image

# ==========================================
# PAGE CONFIGURATION
# ==========================================
st.set_page_config(
    page_title="AutoPlate Patrol — ANPR Command Center",
    page_icon="🚔",
    layout="wide"
)

# ==========================================
# SECURITY & HASHING
# ==========================================
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

# ==========================================
# DATABASE CONNECTION & INITIALIZATION
# ==========================================
def get_db_connection():
    return sqlite3.connect("stolen_vehicles.db", check_same_thread=False)

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Vehicles Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS stolen_vehicles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plate_number TEXT UNIQUE NOT NULL,
            vehicle_model TEXT,
            vehicle_color TEXT,
            engine_number TEXT,
            chassis_number TEXT,
            owner_name TEXT,
            fir_number TEXT,
            status TEXT DEFAULT 'WANTED'
        )
    """)

    # Safely add missing columns if upgrading an older DB file
    for col_sql in [
        "ALTER TABLE stolen_vehicles ADD COLUMN vehicle_model TEXT",
        "ALTER TABLE stolen_vehicles ADD COLUMN vehicle_color TEXT",
        "ALTER TABLE stolen_vehicles ADD COLUMN engine_number TEXT",
        "ALTER TABLE stolen_vehicles ADD COLUMN chassis_number TEXT",
        "ALTER TABLE stolen_vehicles ADD COLUMN owner_name TEXT",
        "ALTER TABLE stolen_vehicles ADD COLUMN fir_number TEXT",
        "ALTER TABLE stolen_vehicles ADD COLUMN status TEXT DEFAULT 'WANTED'",
    ]:
        try:
            cursor.execute(col_sql)
        except sqlite3.OperationalError:
            pass

    # Users Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            belt_number TEXT,
            email TEXT UNIQUE NOT NULL,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'STAFF'
        )
    """)

    # Default Admin Creation
    cursor.execute("SELECT * FROM users WHERE role = 'ADMIN'")
    if not cursor.fetchone():
        admin_pass = hash_password("Admin@123")
        cursor.execute("""
            INSERT INTO users (full_name, belt_number, email, username, password, role)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            "System Administrator",
            "ADM-001",
            "admin@autoplate.com",
            "admin",
            admin_pass,
            "ADMIN",
        ))

    conn.commit()
    conn.close()

init_db()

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

    if not st.session_state.logged_in:
        login_mode = st.radio("Select Option", ["Login", "Reset Password"])

        if login_mode == "Login":
            u_in = st.text_input("Username")
            p_in = st.text_input("Password", type="password")
            if st.button("Login", use_container_width=True):
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT username, role, full_name, password FROM users WHERE username = ?",
                    (u_in.strip(),)
                )
                user = cursor.fetchone()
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
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT id FROM users WHERE username = ? AND belt_number = ?",
                    (r_user.strip(), r_belt.strip())
                )
                found = cursor.fetchone()
                if found and r_new_pass:
                    cursor.execute(
                        "UPDATE users SET password = ? WHERE id = ?",
                        (hash_password(r_new_pass), found[0])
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
st.markdown("""
    <div style="padding:10px 0 5px 0;">
        <h1>🚔 AUTOPLATE PATROL — ANPR COMMAND CENTER</h1>
        <p style="color:gray;">AUTOMATED STOLEN & WANTED VEHICLE RECOGNITION SYSTEM</p>
    </div>
""", unsafe_allow_html=True)
st.markdown("---")

# ==========================================
# MAIN APPLICATION
# ==========================================
if not st.session_state.logged_in:
    st.info("Please log in from the sidebar to access the ANPR Command Center.")
    st.stop()

if st.session_state.role == "ADMIN":
    tab1, tab2, tab3, tab4 = st.tabs([
        "🔍 Scan Vehicle Image",
        "📝 Register Wanted Vehicle",
        "📊 Audit Reports",
        "👥 Staff Management"
    ])
else:
    tab1, tab2, tab3 = st.tabs([
        "🔍 Scan Vehicle Image",
        "📝 Register Wanted Vehicle",
        "📊 Audit Reports"
    ])

# ------------------------------------------
# TAB 1: SCAN VEHICLE IMAGE (UPLOAD OR LIVE CAMERA)
# ------------------------------------------
with tab1:
    st.subheader("🔍 Automated License Plate Detection")
    input_mode = st.radio(
        "Select Input Source",
        ["📁 Upload Image", "📷 Live Camera"],
        horizontal=True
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
                    cursor = conn.cursor()
                    cursor.execute("SELECT * FROM stolen_vehicles")
                    all_records = cursor.fetchall()
                    conn.close()

                    matched_record = None
                    clean_detected = detected_text.replace(" ", "").replace("-", "")
                    for rec in all_records:
                        clean_plate = rec[1].upper().replace(" ", "").replace("-", "")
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
# TAB 2: REGISTER WANTED VEHICLE
# ------------------------------------------
with tab2:
    st.subheader("📝 Register Wanted Vehicle")
    with st.form("add_veh"):
        p_num = st.text_input("Plate Number (e.g., LEA-1234)").upper()
        v_mod = st.text_input("Vehicle Make & Model")
        v_col = st.text_input("Vehicle Color")
        eng_num = st.text_input("Engine Number")
        chas_num = st.text_input("Chassis Number")
        owner = st.text_input("Owner Name")
        fir = st.text_input("FIR Number")
        sub = st.form_submit_button("Add to Registry")

        if sub:
            if p_num.strip() and fir.strip():
                try:
                    conn = get_db_connection()
                    cursor = conn.cursor()
                    cursor.execute("""
                        INSERT INTO stolen_vehicles
                        (plate_number, vehicle_model, vehicle_color, engine_number, chassis_number, owner_name, fir_number)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (
                        p_num.strip(),
                        v_mod.strip(),
                        v_col.strip(),
                        eng_num.strip(),
                        chas_num.strip(),
                        owner.strip(),
                        fir.strip(),
                    ))
                    conn.commit()
                    conn.close()
                    st.success(f"Vehicle `{p_num.strip()}` registered successfully!")
                except sqlite3.IntegrityError:
                    st.error("Plate number already exists in the registry.")
                except Exception as e:
                    st.error(f"Database Error: {e}")
            else:
                st.error("Plate Number and FIR Number are mandatory.")

    st.markdown("---")
    st.subheader("📑 Blacklisted Vehicles Database")
    conn = get_db_connection()
    df = pd.read_sql_query("SELECT * FROM stolen_vehicles", conn)
    conn.close()
    st.dataframe(df, use_container_width=True)

# ------------------------------------------
# TAB 3: AUDIT REPORTS & EXPORT
# ------------------------------------------
with tab3:
    st.subheader("📊 Audit Reports & Export")
    conn = get_db_connection()
    df_logs = pd.read_sql_query("SELECT * FROM stolen_vehicles", conn)
    conn.close()
    st.dataframe(df_logs, use_container_width=True)
    csv = df_logs.to_csv(index=False).encode("utf-8")
    st.download_button(
        "📥 Export Full Registry (CSV)",
        csv,
        "AutoPlate_Report.csv",
        "text/csv",
    )

# ------------------------------------------
# TAB 4: STAFF MANAGEMENT (ADMIN ONLY)
# ------------------------------------------
if st.session_state.role == "ADMIN":
    with tab4:
        st.subheader("👥 Register New Staff / Duty Officer")
        with st.form("add_user_form"):
            f_name = st.text_input("Full Name")
            b_num = st.text_input("Belt / ID Number")
            u_email = st.text_input("Official Email")
            u_name = st.text_input("Username")
            u_pass = st.text_input("Initial Password", type="password")
            u_role = st.selectbox("Role", ["STAFF", "ADMIN"])
            u_sub = st.form_submit_button("Create User Account")

            if u_sub:
                if u_name.strip() and u_pass and u_email.strip():
                    try:
                        conn = get_db_connection()
                        cursor = conn.cursor()
                        cursor.execute("""
                            INSERT INTO users (full_name, belt_number, email, username, password, role)
                            VALUES (?, ?, ?, ?, ?, ?)
                        """, (
                            f_name.strip(),
                            b_num.strip(),
                            u_email.strip(),
                            u_name.strip(),
                            hash_password(u_pass),
                            u_role,
                        ))
                        conn.commit()
                        conn.close()
                        st.success(f"Account for `{u_name.strip()}` created as {u_role}!")
                    except sqlite3.IntegrityError:
                        st.error("Username or Email already exists.")
                    except Exception as e:
                        st.error(f"Database Error: {e}")
                else:
                    st.error("Username, Email, and Password are required.")

        st.markdown("---")
        st.subheader("📋 Registered System Users")
        conn = get_db_connection()
        df_users = pd.read_sql_query(
            "SELECT id, full_name, belt_number, email, username, role FROM users",
            conn
        )
        conn.close()
        st.dataframe(df_users, use_container_width=True)
