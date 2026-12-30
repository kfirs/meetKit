# Decision 0001 — Capture, processing and delivery are separate

Status: accepted for local source baseline; hosted boundaries and actual agent activation not approved. Original decision 2026-12-28.

The owner wants in-person recording, photos, breaks, automatic transfer without manually sending files, and eventual agent/media extensions. Large media should not be emailed. Separate explicit local capture from processing and transport. Future private streaming storage must use independent scoped writer/reader authority, separate exact consent and verified destination binding. Notifications may contain only an ID, never credentials/media or authority derived from meeting content. A real agent receives only the explicitly approved scope.

The current source baseline provides the recorder and local history. No processing, server or agent is enabled. Real notification, model accuracy, end-to-end identity/time and revocation authority, encrypted hosting and retention need separate qualification.

[Architecture](../../docs/ARCHITECTURE.md), [validation](../../docs/VALIDATION.md), [capture](../capabilities/capture.md). Original design branch retains independent reference work.
