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
- Explicit consent checkbox; start only when microphone and notifications are available. Notification signals recording or paused. Lock-screen recording uses native microphone foreground service. Actual device lock-screen behavior, OS throttling and permission revocation still require testing.
- Pause finalizes current AAC segment and releases recorder. Resume starts a new segment and adds a resume marker. Break audio is not captured.
- Photo opens the camera app with one-time per-photo URI and app-private output; no gallery access. Notes, highlights, media timestamps and hashes are in atomic JSON, and finished raw media is retained. Interrupted segments are preserved locally and never silently included into an automatic upload.
- Save a private HTTPS origin and provisioned writer token once; changing the origin requires a new token and explicit confirmation. Automatic upload still requires a fresh per-meeting opt-in. Existing meeting destinations are immutable. The token is encrypted using Android Keystore and never placed in the manifest. No server key is bundled. A persistent network-constrained JobScheduler job submits the manifest, individual files, then completion; relies on server-side idempotence for retries. The client reports uploaded/processing queued, not agent delivery. Permanent HTTP rejections are blocked pending an explicit retry. TLS verification remains on and redirects are forbidden. A locally finished meeting stays local unless deliberately configured in advance; there is no camera roll scanning.
- Finish interrupted meeting locally if service is killed. No silently discarded raw files. A user-facing storage cleanup/export/history detail screen, credential reconfiguration, retry cancellation, and recording recovery/replay UI remain subsequent work.
- Production pilot must verify on hardware: denied permission, recording through screen lock, pause/resume audio gap, repeated pause, full-size camera while recording, app interruption, rotation, low storage, offline finish & reboot, retry, duplicate completion, scoped token failures, and backend integrity with synthetic files.
