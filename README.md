## Architecture & Differentiators

AutoPlate Patrol is an end-to-end Automated Number Plate Recognition (ANPR) command center built for fast deployment, auditability, and cloud persistence.

### Core Architecture
- **Ingestion Layer:** Supports both image uploads and browser camera capture (`st.camera_input`) for low-friction field testing.
- **Vision & Matching:** Preprocesses frames with OpenCV, extracts plate text via EasyOCR, and normalizes characters/hyphens before registry lookup.
- **Access & Audit:** Role-based access control (`ADMIN` / `STAFF`), password hashing, FIR/vehicle registration, and exportable CSV audit reports.
- **Persistence Layer:** Dual-mode database abstraction (`database.py`) using PostgreSQL (`DATABASE_URL` via Streamlit Secrets) for persistent cloud storage and SQLite fallback for local development. SQLite on hosted Streamlit may be ephemeral; configure PostgreSQL to retain data across redeployments.
- **Backups:** Admins can create and download an AES-256-GCM encrypted backup from the Audit Reports tab. Choose a unique passphrase of at least 14 characters and store the backup and passphrase separately. Backups contain staff password hashes but not active password-reset codes.
- **Performance:** Admin query results can use a short-lived Redis cache when `REDIS_URL` is configured. Search runs on form submit, and large database tables are fetched in pages. The app does not expose a paginated HTTP API or an image gallery.

### Streamlit deployment configuration

Add these values in the app's Streamlit Secrets before deploying a new database:

```toml
DATABASE_URL = "postgresql://..."
INITIAL_ADMIN_PASSWORD = "a-unique-secret-of-at-least-12-characters"
```

`INITIAL_ADMIN_PASSWORD` is only used when the database has no administrator. Do not commit credentials to this repository. A configured `DATABASE_URL` will fail explicitly if PostgreSQL support is unavailable; the app will not silently switch to an empty SQLite database.

Optional Redis caching:

```toml
REDIS_URL = "rediss://..."
```

Use a private Redis service with TLS. Query results, which may contain vehicle and staff data, are cached for 30 seconds; successful app writes invalidate the cache version.

Streamlit Community Cloud controls HTTP compression at its hosting edge; this app cannot enable Brotli from Python. Uploaded photos are only processed in memory for OCR and are not stored or served as a gallery, so WebP conversion and lazy-loading would not improve this workflow. The app retains the original image for OCR accuracy.

Existing accounts are preserved. If an existing installation still uses the former default administrator password, change it immediately in Staff management before exposing the deployment.

To decrypt a downloaded `.apbackup` file for inspection or a separately planned restore, use `decrypt_backup` from `backup.py` with the original passphrase. It returns validated JSON-compatible table data and does not modify a database:

```python
from pathlib import Path

from backup import decrypt_backup

backup_data = decrypt_backup(
    Path("autoplate_backup.apbackup").read_bytes(),
    "the-original-backup-passphrase",
)
```

The passphrase is required; a wrong passphrase or a modified file fails authentication. Restoring records into a live database is intentionally a separate operation so decrypting a backup cannot overwrite current data.

### Key Differentiators
- **Lightweight & Auditable:** Pairs plate matching with structured FIR records and exportable logs instead of acting as a black-box scanner.
- **Deployment Resilient:** Separates ephemeral local files (`.gitignore` for `.db`) from cloud state so redeploys do not wipe staff or registry data.
- **Hardware-Flexible:** Runs on standard cloud containers with camera input, while remaining adaptable to local RTSP/edge pipelines.
