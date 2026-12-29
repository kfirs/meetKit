---
type: Capability
title: "Synthetic agent-side capture MCP seam"
description: "Disabled local SDK memory-transport adapter for one exact capture-ready event."
---

# Overview

This isolated test factory uses an actual MCP SDK Server and ClientSession in memory, then the existing local capture ASGI transport. It neither launches a listener nor registers a connector or wakes an agent. A trusted harness supplies one previously owner-approved ID-only doorbell and one test agent credential. The API and coordinator remain the only grant and artifact authorities.

# Interfaces and data

- Explicit opt-in, exact meeting/correlation/revision proof from `resolve_capture` before any other tool call. Additive ID-only selection digest lets a selected client compare its allowlist before mutating or reading; existing tool inputs unchanged. Ack and claim separate; `read_capture_manifest` and `read_capture_original` only for selected claimed originals. Each original response contains explicit offset/length and up to 256 KiB base64-encoded bytes.
- `return_capture_insights` carries the exact selected artifact IDs, immutable result ID/digest, revision and structured partial/complete/failure payload. Redacted receipt and identical-update retry follow the existing coordinator; conflicting and stale requests are rejected. Review-only insights remain owner history, not agent-readable through this MCP surface.
- No broad discovery, owner operation, new credential, implicit authorization, tool-triggered workflow or action execution. No resources or prompts registered. The test credential is locally injected, absent from tool inputs and outputs.

# Invariants

- Exact verified binding is a SDK connection-lifespan proof, explicitly tied to its actual ServerSession and cleared on disconnect, not a new authority or persisted handoff state. All subsequent calls are independently checked by the existing API against current owner/recipient/route/grant/seal. Each fresh SDK ClientSession requires new exact resolve, even with the same Server object; failed-terminal replay is denied from a fresh adapter rather than fabricating a binding. Exact same-session failure callback retry still works. Revocation or expiry blocks access; already-retrieved content cannot be recalled.
- No real media, users or credentials. In-process ASGI is not actual HTTPS, remote MCP OAuth or an agent wake mechanism. Future real integration requires separately verified agent identity, owner approved route/current credential, production private storage and authorization, authenticated MCP endpoint registration and a tested notification/event trigger in the actual agent environment. Do not mount, launch externally or use live data.

# Open these files

- `backend/capture_mcp.py`
- `backend/capture_transport.py`
- `tests/test_capture_mcp.py`

# Related

[Synthetic local capture transport](local-capture-transport.md), [Capture-ready handoff](capture-handoff.md). Synthetic qualification uses actual SDK memory protocol, ASGI and file-backed journal, not a real model or phone.
