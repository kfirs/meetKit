# Permissionless Android workflow instrumentation prototype
Source baseline: prior R4 permissionless synthetic lab (actual native ASR, signed manual local return and cold read previously qualified); exact product Java inputs pinned from isolated F2 candidate c475d6362213f3fa427a1ea05cea60fc19908a2b. No app source edits, no production build, no hosted workflow.

## What this proves if run successfully
- In a distinct fresh permissionless package, explicitly Create and finish synthetic meeting journal. Real CaptureOwnership and MeetingStore APIs create random meeting/segment IDs, journal before file write, commit fixed AAC bytes with actual SHA and normal **no audio proof** Finish. Check active owner release, sealed local manifest with no product audio completion/witness.
- Install offline fixture model, transcribe fixed synthetic AAC. This invokes the actual previously reviewed Android decoder/model; the R4 synthetic worker uses a byte-identical fixed fixture copy, not the product recorder. The test-only bridge checks its exact matching digest against the real product journal before/after worker publication and every result/consent recheck.
- Explicitly Share with scripted test fixture then Check scripted fixture result. This is not an AI summary. Manual reviewer transport is authenticated local test-file return only; no account/provider/network. The selected wire meeting UUID is the actual journal identity, with domain-separated version derived from actual journal manifest, exact source hash and R4 selected text version.
- Force-stop and cold relaunch package; reopen transcript and check result. Both are tied to exactly the same current journal.
- Confirm no normal writer witness, no microphone/camera, no user data; output says synthetic not recording.

## Required negative tests before claiming runtime qualification
Fresh isolated app data; reject repeated Create / partial unfinished state / changed AAC / changed final manifest / extra media; reject stale selection, canceled or backgrounded consent, wrong recipient/result, changed version. Verify no product audio completion witness field or private proof directory. Cold check exact result and same meeting UUID. Existing R4 fixed-synthetic lab tests remain separate and are not claimed against this changed artifact. Product normal recorder path, native capture release and actual gRPC virtual mic remain separate tests.

## Build/run status
Only source/manifest/fixture static checks (5) and Bash syntax were run. No Android SDK/compiler currently attached in the cloud workspace. Do not claim compilability/runtime until independently built against exact pinned 88 source files and SDK/model closure. Build-x86 remains manually invoked after separately approved exact dependency preparation. No workflow supplied or automatic dispatch.

## Independent journal-bound host receipt and manual result
The former R4 fixed-UUID verifier/helper are superseded in this delta. After
the runner independently admits the fresh permissionless test package and
sole isolated emulator, export its **sole** exact private meeting directory
read-only into a new private scratch directory named with the observed UUID.
Only the exact manifest and committed AAC may be copied. No untrusted input
or real user meeting; no public artifact. Separately observe empty active
owner and absent product witness. Re-read and re-export the same exact
journal before/after each operation and at cold reopen (do not reuse a stale
snapshot). Store only finite hash/metric receipts publicly, never raw files.

```sh
python verify-fixture-journey-ui.py --exact-synthetic-ui-xml /private/ui.xml \
  --exact-journal-dir /private/<observed-random-meeting-uuid> --phase ready
python author-manual-fixture-return.py --exact-journal-dir /private/<observed-random-meeting-uuid> \
  --exact-synthetic-exchange /private/manual-fixture-exchange-v1 \
  --independently-authored-insights /private/authored.json \
  --fresh-response /private/response.json
python verify-fixture-journey-ui.py --exact-synthetic-ui-xml /private/cold.xml \
  --exact-journal-dir /private/<observed-random-meeting-uuid> --phase cold \
  --expected-manual-response /private/response.json --expected-manual-response-sha256 <original-helper-output-sha256>
```

The helper validates independently observed UUID, exact raw manifest, actual
AAC hash, derived seal/version, deterministic request receipt and ready/key
binding before signing. UI verifier independently recomputes model version
and exact result display. It does not attest HMAC cryptographically; Android
R4 route checks it with the private test key. Keep temporary key/response
private. The host oracle checks expected response digest pinned by runner,
never merely accepts any random UUID or matching visual label.

### Portable compile/run
Use previously approved exact SDK/JDK21 and Sherpa runtime/model closure.
Materialize R4 base and this source delta in a fresh isolated directory,
verify hashes, apply delta, stage reviewed assets and invoke build-x86.sh
against exact product Java source c475d636. Verify x86_64 APK exact SHA,
distinct package, zero permissions/manifest components except lab Activity.
If a compiler or AVD unavailable, report HOLD; no hosted fallback without
separate approval. On Windows use dedicated existing approved local emulator
with no physical mic/camera; no remote network, no installing on a user phone.
