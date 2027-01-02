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
_GCM_TAG_SIZE = 16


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


def decrypt_backup(data: bytes, password: str) -> dict:
    """Decrypt and validate an APB1 backup without writing to a database."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("Backup data must be bytes.")

    payload = bytes(data)
    header_size = len(_MAGIC) + _SALT_SIZE + _NONCE_SIZE
    if len(payload) < header_size + _GCM_TAG_SIZE or not payload.startswith(_MAGIC):
        raise ValueError("Invalid or incomplete AutoPlate Patrol backup file.")

    salt_start = len(_MAGIC)
    salt = payload[salt_start:salt_start + _SALT_SIZE]
    nonce_start = salt_start + _SALT_SIZE
    nonce = payload[nonce_start:header_size]
    plaintext = AESGCM(_derive_key(password, salt)).decrypt(
        nonce,
        payload[header_size:],
        _MAGIC,
    )

    try:
        backup = json.loads(plaintext)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("The decrypted backup payload is not valid JSON.") from exc

    if (
        not isinstance(backup, dict)
        or backup.get("format_version") != 1
        or not isinstance(backup.get("tables"), dict)
        or set(backup["tables"]) != set(_BACKUP_TABLES)
    ):
        raise ValueError("Unsupported or incomplete AutoPlate Patrol backup.")

    for table in _BACKUP_TABLES:
        contents = backup["tables"][table]
        if (
            not isinstance(contents, dict)
            or not isinstance(contents.get("columns"), list)
            or not all(isinstance(column, str) for column in contents["columns"])
            or not isinstance(contents.get("rows"), list)
            or any(
                not isinstance(row, list) or len(row) != len(contents["columns"])
                for row in contents["rows"]
            )
        ):
            raise ValueError(f"Invalid table data in backup: {table}.")

    return backup
