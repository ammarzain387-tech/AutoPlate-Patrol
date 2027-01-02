## Architecture & Differentiators

AutoPlate Patrol is an end-to-end Automated Number Plate Recognition (ANPR) command center built for fast deployment, auditability, and cloud persistence.

### Core Architecture
- **Ingestion Layer:** Supports both image uploads and browser camera capture (`st.camera_input`) for low-friction field testing.
- **Vision & Matching:** Preprocesses frames with OpenCV, extracts plate text via EasyOCR, and normalizes characters/hyphens before registry lookup.
- **Access & Audit:** Role-based access control (`ADMIN` / `STAFF`), password hashing, FIR/vehicle registration, and one-click CSV audit exports.
- **Persistence Layer:** Dual-mode database abstraction (`database.py`) using PostgreSQL (`DATABASE_URL` via Streamlit Secrets) for persistent cloud storage and SQLite fallback for local development. SQLite on hosted Streamlit may be ephemeral; configure PostgreSQL to retain data across redeployments.
- **Backups:** Admins can create and download an AES-256-GCM encrypted backup from the Audit Reports tab. Choose a unique passphrase of at least 14 characters and store the backup and passphrase separately. Backups contain staff password hashes but not active password-reset codes.

### Streamlit deployment configuration

Add these values in the app's Streamlit Secrets before deploying a new database:

```toml
DATABASE_URL = "postgresql://..."
INITIAL_ADMIN_PASSWORD = "a-unique-secret-of-at-least-12-characters"
```

`INITIAL_ADMIN_PASSWORD` is only used when the database has no administrator. Do not commit credentials to this repository. A configured `DATABASE_URL` will fail explicitly if PostgreSQL support is unavailable; the app will not silently switch to an empty SQLite database.

Existing accounts are preserved. If an existing installation still uses the former default administrator password, change it immediately in Staff management before exposing the deployment.

### Key Differentiators
- **Lightweight & Auditable:** Pairs plate matching with structured FIR records and exportable logs instead of acting as a black-box scanner.
- **Deployment Resilient:** Separates ephemeral local files (`.gitignore` for `.db`) from cloud state so redeploys do not wipe staff or registry data.
- **Hardware-Flexible:** Runs on standard cloud containers with camera input, while remaining adaptable to local RTSP/edge pipelines.
