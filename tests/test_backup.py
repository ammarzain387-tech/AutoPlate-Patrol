import unittest

from cryptography.exceptions import InvalidTag

from backup import (
    _MAGIC,
    create_encrypted_backup,
    decrypt_backup,
)


class _Cursor:
    def __init__(self):
        self.description = []
        self.queries = []

    def execute(self, query):
        self.queries.append(query)
        self.description = [("id",), ("value",)]

    def fetchall(self):
        return [(1, "record")]


class _Connection:
    def __init__(self):
        self.cursor_instance = _Cursor()
        self.closed = False

    def cursor(self):
        return self.cursor_instance

    def close(self):
        self.closed = True


class EncryptedBackupTests(unittest.TestCase):
    def test_backup_is_encrypted_and_contains_only_allowlisted_tables(self):
        connection = _Connection()
        payload = create_encrypted_backup(lambda: connection, "a-long-backup-passphrase")

        self.assertTrue(payload.startswith(_MAGIC))
        self.assertNotIn(b"record", payload)
        self.assertTrue(connection.closed)
        self.assertEqual(
            connection.cursor_instance.queries,
            [
                "SELECT * FROM stolen_vehicles",
                "SELECT * FROM users",
                "SELECT * FROM scan_logs",
            ],
        )
        backup = decrypt_backup(payload, "a-long-backup-passphrase")
        self.assertEqual(set(backup["tables"]), {"stolen_vehicles", "users", "scan_logs"})
        self.assertEqual(backup["tables"]["users"]["rows"], [[1, "record"]])

    def test_wrong_passphrase_cannot_decrypt_backup(self):
        payload = create_encrypted_backup(_Connection, "a-long-backup-passphrase")
        with self.assertRaises(InvalidTag):
            decrypt_backup(payload, "wrong-backup-passphrase")

    def test_tampered_backup_cannot_be_decrypted(self):
        payload = bytearray(create_encrypted_backup(_Connection, "a-long-backup-passphrase"))
        payload[-1] ^= 1

        with self.assertRaises(InvalidTag):
            decrypt_backup(payload, "a-long-backup-passphrase")

    def test_rejects_invalid_or_incomplete_backup_files(self):
        for payload in (b"", b"not-an-autoplate-backup", _MAGIC + b"short"):
            with self.subTest(payload=payload):
                with self.assertRaisesRegex(ValueError, "Invalid or incomplete"):
                    decrypt_backup(payload, "a-long-backup-passphrase")

    def test_rejects_non_byte_backup_data(self):
        with self.assertRaisesRegex(TypeError, "must be bytes"):
            decrypt_backup("not bytes", "a-long-backup-passphrase")


if __name__ == "__main__":
    unittest.main()
