# inPersonMeetKit Android MVP

Android native Java client, Android 8+ (API 26; compile/target 35). A debug-signed APK was compiled and packaged using official JDK 17, Android API 35 and build-tools 35.0.0 archives verified against publisher checksums. No real meetings, remote services, credentials or account are bundled.

## Run and test

Install Android Studio with SDK platform 35, Android build tools and JDK 17. Open this Android directory as a Gradle project; use Gradle 8.9 with Android Gradle Plugin 8.7.3. Build with `gradle :app:assembleDebug` (or use Build APK in Studio); install on a test Android device before real use. Alternatively, set JAVA_HOME and ANDROID_HOME and run `./build-debug.sh`. The script compiles Java, packages resources, dexes, aligns and debug-signs the APK with official Android tools. The direct build completed, the APK signature and alignment passed, and package metadata confirmed the expected launcher and API level. It has not been installed or run on an Android device or emulator; Gradle build path is untested. Build signing uses a development key, not a Play/release key.

The pure Java transport origin policy test passed all 14 cases:
```bash
tmp=$(mktemp -d)
javac -d "$tmp" app/src/main/java/com/inpersonmeetkit/app/ServerOrigin.java tests/ServerOriginTest.java
java -cp "$tmp" com.inpersonmeetkit.app.ServerOriginTest
rm -rf "$tmp"
```

## Behavior
- Explicit consent checkbox; start only when microphone and visible notifications are available. Notification says preparing before capture actually starts and reports recording or microphone-stopped status afterwards. Native microphone foreground service means the explicitly started recording is not coupled to the Activity; `START_NOT_STICKY` prevents silent restart after process loss. Actual device lock-screen behavior, OS throttling and permission revocation still require testing.
- Pause stops/releases the recorder before hashing or sealing. Resume starts a new segment only from the same running, explicitly paused meeting. Segment identity, start time and filename are journaled atomically before MediaRecorder opens the output; successful full stop and hash append the media and remove the journal in one manifest write. A failed stop or process death leaves the raw tail unverified; app reopening marks the unfinished session local-only and does not resume the microphone.
- Photo opens the camera app with one-time per-photo URI and app-private output; no gallery access. Notes, highlights, media timestamps and hashes are in atomic JSON, and finished raw media is retained. Interrupted segments are preserved locally and never silently included into an automatic upload.
- Save a private HTTPS origin and provisioned writer token once; changing the origin requires a new token and explicit confirmation. Automatic upload still requires a fresh per-meeting opt-in. Existing meeting destinations are immutable. The token is encrypted using Android Keystore and never placed in the manifest. No server key is bundled. A persistent network-constrained JobScheduler job is assigned to each meeting, pre-armed before the completed manifest is sealed. On job stop, its own cancellation is set and its connection is disconnected off the service main thread. Confirmed manifest/item responses are journaled; retry skips durable acknowledgements and submits completion again, reusing backend idempotence for uncertain requests. After an acknowledged manifest, a missing remote meeting is blocked rather than blindly re-created. Schedule rejection leaves a recoverable pending meeting; reopening the app or explicit Retry reconciles jobs. A process crash between remote acceptance and the local receipt can still require a repeated request; a full cross-system exactly-once guarantee is not claimed. The client reports uploaded/processing queued, not agent delivery. Permanent HTTP rejections are blocked pending an explicit retry. TLS verification remains on and redirects are forbidden. A locally finished meeting stays local unless deliberately configured in advance; there is no camera roll scanning.
- Interrupted session review lists saved and unverified raw audio/photos separately. User can try local playback of a selected audio file (a malformed tail may not play), then explicitly retain the session locally. Finished history supports a user-selected ZIP via Android Storage Access Framework; JPEG/audio raw bytes and a sanitized manifest are included, unverified raw media remains labelled, and endpoint/token references are excluded. Exported copies cannot be revoked by this app. No silent upload of recovery files. Storage cleanup, full photo viewer, waveform timeline and precise recovered-tail timestamps remain later work.
- Production pilot must verify on hardware: denied permission, recording through screen lock, pause/resume audio gap, repeated pause, full-size camera while recording, app interruption, rotation, low storage, offline finish & reboot, retry, duplicate completion, scoped token failures, and backend integrity with synthetic files.


## Foundation qualification (candidate)
The capture service worker handles recorder and hashing; Activity worker performs persistence, active-state refresh, bounded recent-history reads (at most 20 initially; requested more on explicit tap), and photo hashing. Playback and explicit export are off the UI thread. No performance percentage is claimed: matched 5-, 45- and 120-minute small/typical/large phone journeys, display lock, repeated pause/resume, recording/mic interference, Android Active apps Stop and force-stop/reopen, camera cancellation and rotation, process death before/after segment closure, interrupted export and malformed tail playback, independent two-meeting scheduled upload/retry, completion conflict, and app-offline restart remain instrumented/physical qualifications. Use design review targets: pause mic release p95 ≤300 ms, local UI response p95 ≤150 ms, no UI-thread hashing/traversal or unauthorized media disclosure. Not device-tested.

Host tests (with test doubles, not Android instrumentation) can be run using JDK 17 or later. For metadata/ZIP tests, provide the verified org.json 20240303 JVM jar outside the repository and keep Android doubles out of the app build:
```bash
tmp=$(mktemp -d)
javac -d "$tmp" app/src/main/java/com/inpersonmeetkit/app/{ServerOrigin,FoundationPolicy}.java tests/{ServerOriginTest,FoundationPolicyTest}.java
java -cp "$tmp" com.inpersonmeetkit.app.ServerOriginTest
java -cp "$tmp" com.inpersonmeetkit.app.FoundationPolicyTest
# Set JSON_JAR to org/json/json/20240303/json-20240303.jar from Maven Central
javac -cp "$JSON_JAR" -d "$tmp" $(find tests/jvm-stubs -name '*.java') app/src/main/java/com/inpersonmeetkit/app/{FoundationPolicy,MeetingStore}.java tests/MeetingStoreContractTest.java
java -cp "$tmp:$JSON_JAR" com.inpersonmeetkit.app.MeetingStoreContractTest
rm -rf "$tmp"
```
These tests exercise actual Java metadata and policy logic with synthetic bytes, but do not prove Android AtomicFile behavior, MediaRecorder/MediaPlayer, Activity or JobScheduler lifecycle, permission, or real background capture.
