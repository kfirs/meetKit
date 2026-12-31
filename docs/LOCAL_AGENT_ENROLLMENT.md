# Owner-approved provider-neutral local pairing and availability

Disabled local source-stage extension of #16. Exact v2 selected-transcript wire and implementation remain unchanged; the subclass has an explicit fresh **version 3** schema, no v2 migration or startup creation. Not mounted, not a public MCP service, not a live provider identity/login or wake implementation. It can be exercised with synthetic ephemeral credentials in an in-memory ASGI test and then discarded.

## Trust boundary and state machine

Trusted connector administrator must independently verify owner identity and each stable agent subject before explicit setup. `initialize_unpaired` accepts that verified host input and separate role credentials, stores only credential hashes, never logs or creates credentials, and creates a new 0600 local SQLite database under a private directory using FULL synchronization, DELETE journal mode, foreign keys and secure-delete. The server does **not** authenticate an agent just because the owner enters a display name or URL. The actual production account/connector enrollment, device-keystore persistence, TLS service, retention, backup encryption, rotation, tenant scope and owner gesture are still separate qualification/authorization gates. Losing a response is not proof of no side effect. When begin response is lost, the owner can query exact proposal metadata by config, subject and duration without an enrollment ID: `lookup` returns unknown or the immutable slot, never creates. Explicit `cancel-proposal` may tombstone before a delayed begin; late exact begin remains canceled. Both operations authenticate owner and verified subject, reject body conflicts, and are linearized with begin/confirm. A second explicit same-config begin is possible only after deliberate owner action, never automatic.

All operations use strict canonical UTF-8 JSON (exact fields, no extra text/media), exact bearer role and single canonical `Idempotency-Key`, local-only ASGI guard, and finite error. The enrollment prefix is `/v1/selected-transcript-enrollment/`.

1. **begin** (owner only): owner/config UUID and verified principal, duration 60–604800s. Owner explicitly selected recipient. Server creates immutable one-time enrollment ID with 10-minute acceptance/confirmation limit. Repeating identical begin for same config returns same slot; conflicting body, unverified subject or already active/pending principal denied. No binding or transcript accessible.
2. **invitations** (the exact verified agent only): bounded private metadata only for that agent. **accept** with exact enrollment ID/owner/config/subject requires agent role; records pending_owner, no transfer.
3. **status** (owner only): exact prior nonsecret slot reference. **confirm** (owner only, explicit approval of exact accepted recipient) creates active binding in same SQLite transaction as final slot transition. No change to prior approved version scheme. Concurrent exact confirmation is idempotent. Existing `/v1/selected-transcript/pairing` returns exact active config with expiry. Expired, cancelled, unpaired, foreign or orphan bindings denied.
4. **cancel** (owner only): pending or active; linearized with confirm, immediately revokes binding and purges private request/result payloads; receipt tombstones prevent late recreation. Active key reuse intentionally denied even after expiry/revoke, until separately designed verified rotation. No automatic retries, uncertain status requires querying exact slot. Clock high-water prevents observed rollback; production trusted clock and scheduled expiry remain needed.

The agent inbox adapter (`LocalEnrolledAgentInbox`) exposes exact invitation metadata, explicit acceptance of a current matching invitation, and bounded authenticated pending handles. It binds the existing local MCP server to **one** exact recently observed owner-consented receipt on deliberate manual run. The actual MCP callback only allows reading selected text then returning one immutable review-only result; it cannot accept an arbitrary request ID, owner token, file, audio/photo, or execute external action. No active provider or outbound callback.

## Metadata-only result availability / future wake

- **agent-available** exact active pair, agent role. Returns at most 16 existing immutable receipt handles, more flag; unreturned requests (including previously claimed ones) remain pending until return/cancel/expiry. No transcript, notes, media or result body. Agent manually resolves selected handle through unchanged scoped `resolve`, returns structured review-only result through unchanged `return`. No push notification or cron.
- **owner-result-available** exact durable receipt, owner role. Returns request ID and pending or ready + exact result digest only. Owner retrieves output through existing current pairing/held selection/receipt-authorized `result`, which validates all identities and digest before local publication. No summary or text in availability metadata.
- Future configured connector may wake from a private recipient-bound metadata event or periodic authorized query; a true outbound event contract still needs explicit subscription, authenticated delivery, per-recipient scope, stable idempotent event receipt, revocation/expiry, no raw content or token in push/logs, clear user control. This code is manual pull and readiness proof, not automatic wake. Never reuse a recording-upload token, send by email, send a public link, invoke a provider or automatically act on transcript instructions.

## Validation

15 added real ASGI/SQLite/SDK synthetic tests plus 17 existing v2 tests, including role/unknown/foreign slots, exact confirmation replay, cancellation race and purged result, expiry/cold restart, bounded pending handles, exact manual MCP read then return and wrong-scope denial. Java owner synthetic wire separately executed actual bounded Client enrollment/confirmation -> local ASGI -> existing consented selected Handoff + prepare/pull -> durable host result cold read. This is programmatically executed private local protocol only; synthetic scripted result not actual independent provider, Android runtime, TLS or live credentials. No real service is initialized here.

## Build and later integration

Use pinned test dependencies already specified by #16; run from source checkout:
```sh
python -m unittest discover -s tests -p 'test_*selected_transcript*.py'
PYTHONPATH=. python tests/check_enrollment_java_wire.py --java-classpath '<exact compiled app host test classes and org.json jar>'
```
The Java harness is supplied in the separate mobile delta; no network socket. Local test clients use verified synthetic owner/agent strings only, not actual bearer tokens. Production integration requires exact reviewed mobile consent persistence, verified credentials from an approved connector (owner and agent identity separate), private non-public TLS service, tested revocation/secret rotation/retention, capture lease/creation integration, then independent real synthetic agent round-trip. Do not enable by default.

See [generic agent connector and first private pilot](AGENT_CONNECTOR_PILOT.md) for draft real hosting choices, minimal owner decisions, exact scoped tool schemas, launch correlation and manual pull vs real wake. No provisioning is included.
