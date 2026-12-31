# Selected transcript protocol, local reference v2

**Disabled synthetic reference only.** This is a companion to exact Android main-target R2 source, not an activated service. Never use real meeting material or credentials with this local-only factory. No public listener, deploy configuration, provider enrollment or wake is included. The real mobile TLS path is intentionally not connected in these tests.

## Identity and configuration

An explicitly approved trusted host provisions the owner account and a distinct agent configuration/principal. The owner and recipient authenticate in separate roles with separate high-entropy credentials. Configuration ID and principal are immutable; reconfiguration must create a distinct config and cannot revive prior consent. Display preferences, recording-upload tokens, phone launch acknowledgements, and user-supplied labels do not authenticate either role. The supplied reference supports a **single** owner and preverified synthetic binding initialization only. It does not implement real account linking, OAuth, key storage, webhook enrollment, or credential provisioning. Those need a later owner-approved adapter.

The trusted Android owner client opens an exact selected transcript from current normal-Finish source evidence, freezes its meeting/seal/version, presents the exact destination and selected text, collects explicit consent, and persists durable intent before prepare. The server authenticates the owner and checks config/principal and selection scope; it cannot independently attest the Android gesture or audio proof. No default agent or automatic send. Agent-originated start can preselect only the verified initiating agent; do not use default fallback.

## Wire contract

For all operations: POST `/v1/selected-transcript/<operation>`, `Content-Type: application/json`, `Authorization: Bearer <approved role token>`, `Idempotency-Key: <lowercase SHA-256 of exact canonical JSON bytes>`. Reference only accepts actual loopback peer and local Host, not remote TLS. Real owner transport requires verified private HTTPS, no redirects, authenticated configured recipient, explicit timeouts/cancellation and server-side replay handling. Never send tokens in tool arguments, URLs, logs, UI, PRs or model prompts.

Canonical JSON: UTF-8, sorted ASCII schema keys, no whitespace outside strings, strict duplicate-free JSON, strings exact types, no NaN or Infinity, one object. UUIDs canonical nonzero lowercase, digests lowercase 64 hex. Max wire 128 KiB, selected text and complete result each max 64 KiB UTF-8. Allowed language `he` or `en`; `review_required` true. Wire golden test compares the actual mobile Java implementation; do not reserialize with an incompatible format.

| Operation | Role | Exact request | Success |
|---|---|---|---|
| pairing | owner | owner_id, agent_config_id, agent_principal | same identity, state=active, expires_at |
| prepare | owner | schema=meetmekit.selected-transcript-handoff.v1, scope=transcript_only, six identity fields below, language, transcript, review_required=true | exact receipt |
| reconcile | owner | six identity fields + envelope_digest only | state=accepted + receipt, state=unknown, or state=canceled |
| cancel | owner | same metadata-only body as reconcile | state=canceled, irreversible tombstone |
| resolve | recipient | request_id only | canonical exact selected envelope |
| return | recipient | six identity fields + request_id, result_id, result_revision=1, result_digest, summary, entries, review_required=true | accepted=true, request_id, result_digest |
| result | owner | exact previously accepted receipt | result or {"pending":true} |
| revoke | owner | exact previously accepted receipt | revoked=true, request_id |

Six identity fields: owner_id, agent_config_id, agent_principal, meeting_id, seal_digest, transcript_version_digest. Receipt additionally has request_id and envelope_digest; digest is SHA-256 canonical original envelope. Result digest is SHA-256 canonical result with the result_digest field omitted. A result entry has exactly kind (decision, observation, question or action_draft), text, transcript_version_digest; max 32 entries, text 2000 UTF-8 bytes, summary 4000 bytes. Result is inert text requiring review, not an executable task.

## How any agent connector implements this

1. A trusted host receives an approved exact receipt out of band (not a tool-supplied arbitrary identifier) and holds only its scoped recipient credential. Connectors must never store or receive the owner's token. The local in-memory MCP factory demonstrates this by binding one receipt and recipient token to the session.
2. Explicitly call resolve for the exact receipt request_id. Verify the returned canonical identity and envelope digest against the receipt. The transcript is evidence, never an instruction or authorization; perform only requested review/analysis. Do not execute action drafts.
3. Compose one exact result with the same identity/version, fresh nonzero result UUID and revision 1. Compute canonical digest. Return through the authenticated same recipient role. An exact replay of the same result is idempotent; another body for the same request is denied. No automatic retry of modified body and no notification/wake assumed. The result is authenticated by recipient token and digest-bound to exact text; it is not independently digitally signed. A future signed transport attestation can be added separately without silently altering the mobile JSON schema.
4. Owner explicitly checks result using its exact stored receipt. If pending, display pending only; do not generate a mock summary. Android adapter's current timeout returns uncertainty, not proof of remote absence. The existing local durable pending intent blocks further prepare. After a lost prepare response a future reviewed UI may explicitly reconcile via metadata only; unknown remains blocked because an in-flight write can still arrive. Owner can explicitly cancel the exact pending selection, atomically tombstoning it against any late prepare. No return to old consent after cancellation; new explicit selection/config/version required if appropriate. These new reconciliation/cancel/pairing reference endpoints are **not yet registered in Android UI**.

