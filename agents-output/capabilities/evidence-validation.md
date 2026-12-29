---
type: Capability
title: "Structured evidence validation reference"
description: "Local scoped-source catalog and literal citation checks before human review."
---

# Overview

This isolated reference is not wired to the processing worker, model providers, reports or outbox. It cannot establish the truth or quality of a model inference.

# Interfaces and data

- `build_catalog` uses a server-owned permitted source projection and optional trusted timing.
- `validate_summary` rejects unsupported source IDs, incompatible timing and invalid claim references. Owner and deadline literal support uses original-source token boundaries.

# Invariants

- Quotes must refer to the correct source; ambiguous cropped tokens fail closed. Approximate timing is not exact replay metadata.
- Every report and claim requires human review. Structural validity does not establish semantic validity, action assignment or identity. No live model call, sending or tool execution.

# Open these files

- `backend/evidence_validation.py`
- `tests/test_evidence_validation.py`
- `docs/EVIDENCE_VALIDATION.md`

# Related

[Report processing and agent delivery](processing-delivery.md), [Canonical event journal](event-journal.md).
