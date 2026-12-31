# MeetMeKit Privacy Policy

**Effective date:** December 31, 2026  
**Application:** MeetMeKit (`com.meetmekit.app`)

MeetMeKit is an in-person meeting capture application built around explicit participant consent, visible recording controls, and local-first app-private storage, with optional owner-configured network transfer routes.

## 1. Data Processed by the App

When you explicitly start a meeting after confirming participant consent, MeetMeKit creates and stores the following data in **app-private storage** on your device:

- **Audio recordings** (`.m4a`) recorded while an active meeting session is running.
- **Photos** (`.jpg`) captured only when you explicitly tap **Take photo**. MeetMeKit does **not** scan or access your device camera roll or photo gallery.
- **Text notes, timestamps, and marked moments** entered explicitly during a meeting.
- **Local display preferences** (optional agent display names and preferred transcript language labels stored on-device).

MeetMeKit does **not** include advertising SDKs, analytics trackers, location collection, contacts access, or covert background recording.

## 2. Explicit Consent, Foreground Service, and Screen-Off Recording

- Recording starts **only** after all participants agree and you explicitly tap **Agree & start meeting**. There is no prechecked or remembered consent flag; if Android prompts for microphone or notification permissions, grant them and explicitly tap **Agree & start meeting** again.
- While recording is active, MeetMeKit runs a typed Android **microphone foreground service** (`FOREGROUND_SERVICE_MICROPHONE`) and displays a visible ongoing notification with **Pause microphone** and **Finish meeting** controls.
- **Screen-off and background continuation:** Because meetings often run with the phone locked or while switching apps (for example, to take a photo or reference notes), the microphone foreground service **continues recording while the screen is off or MeetMeKit is in the background** until you pause or finish the meeting (or an interruption/error stops capture).
- Pausing or finishing releases the microphone. MeetMeKit never automatically starts or resumes recording from a remote command or after process/device restart.

## 3. Optional External Transfer Routes (Private HTTPS Server & Optional Agent Delivery)

By default, finished meetings remain strictly on your device. However, MeetMeKit contains or may enable optional owner-configured transfer routes that transmit meeting data off-device **only when explicitly configured and authorized by the owner**:

1. **Optional Private HTTPS Server Upload:**
   - If you explicitly save your own HTTPS server origin and writer credential in **Settings** *and* separately opt in to automatic upload for a specific meeting before starting, MeetMeKit uploads that meeting's manifest, audio recordings, photos (when eligible), notes, and timestamps to **your configured HTTPS server** via Android's `JobScheduler` (including when the app is in the background once network connectivity is available).
   - Destination bindings are immutable per meeting, TLS verification is enforced, and HTTP redirects are disabled.
   - No default backend server or bundled credential is shipped with MeetMeKit.
2. **Optional / Future Owner-Authorized Agent Delivery:**
   - In the current local beta package, **Send to agent** and local transcription handoff are disabled. If an owner-authorized agent delivery or selected-transcript route is later enabled and explicitly invoked by the owner for a specific meeting, only the owner-approved meeting scope (such as a selected transcript or approved meeting payload) is sent over HTTPS to the owner-configured destination.
3. **User-Initiated Local Export (ZIP):**
   - You may export a finished meeting as a ZIP archive to a destination you choose using Android's Storage Access Framework (SAF). Endpoint origins and writer token references are excluded from exported ZIP archives. Once exported outside MeetMeKit's private storage, exported copies cannot be revoked by the app and are governed by your chosen destination.

## 4. Security and Backup / Transfer Exclusions

- Optional writer tokens saved in Settings are encrypted at rest using the **Android Keystore** (`AES/GCM/NoPadding`) and are never written into meeting manifests or ZIP exports.
- Sensitive text inputs disable personalized keyboard learning (`IME_FLAG_NO_PERSONALIZED_LEARNING`), credential fields disable autofill, and edit fields are excluded from view state saving.
- Android cloud backup and Android 12+ Device-to-Device (D2D) migration are explicitly excluded across all storage domains (`allowBackup="false"`, `backup_rules.xml`, and `data_extraction_rules.xml`).

## 5. Data Retention, Migration, and Deletion

- Local recordings, photos, notes, and preferences remain in app-private storage on your device until you clear MeetMeKit's app storage or uninstall the app.
- Installing `com.meetmekit.app` alongside an earlier `com.inpersonmeetkit.app` beta creates a separate Android app installation; `com.meetmekit.app` does not read or delete data from the earlier package.
- Data transmitted to an owner-configured private HTTPS server or future owner-authorized agent destination is governed by that destination's retention and deletion controls.

## 6. Children's Privacy

MeetMeKit is intended for adult professional and personal meeting capture and is not directed at children under 13 (or the applicable age of digital consent in your jurisdiction).

## 7. Contact

For privacy questions or support regarding MeetMeKit, contact the developer through the support contact listed on the Google Play Store listing or via `https://github.com/kfirs/meetKit`.
