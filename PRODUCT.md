# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- Primary users: police or security staff operating an ANPR checkpost or review environment.
- Secondary users: administrators responsible for wanted-vehicle records, staff accounts, audit reports, and access control.

## Product Purpose

AutoPlate Patrol identifies license plate text from uploaded or live camera images, compares detections against a persistent wanted/stolen vehicle registry, and creates an auditable scan history.

## Positioning

An approachable ANPR command center that combines OCR, registry matching, role-based operations, and auditability in one lightweight deployment.

## Operating Context

Staff work with live or uploaded vehicle imagery and need fast, legible status outcomes. Administrators register vehicles and FIR references, manage accounts, and export operational records. The interface can run against PostgreSQL or a local SQLite fallback.

## Capabilities and Constraints

- Supports image upload and browser camera input.
- Uses OpenCV preprocessing and EasyOCR for plate detection.
- Normalizes detected text before registry matching.
- Separates ADMIN and STAFF workflows.
- Maintains wanted/stolen/recovered vehicle records and scan logs.
- Sends OTP and username-recovery email through Brevo where configured.
- Database persistence depends on environment configuration.

## Brand Commitments

- Product name: AutoPlate Patrol.
- Existing badge and operational terminology should remain recognizable.
- No fabricated incident, vehicle, officer, or enforcement claim should appear in the interface.

## Evidence on Hand

- Real application workflows and labels are present in `app.py`.
- Database behavior and role structure are present in `database.py`.
- README architecture and deployment context are present in `README.md`.

## Product Principles

- Scan results and wanted-vehicle alerts must be unambiguous.
- Operational controls should remain accessible in both desktop and field use.
- Audit information should stay structured and exportable.
- The interface should feel alert and authoritative without obscuring data.

## Accessibility & Inclusion

- Preserve keyboard-operable controls and visible focus states.
- Keep status information in text as well as color.
- Maintain sufficient contrast for field and low-light use.
