import os
import sqlite3
import streamlit as st

try:
    import psycopg2
except ImportError:
    psycopg2 = None


def get_db_url():
    if "DATABASE_URL" in st.secrets:
        return st.secrets["DATABASE_URL"]
    return os.getenv("DATABASE_URL")


def use_postgres() -> bool:
    return bool(get_db_url()) and psycopg2 is not None


def ph() -> str:
    return "%s" if use_postgres() else "?"


def get_db_connection():
    if use_postgres():
        return psycopg2.connect(get_db_url())
    return sqlite3.connect("stolen_vehicles.db", check_same_thread=False)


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

        cur.execute("SELECT id FROM users WHERE role = 'ADMIN' LIMIT 1")
        if not cur.fetchone():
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
                    hash_password_fn("Admin@123"),
                    "ADMIN",
                ),
            )
    else:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS stolen_vehicles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plate_number TEXT UNIQUE NOT NULL,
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

        cur.execute("SELECT id FROM users WHERE role = 'ADMIN' LIMIT 1")
        if not cur.fetchone():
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
                    hash_password_fn("Admin@123"),
                    "ADMIN",
                ),
            )

    conn.commit()
    conn.close()
