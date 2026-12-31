# Permissionless synthetic pairing UI lab (source-only)

The shipping MainActivity instantiates the same Settings panel with a **null** binding. It honestly reports unavailable; its existing selected-meeting Send action remains disabled. No real authenticated host is registered. A future trusted host must supply a verified connection (not a display name or upload token), separate owner/recipient authorization, current selected-source lease, fresh status and synchronous dispatch/UI invalidation; the panel contracts do not grant authority. User-selected transcript content must originate from a verified normal immutable seal, not this lab.

This separate experiment uses only the fixed synthetic meeting text and scripted local reviewer. No real inference, external endpoint, account, cookie, token or original media. The fixture origin is a reserved `.invalid` identifier and the fake bearer is accepted only by the injected in-process wire. Use actual reviewed enrollment client, Settings controller with canonical private CAS journal, configured transport, one-shot explicit selected envelope and durable pending/receipt/result through the same presenter. No regression to production data storage or proof. The test manifest's exact package is `com.inpersonmeetkit.app.pairinglab`, debuggable fixture only, zero permissions, launcher only. No production manifest entry, no physical capture, no real meeting.

## Build and test

Build only in disposable local workspace with independently verified API35 Android jar, build tools, ECJ 3.42.0 or JDK 17+ compatible compiler; use `build-unsigned.sh` (explicit paths, no tool fetch, no signing or ADB). APK is unsigned; QA must independently qualify an ephemeral test signer, exact package and zero permissions before a separate approved run.

The Java host fixture `tests/PairingPanelSessionTest.java` compiles against the exact product pure Java classes and `src/com/inpersonmeetkit/app/PairingFixtureBinding.java`, with org.json. It exercises default unavailable, missing consent, detach/reattach during a pending gesture, real enrollment, split scripted agent accept, owner confirm, exact selected preview/cancel/stale denial, durable selected receipt, pending result, typed scripted return, cold reattach, immediate local display retirement and cancellation. It is not Android SQLite/Activity evidence.

## Exact UI runtime acceptance to qualify later

1. Verify fixture APK exact package, zero permissions, no production activity or services and no host media/network. Launch; see explicit synthetic label.
2. Create connection. Waiting for scripted actor; no Confirm yet. Tap **Fixture actor: accept connection**, then **Check connection**. Verify waiting owner. Confirm exact selected synthetic recipient.
3. Open **Review selected transcript for sharing**. Preview exact recipient and complete fixed text, no media. Cancel once; inspect private SQLite metadata, no intent/receipt. Reopen preview and explicitly share. Check result before actor return; receipt pending, no result. Trigger **Fixture actor: return scripted result** and manually **Check selected review result**; actual saved scripted result appears.
4. Force-stop then cold reopen exact package; verified current synthetic slot/readback displays same persisted result with identical canonical receipt/result bytes. No automatic prepare/re-share.
5. Explicitly disconnect. Prior result immediately leaves the UI; request and original test-only bytes are retained, new share/pull unavailable. Cold reopen shows canceled state. No provider/remote activation or capture.

The fixture actor and private package/directory admission use a single bounded process-wide worker. Pause/rotation retires the exact pending actor ticket; a resumed Activity cannot admit another scripted actor call until the previous operation settles. Completion drains even if stale; it never retries or publishes an old success. `FixtureActorGateTest` covers pause/reattach with pending, stale duplicate completion, settled while paused and destruction. Reopening may read existing state but never invokes scripted actor acceptance/return or shares automatically.
