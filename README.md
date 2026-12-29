## Architecture & Differentiators

AutoPlate Patrol is an end-to-end Automated Number Plate Recognition (ANPR) command center built for fast deployment, auditability, and cloud persistence.

### Core Architecture
- **Ingestion Layer:** Supports both image uploads and browser camera capture (`st.camera_input`) for low-friction field testing.
- **Vision & Matching:** Preprocesses frames with OpenCV, extracts plate text via EasyOCR, and normalizes characters/hyphens before registry lookup.
- **Access & Audit:** Role-based access control (`ADMIN` / `STAFF`), password hashing, FIR/vehicle registration, and one-click CSV audit exports.
- **Persistence Layer:** Dual-mode database abstraction (`database.py`) using PostgreSQL (`DATABASE_URL` via Streamlit Secrets) for persistent cloud storage and SQLite fallback for local development.

### Key Differentiators
- **Lightweight & Auditable:** Pairs plate matching with structured FIR records and exportable logs instead of acting as a black-box scanner.
- **Deployment Resilient:** Separates ephemeral local files (`.gitignore` for `.db`) from cloud state so redeploys do not wipe staff or registry data.
- **Hardware-Flexible:** Runs on standard cloud containers with camera input, while remaining adaptable to local RTSP/edge pipelines.
