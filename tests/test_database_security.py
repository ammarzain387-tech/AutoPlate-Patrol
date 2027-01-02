import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import database


class DatabaseSecurityTests(unittest.TestCase):
    def test_username_validation_accepts_only_the_configured_format(self):
        for username in ("abc", "Officer_1", "unit.name", "a" * 20):
            with self.subTest(username=username):
                self.assertTrue(database.is_valid_username(username))

        for username in ("ab", "a" * 21, "bad-name", "user name", "name@unit", "ümlaut"):
            with self.subTest(username=username):
                self.assertFalse(database.is_valid_username(username))

    def test_new_database_requires_a_configured_initial_admin_password(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            connection = sqlite3.connect(os.path.join(temp_dir, "app.db"))
            with patch.object(database, "get_db_connection", return_value=connection):
                with patch.dict(os.environ, {}, clear=True):
                    with self.assertRaisesRegex(RuntimeError, "INITIAL_ADMIN_PASSWORD"):
                        database.init_db(lambda password: "hashed")

    def test_initial_admin_uses_configured_password_hash(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = os.path.join(temp_dir, "app.db")
            with patch.object(database, "get_db_connection", side_effect=lambda: sqlite3.connect(db_path)):
                with patch.dict(os.environ, {"INITIAL_ADMIN_PASSWORD": "use-a-unique-secret"}):
                    database.init_db(lambda password: f"hashed:{password}")

            connection = sqlite3.connect(db_path)
            row = connection.execute(
                "SELECT username, password FROM users WHERE username = ?",
                ("admin",),
            ).fetchone()
            connection.close()

        self.assertEqual(row, ("admin", "hashed:use-a-unique-secret"))

    def test_existing_vehicle_plates_are_normalized_during_schema_upgrade(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = os.path.join(temp_dir, "app.db")
            connection = sqlite3.connect(db_path)
            connection.execute(
                """
                CREATE TABLE stolen_vehicles (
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
                """
            )
            connection.execute(
                "INSERT INTO stolen_vehicles (plate_number) VALUES (?)",
                ("ab-12 34",),
            )
            connection.commit()
            connection.close()

            with patch.object(database, "get_db_connection", side_effect=lambda: sqlite3.connect(db_path)):
                with patch.dict(os.environ, {"INITIAL_ADMIN_PASSWORD": "use-a-unique-secret"}):
                    database.init_db(lambda password: f"hashed:{password}")

            connection = sqlite3.connect(db_path)
            normalized = connection.execute(
                "SELECT normalized_plate FROM stolen_vehicles WHERE plate_number = ?",
                ("ab-12 34",),
            ).fetchone()
            indexes = {
                row[1]
                for row in connection.execute("PRAGMA index_list(stolen_vehicles)").fetchall()
            }
            connection.close()

        self.assertEqual(normalized, ("AB1234",))
        self.assertIn("idx_stolen_vehicles_normalized_plate", indexes)


if __name__ == "__main__":
    unittest.main()