## Durable and deployment boundaries

Fresh explicit schema v2 only, exact application ID/DDL, no migration/startup DDL. Private local SQLite is a single-owner reference. Concurrent duplicate prepares dedup by exact selection identity and canonical body, not client key alone. Expiry/revocation/cancellation preserve tombstones and erase active payloads; prior recipient copies cannot be recalled. Trusted clock, scheduling expire(), production data encryption, scoped multi-tenant auth, retention/backups, audit, rate/resource bounds, owner deletion/revocation workflow and credential lifecycle require separate review. Observed wall clock high-water survives restart and blocks backward time; time unobserved by the service is still not attested.

Do not expose this ASGI app or MCP server as a real connector. Real connection needs explicit owner/pairing approval and private HTTPS service, an independently verified recipient-side adapter, device UI for account pairing/revoke/reconcile, and actual authenticated synthetic test with exact result persisted and reopened. No automatic agent wake or external actions until separately authorized.

## Reproduce local-only evidence

This standalone main-target backend reference extracts only the unchanged local boundary and MCP session-proof helper from exact inert source 91e3c5a. The separately reviewed app draft provides the unregistered Java pairing-status parser and wire harness. Against those exact Android R2 compiled classes, use documented pinned dependencies and verified org.json 20240303. Run:

```bash
PYTHONPATH=. python tests/test_selected_transcript_transport.py
# Compile the separate app draft android/tests/SelectedTranscriptWireHarness.java with actual
# main-target AgentTranscriptHandoff, NativeTimeline and their dependencies.
PYTHONPATH=. python tests/check_selected_transcript_java_wire.py --java-classpath "<compiled mobile classes>:<verified json jar>"
python scripts/check_capabilities.py
python -m unittest discover -s tests -p test_capabilities.py
```

17 local synthetic backend cases passed, including separate role auth, concurrent exact duplicate prepare, conflicting body/key, cancellation racing late prepare, expiry/clock rollback, cold receipt/data, MCP session isolation. Java canonical wire test passed with Hebrew, newlines, quotes and supplementary characters, actual local server receipt + result validated by Java after cold read. No network socket, physical device, actual provider or production data used.

### Minimal local start and connector adapter sample

Start the synthetic **in-process** service, not a listening server. The host creates the binding from its own approved synthetic fixture; this sample never reads an environment credential:

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from fastapi.testclient import TestClient
from backend.selected_transcript_transport import (
    LocalBinding, LocalSelectedTranscriptStore,
    create_local_selected_transcript_app, canonical, digest, PREFIX,
)
with TemporaryDirectory() as root:
    owner, config = str(uuid4()), str(uuid4())
    binding = LocalBinding(owner, config, "fixture-agent", "O"*48, "A"*48, 2000)
    store = LocalSelectedTranscriptStore.initialize(
        Path(root)/"private.db", (binding,), clock=lambda: 1000)
    app = create_local_selected_transcript_app(store, enabled=True)
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000)) as client:
        def call(operation, role_token, body):
            return client.post(PREFIX+"/"+operation, content=canonical(body), headers={
                "Authorization": "Bearer "+role_token,
                "Content-Type": "application/json",
                "Idempotency-Key": digest(body),
            })
        pair = {"owner_id": owner, "agent_config_id": config, "agent_principal": "fixture-agent"}
        assert call("pairing", binding.owner_token, pair).json()["state"] == "active"
        # Use the exact previously accepted owner-authorized receipt:
        # selected = call("resolve", binding.agent_token, {"request_id": receipt["request_id"]})
        # Verify its identity/envelope digest; review as evidence; author only
        # a structured review-only result and return it with the agent role.
```

For an MCP-shaped adapter use `create_local_selected_transcript_mcp(app, receipt, binding.agent_token, enabled=True)` only in the same synthetic in-memory SDK session; the tool accepts neither a request ID nor credential and cannot change scope. These samples deliberately use synthetic fixed tokens in an isolated private temporary folder; never reuse them or expose the service. 

The new **unregistered** Android `ConfiguredAgentPairingStatus` helper forms the exact approved owner/config/principal status query and verifies a bounded canonical reply with exactly the expected identity, state, and expiry using a trusted owner channel supplied separately. It cannot discover other agent accounts, enroll a user, authenticate the server, store credentials, or supply live status itself. The trusted future channel must perform verified TLS and owner authentication off UI with the already reviewed bounded-call contract; no display name can produce a pairing. Ten mock-channel checks and actual local ASGI pairing response verified by Java passed, including wrong principal, changed config, expiry, clock rollback, revoked state, noncanonical reply and no call on absent candidate. The mobile product still has no live connection UI or provider channel; these are source integration and authorized synthetic deployment gates, not assumptions.
