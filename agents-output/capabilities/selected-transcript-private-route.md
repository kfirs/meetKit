---
type: Capability
title: "Selected-transcript private owner and agent route"
description: "Disabled local-only exact mobile wire reference with separate authenticated roles, owner cancellation and private returned insights."
---

## Scope 

The unmounted local ASGI reference accepts only synthetic selected transcript text and bounded review-only insights. Existing mobile `ConfiguredAgentTransport` uses fixed `/v1/selected-transcript/prepare` and `/result` canonical UTF-8. The same protocol also supports explicit owner pairing-status, uncertain receipt reconciliation or cancellation, separate recipient retrieval/return and known receipt revocation. No actual account enrollment, service/port, real AI or provider, public data URL, external callback or automatic wake. The server trusts a separately qualified owner client to establish current local seal and explicit user consent; it cannot attest hardware, source ASR or actual gesture. A token and a display name are not a user identity proof.

## Boundaries

- Explicit private SQLite v2 initialization with externally verified **synthetic** one-owner, up to 32 configurations, disjoint owner/agent high-entropy bearer roles and expiry. Initializing creates no production schema, and reopening wrong schema/version holds instead of migration. Exact application/schema version, strict table inventory, FULL synchronous, DELETE journal, foreign keys and secure delete readback. Private directory/file, owner-only metadata. No database-level encryption, no production tenant/backup/snapshot protection.
- Authenticated owner prepare stores one canonical selected envelope and immutable receipt per exact owner/config/principal/meeting/seal/version. Canonical `Idempotency-Key` equals SHA-256 of exact request body on every operation. Matching repeated prepare returns the same receipt; conflicting text/language for same selection denied. Transaction, not header alone, establishes idempotence. Recipient must authenticate using its separately bound agent role and exact request ID; must resolve before returning. Result revision 1 and exact structured body digest bind all selected receipt identities; same exact replay accepted, conflicting result rejected. Owner result read requires the exact accepted receipt and current binding.
- Separate explicit metadata-only `reconcile` can recover accepted receipt from uncertain send without retransmitting selected text. Unknown does **not** grant resend; an in-flight prepare may still arrive. Explicit owner `cancel` irrevocably tombstones the selected identity and exact envelope digest and erases accepted payload if present. Cancellation and late prepare serialize; repeat exact cancellation is idempotent. Known-receipt revoke and config revoke also erase active payload and deny all future reads/returns. Tombstones retained with bounded rows. Previously delivered content cannot be recalled.
- All protected actions recheck role, exact pairing and current expiry; persisted observed wall-clock high-water rejects rollback across restart. Trusted clock and periodic `expire()` still required. It cannot detect time that passed unobserved, and hard deletion of externally copied/backup content remains unqualified.
- Actual local-only ASGI middleware requires loopback peer and local Host, rejects forwarded/origin/query, bounds body/chunks, errors avoid payload/credentials, all responses `no-store`. No listener launcher or route registration; do not mount remotely. Result digest is integrity binding, **not** a digital signature; the recipient role authenticates result submission. TLS and provider identity verification remain separate live gates.
- In-memory MCP binds one exact approved receipt and agent role to one session, no caller-selected request ID/token, no browsing or tools with external actions. It has just authenticated selected-text read and review-only structured result return; no provider connection or wake.

# Open these files

- `backend/local_selected_transcript_boundary.py`
- `backend/selected_transcript_transport.py`
- `backend/selected_transcript_mcp.py`
- `tests/test_selected_transcript_transport.py`
- `tests/check_selected_transcript_java_wire.py`

## Verification

17 local synthetic ASGI/SQLite/MCP cases including concurrent prepare/cancel, role mismatch, exact idempotency, expiry, restart, malformed/conflicting wire, metadata-only uncertain reconciliation and late-cancel denial. Separate app source-stage draft supplies the unregistered Java pairing parser and wire harness; this backend draft remains standalone. Exact Java mobile canonical request → local Python ASGI/SQLite → exact Java validated response and cold return passed with Hebrew, newline, quotes and supplementary Unicode. 10 unregistered mobile pairing-status mock-channel checks passed, including wrong recipient, expired/revoked/noncanonical status and no call on absent candidate. Java also validated the actual local ASGI pairing response. No real HTTPS, credential enrollment, external provider, device, or hosted deployment. See [connector protocol and rollout](../../docs/SELECTED_TRANSCRIPT_CONNECTOR.md).

