# Decision 0001 — Capture, processing and delivery are separate

Status: accepted for reference MVP; hosted boundaries and actual agent activation not approved.
Date: 2026-12-28.

Context: The user wants in-person recording with photos and breaks, automatic transfer without manually sending files, and future agent/media extensions. Large raw audio is unsuitable for email delivery.

Choice: Capture locally under explicit consent and per-meeting upload opt-in; stream private media to a transport/store independent of the processing adapters. Produce a structured report separately and use an ID-only signal to wake an approved agent. Reader grants are distinct from upload credentials, meeting-scoped and checked on every protected read.

Consequences: Large binary data stays outside notification payloads and future transactional metadata rows. Agents retrieve just the report or chosen media. Real notification delivery, remote MCP, hosted object storage, encryption/tenant isolation, resumable transfer, retention and model accuracy need separate qualification. Email is only an optional wake-up signal and does not convey permission.

Evidence: [architecture](../../docs/ARCHITECTURE.md), [validation](../../docs/VALIDATION.md), [capture capability](../capabilities/capture.md), [transport capability](../capabilities/transport.md), [processing/delivery capability](../capabilities/processing-delivery.md).
