import os
import re
import sqlite3
import streamlit as st

try:
    import psycopg2
except ImportError:
    psycopg2 = None


def get_db_url():
    try:
        secrets_store = st.secrets
        value = secrets_store.get("DATABASE_URL")
        if value:
            value = str(value).strip()
            if value:
                return value
    except Exception:
        pass
    value = os.getenv("DATABASE_URL")
    return value.strip() if value and value.strip() else None


def use_postgres() -> bool:
    return bool(get_db_url()) and psycopg2 is not None


def ph() -> str:
    return "%s" if use_postgres() else "?"


def normalize_plate(value) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


def is_valid_username(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_.]{3,20}", value or ""))


def get_db_connection():
    database_url = get_db_url()
    if database_url and psycopg2 is None:
        raise RuntimeError(
            "DATABASE_URL is configured, but psycopg2 is unavailable. "
            "Install the project's requirements instead of falling back to SQLite."
        )
    if database_url:
        return psycopg2.connect(get_db_url())
    return sqlite3.connect("stolen_vehicles.db", check_same_thread=False)


def get_initial_admin_password():
    try:
        password = st.secrets.get("INITIAL_ADMIN_PASSWORD")
    except Exception:
        password = None
    password = str(password) if password else os.getenv("INITIAL_ADMIN_PASSWORD")
    return password if password and password.strip() else None


def is_unique_violation(exc: Exception) -> bool:
    if isinstance(exc, sqlite3.IntegrityError):
        return True
    if psycopg2 is not None and isinstance(exc, psycopg2.errors.UniqueViolation):
        return True
    return "unique" in str(exc).lower()


def init_db(hash_password_fn):
    conn = get_db_connection()
    cur = conn.cursor()

    if use_postgres():
        cur.execute("""
            CREATE TABLE IF NOT EXISTS stolen_vehicles (
                id SERIAL PRIMARY KEY,
                plate_number TEXT UNIQUE NOT NULL,
                normalized_plate TEXT,
                vehicle_type TEXT,
                vehicle_model TEXT,
                vehicle_color TEXT,
                engine_number TEXT,
                chassis_number TEXT,
                owner_name TEXT,
                fir_number TEXT,
                status TEXT DEFAULT 'WANTED'
            )
        """)
        cur.execute(
            "ALTER TABLE stolen_vehicles ADD COLUMN IF NOT EXISTS vehicle_type TEXT"
        )
        cur.execute(
            "ALTER TABLE stolen_vehicles ADD COLUMN IF NOT EXISTS normalized_plate TEXT"
        )

        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                full_name TEXT NOT NULL,
                belt_number TEXT,
                email TEXT UNIQUE NOT NULL,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT DEFAULT 'STAFF'
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS scan_logs (
                id SERIAL PRIMARY KEY,
                username TEXT NOT NULL,
                plate_number TEXT NOT NULL,
                status TEXT NOT NULL,
                scanned_at TEXT NOT NULL
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS password_resets (
                id SERIAL PRIMARY KEY,
                email TEXT NOT NULL,
                otp_code TEXT NOT NULL,
                created_at BIGINT NOT NULL,
                expires_at BIGINT NOT NULL
            )
        """)

        cur.execute(
            "SELECT id FROM users WHERE role = 'ADMIN' OR username = 'admin' OR email = 'admin@autoplate.com' LIMIT 1"
        )
        existing_admin = cur.fetchone()
        if existing_admin:
            cur.execute(
                "UPDATE users SET role = 'ADMIN' WHERE id = %s",
                (existing_admin[0],),
            )
        else:
            initial_password = get_initial_admin_password()
            if not initial_password or len(initial_password) < 12:
                conn.close()
                raise RuntimeError(
                    "No administrator exists. Configure INITIAL_ADMIN_PASSWORD "
                    "with at least 12 characters in Streamlit Secrets or the environment."
                )
            cur.execute(
                """
                INSERT INTO users (full_name, belt_number, email, username, password, role)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    "System Administrator",
                    "ADM-001",
                    "admin@autoplate.com",
                    "admin",
                    hash_password_fn(initial_password),
                    "ADMIN",
                ),
            )
    else:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS stolen_vehicles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plate_number TEXT UNIQUE NOT NULL,
                normalized_plate TEXT,
                vehicle_type TEXT,
                vehicle_model TEXT,
                vehicle_color TEXT,
                engine_number TEXT,
                chassis_number TEXT,
                owner_name TEXT,
                fir_number TEXT,
                status TEXT DEFAULT 'WANTED'
            )
        """)
        cur.execute("PRAGMA table_info(stolen_vehicles)")
        existing_cols = {row[1] for row in cur.fetchall()}
        if "vehicle_type" not in existing_cols:
            cur.execute("ALTER TABLE stolen_vehicles ADD COLUMN vehicle_type TEXT")
        if "normalized_plate" not in existing_cols:
            cur.execute("ALTER TABLE stolen_vehicles ADD COLUMN normalized_plate TEXT")

        cur.execute("""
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

        cur.execute("""
            CREATE TABLE IF NOT EXISTS scan_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                plate_number TEXT NOT NULL,
                status TEXT NOT NULL,
                scanned_at TEXT NOT NULL
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS password_resets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL,
                otp_code TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL
            )
        """)

        cur.execute(
            "SELECT id FROM users WHERE role = 'ADMIN' OR username = 'admin' OR email = 'admin@autoplate.com' LIMIT 1"
        )
        existing_admin = cur.fetchone()
        if existing_admin:
            cur.execute(
                "UPDATE users SET role = 'ADMIN' WHERE id = ?",
                (existing_admin[0],),
            )
        else:
            initial_password = get_initial_admin_password()
            if not initial_password or len(initial_password) < 12:
                conn.close()
                raise RuntimeError(
                    "No administrator exists. Configure INITIAL_ADMIN_PASSWORD "
                    "with at least 12 characters in Streamlit Secrets or the environment."
                )
            cur.execute(
                """
                INSERT INTO users (full_name, belt_number, email, username, password, role)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    "System Administrator",
                    "ADM-001",
                    "admin@autoplate.com",
                    "admin",
                    hash_password_fn(initial_password),
                    "ADMIN",
                ),
            )

    cur.execute(
        "SELECT id, plate_number FROM stolen_vehicles "
        "WHERE normalized_plate IS NULL OR normalized_plate = ''"
    )
    for vehicle_id, plate_number in cur.fetchall():
        cur.execute(
            f"UPDATE stolen_vehicles SET normalized_plate = {ph()} WHERE id = {ph()}",
            (normalize_plate(plate_number), vehicle_id),
        )
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_stolen_vehicles_normalized_plate "
        "ON stolen_vehicles (normalized_plate)"
    )

    conn.commit()
    conn.close()