The additive disabled [local owner/agent enrollment and availability](../../docs/LOCAL_AGENT_ENROLLMENT.md) reference introduces a fresh explicit v3 local schema with verified-host owner/agent subjects, owner begin → agent accept → owner confirm and scoped metadata-only manual inbox/result availability. It does not migrate v2 or mount a live service, notify an external agent, store real credentials or enable any normal app path.

## Local meeting recipient routing (inert source)

[Meeting recipient routing](../../docs/MEETING_AGENT_RECIPIENT_ROUTE.md) adds exact selection and current pairing metadata for ordinary explicit recipient selection or a separately host-verified initiating agent. No fallback on a missing/stale initiation or change of recipient; the preview is single-use and not a share grant. Normal app factory and real launch/endpoint remain unavailable. A synthetic local Java policy → existing ASGI/SQLite/MCP fixture proves selected receipt/return/cold read/revoke for both routes; it is not actual Android UI or provider evidence.

The [inert meeting review controller and selected-session adapter](../../docs/MEETING_AGENT_REVIEW_CONTROLLER.md) add explicit destination/selected-text preview, one-shot confirmation and typed cold result presentation/retirement. The separate fixture uses actual local synthetic ASGI/SQLite/MCP; no Android UI or live agent qualification. Existing normal factories remain disabled.

The unregistered [selected-meeting review source lab](../../experiments/selected-meeting-review-lab/README.md) composes the actual product cold transcript adapter and exact recipient route/controller, with a native test-only view. The empty permissionless manifest intentionally has no Activity registration. Local close clears presentation only, not remote authorization. No normal app path or actual provider is installed; source/compile and previous local wire evidence remain distinct from Android runtime.

## Settings-only composition checkpoint (disabled)

The activity now has an explicit default-null `trustedPairingSettingsBinding()` injection seam for a separately authenticated host. The normal panel selects a settings-only mode that does not call the selected-source read, preview, consent, send or pull methods even if a binding is supplied. Existing permissionless fixture constructors retain their independent selected-review mode. The old selected-detail factory remains null and is not wired to the new Settings hook; this prevents a Settings host from implicitly enabling the older route without verified initiation. No live binding or service is installed. An added actual local enrollment/SQLite test models lost selected-cancel response, cold reconcile, payload tombstone, wrong-recipient denial and isolation of a second valid recipient. Full Android composition and UI remain unqualified.

## Normal selected review composition (default disabled)

[Normal composition and gates](../../docs/MEETING_AGENT_REVIEW_CONTROLLER.md#normal-selected-meeting-composition-still-disabled): normal detail now uses the same reviewed V2 admission core as the lab, a fresh independent local REOPEN of the exact saved section, current recipient/enrollment authority and separate one-use visible consent. MainActivity's optional combined Settings/selected host remains null; legacy selected factory not activated. Settings-only Disconnect must synchronously retire selected review leases before its worker cancellation, and close review is not remote revoke. Default product ASR trust pins, live identity binding, mobile cancellation/tombstone, normal-package durable store and actual Android/provider tests remain held. Actual synthetic normal host 74 assertions including typed failed-open cleanup/throwing-close denial, and Settings-only retirement12 pass; process-wide token reservation also holds local media across Activity recreation while opening/draining, and sticky unknown cleanup protects subsequent admission; shared lab and previous wire evidence remain separate. No production registration or transfer.

## Normal-package private durable result reference (unregistered)

[Separate normal selected result store](../../docs/NORMAL_SELECTED_RESULT_STORE.md): explicit pre-opened qualified private schema/lease, no startup DDL or legacy journey-store gate bypass. Exact owner/install/enrollment/recipient/meeting/seal/version scope, immutable receipt and review-only result, no raw transcript storage and no resend after unknown reserve/commit. Separate explicit old-owner withdrawal immediately retires local publication fence, then durable cancel-pending clears payload and permanently blocks normal read/return; metadata-only exact authenticated acknowledgment changes pending to canceled. No actual wire invocation, provider, normal caller, real data or Android runtime. Explicit provisioning/migration design only; SQLite synthetic host and API36 source evidence are separate.
