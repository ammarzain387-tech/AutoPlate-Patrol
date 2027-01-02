import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import database


class DatabaseSecurityTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
