# Dedicated synthetic camera-provider qualification (not stock camera)

Exact parent: 7bc1afe158ccdf7392cbcf6c7312c0044101f085. Independent-reviewed
camera V3 source archive SHA256 d82b6221a20226421533f4e8f58ec224f56ac3c29366d233f1d5b144a194a9c4.
Only the dedicated branch codex/meetmekit-camera-provider-qualification may
receive the reviewed exact candidate/guard; no other release or PR11 changes.

This uses the actual product APK and native Android ACTION_IMAGE_CAPTURE
activity-result/URI grant path. A separately built and signed test-only
Activity is optically labeled and explicitly chosen by the visible resolver,
or accepted only if its exact component and matching caller are already active.
It has no requested permissions, no launcher, no instrumented product process,
no camera hardware invocation, no network, no user photos, no provider bypass.
Both AVD camera flags remain none. Virtual null audio and the previously
qualified capture runner guard are unchanged. Official software-emulated stock
camera UI and Samsung hardware/quality are **not** qualified by this experiment.

The fixture validates exact product caller, output authority/UUID URI and ClipData
grant, and uses only the once-granted synthetic staging FD. It writes a fixed public
160x120 neutral color-quadrant JPEG on the actual visible Save button after paired current native window/owning Activity and two identical full safe bounds; actual
visible Cancel returns without initial output. Both return through the normal
Activity result. A bounded delayed append writes fixed ASCII marker bytes through
that existing FD; after closing it, the fixture attempts only read-only open of
the same exact synthetic URI (no read) and must observe denied. The fixture writes
only its own bounded synthetic receipt and has no other permissions or data.

Actual journey:
- fresh package, negative unconsented Start, visible consent and exact native
  permission dialogs, real virtual-null-audio ACTIVE AppOps/notification/journal
- Take photo + explicit local-only confirmation; exact external responder,
  durable photo ID + request and still-empty stage, one user-like visible Save;
  exact canonical JPEG digest/bytes and early stage, later same old FD changes
  solely stage bytes; fresh URI reopen denied
- screen OFF/ON and active AppOps as previously qualified
- second explicit Photo + Cancel, distinct increasing request and empty source,
  no canonical canceled image; positive actual Pause/release, delayed canceled
  write only while mic remains off, old committed JPEG unchanged, no stage deletion
- explicit Resume and Finish, two strict EOF-decoded AAC segments, exact local-only
  sealed journal, selected history and saved photo modal/actual Close/reopen
- explicit owner Export local ZIP / Choose destination, exact installed CREATE_DOCUMENT resolver and paired native picker window, exact synthetic filename and Downloads toolbar using the separately cleared API35 local_export_proof helper (full 48dp), one visible Save.
  Only fresh isolated guest Downloads file read by exact filename; complete ZIP
  verifies 2 audio + 1 canonical JPEG + exact manifest with retained count 2.
  No .camera.tmp or .snapshot.tmp entry, no unknown files; no external artifact.
- force stop product and confirm inactive AppOps/absent notice, uninstall the
  separate responder, then destroy entire fresh isolated emulator/host netns.

This qualifies retained old **descriptors** after callback, distinct increasing
requests, actual cancellation and pause while a canceled retained source writes.
It does not simulate an Android stale Activity result by hidden dispatch. Wrong
request, same-request replay, interrupted recovery/copy races are host contract
tests and product source review; actual OS stale-result routing remains unverified.
No hidden launch, permission grant, foreign window tap, default-handler change,
or camera/media library scan. Unknown responder/chooser/permission/ZIP folder/
widget or evidence must HOLD without further action, not fall back to a real camera.
Guest and host are ephemeral, no actual user credentials/data, no paid call,
no outbound network after host namespace setup, no raw logs/screenshots/archive
uploads. No claim that a synthetic success qualifies stock-camera UI, descriptor
closure, disk quota, real audio quality, upload or physical smartphone usability.

Source checks: fixture local API35 ECJ/D8 APK packaging, signer and alignment
verification and binary manifest permission-free check; host contract tests cover
exact pending/request scope, local-only snapshot, wrong new bytes, ambiguity,
document destination, ZIP entry set, exact receipt sequence. Existing product
canonical staging/admission tests separate. Native device result only after
independent review, exact one-shot branch guard, actual running evidence.
