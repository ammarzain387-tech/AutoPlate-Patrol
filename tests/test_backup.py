import json
import unittest

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backup import (
    _MAGIC,
    _NONCE_SIZE,
    _SALT_SIZE,
    _derive_key,
    create_encrypted_backup,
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

        header_size = len(_MAGIC) + _SALT_SIZE + _NONCE_SIZE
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

        salt_start = len(_MAGIC)
        salt = payload[salt_start:salt_start + _SALT_SIZE]
        nonce_start = salt_start + _SALT_SIZE
        nonce = payload[nonce_start:nonce_start + _NONCE_SIZE]
        plaintext = AESGCM(_derive_key("a-long-backup-passphrase", salt)).decrypt(
            nonce,
            payload[header_size:],
            _MAGIC,
        )
        backup = json.loads(plaintext)
        self.assertEqual(set(backup["tables"]), {"stolen_vehicles", "users", "scan_logs"})
        self.assertEqual(backup["tables"]["users"]["rows"], [[1, "record"]])

    def test_wrong_passphrase_cannot_decrypt_backup(self):
        payload = create_encrypted_backup(_Connection, "a-long-backup-passphrase")
        salt_start = len(_MAGIC)
        salt = payload[salt_start:salt_start + _SALT_SIZE]
        nonce_start = salt_start + _SALT_SIZE
        nonce = payload[nonce_start:nonce_start + _NONCE_SIZE]
        header_size = nonce_start + _NONCE_SIZE

        with self.assertRaises(InvalidTag):
            AESGCM(_derive_key("wrong-backup-passphrase", salt)).decrypt(
                nonce,
                payload[header_size:],
                _MAGIC,
            )


if __name__ == "__main__":
    unittest.main()
