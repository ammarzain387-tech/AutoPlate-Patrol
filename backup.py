import json
import secrets
from datetime import datetime, timezone

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


_MAGIC = b"APB1"
_SALT_SIZE = 16
_NONCE_SIZE = 12
_KDF_ITERATIONS = 600_000
_BACKUP_TABLES = ("stolen_vehicles", "users", "scan_logs")


def _derive_key(password: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=_KDF_ITERATIONS,
    )
    return kdf.derive(password.encode("utf-8"))


def create_encrypted_backup(connection_factory, password: str) -> bytes:
    """Export application records and encrypt them as an authenticated backup."""
    connection = connection_factory()
    try:
        cursor = connection.cursor()
        tables = {}
        for table in _BACKUP_TABLES:
            cursor.execute(f"SELECT * FROM {table}")
            columns = [column[0] for column in cursor.description]
            tables[table] = {
                "columns": columns,
                "rows": cursor.fetchall(),
            }
    finally:
        connection.close()

    plaintext = json.dumps(
        {
            "format_version": 1,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "tables": tables,
        },
        default=lambda value: value.isoformat() if hasattr(value, "isoformat") else str(value),
        separators=(",", ":"),
    ).encode("utf-8")

    salt = secrets.token_bytes(_SALT_SIZE)
    nonce = secrets.token_bytes(_NONCE_SIZE)
    header = _MAGIC + salt + nonce
    ciphertext = AESGCM(_derive_key(password, salt)).encrypt(nonce, plaintext, _MAGIC)
    return header + ciphertext
