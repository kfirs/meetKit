# Exact product stock system Camera2 / virtualscene-only qualification

Parent 32d12dcea5a801aa3a456c8800c8c6401d8d9c72, reviewed camera retention V3
product bytes unchanged. Separate branch codex/meetmekit-stock-camera-qualification.
No fixture responder, no changed camera intent, no additional manifest permission,
no product code change, no APK release or physical-device action.

Android 11+ implicit IMAGE_CAPTURE may resolve only to a preinstalled system camera;
official Android behavior: https://developer.android.com/about/versions/11/behavior-changes-11#media-intent-actions
The earlier dedicated synthetic-provider run 52634550064 safely held on unknown
responder, before fixture Save. This experiment uses the original actual product
intent, and confirms installed exact Camera2 CaptureActivity system APK.
No app install or alteration of the system camera, no permission pregrant, no ADB
root/unroot, no default-handler changes. Unknown foreign responder or permission
dialog holds. If the stock Camera2 first-run location dialog is exactly known,
explicitly decline location tagging using the native negative control only.

Pinned official SDK/API35 emulator, fresh dedicated AVD + loopback-only host namespace,
ordinary guest UID, exact unprivileged pinned SDK QEMU executable, exact full runtime
argv (software virtualscene back, front none, no file/webcam/qemu overrides), no
/dev/video*, /dev/media*, /dev/v4l or /dev/snd, fresh HOME/AVD, no custom image, scene,
file, webcam, host device or personal data. Emulated/VirtualScene software source:
https://developer.android.com/studio/run/managing-avds and official AOSP emulator
help https://android.googlesource.com/platform/external/qemu/+/emu-master-qemu/android/android-emu/android/help.c
Configuration proves software-only intended source, not exact virtual-scene pixels;
emulator may fall back to software fake camera if virtualscene is unsupported.
No claim of pixel-identity, real Samsung output quality or descriptor closure.
Raw photo bytes never exported outside the guest/host ephemeral namespace;
no screenshots/artifact upload.

Actual user-like path: fresh app negative unconsented Start; visible consent and
normal product mic+notification permission; affirmative ACTIVE AppOps/notice and
journal. Exact visible Take photo, explicit local-only confirmation and exact
preinstalled system Camera2 resolver. One actual uniquely owned 48dp shutter
and confirmation in native capture Activity, after paired current focus/owning
Activity, observed safe insets and two identical full target bounds. Stock Camera2
uses shutter_button ("Shutter"), done_button ("Review done"), cancel_button
("Review cancel") as documented in AOSP Camera2 layouts/ButtonManager/strings:
https://android.googlesource.com/platform/packages/apps/Camera2/+/refs/tags/android-8.1.0_r22/res/layout/bottom_bar_contents.xml
https://android.googlesource.com/platform/packages/apps/Camera2/+/2eb8298/src/com/android/camera/ButtonManager.java
https://android.googlesource.com/platform/packages/apps/Camera2/+/5d241fcb2e86a6a36ba1906894064550e45a0e80/res/values/strings.xml
No blind or text-only camera fallback. For stock immersive camera only, exact authoritative API35 insets and
current owner root window geometry determine the safe area; missing, malformed
or foreign overlay evidence does not qualify. Shared no-camera proof unchanged.

Exact current product photo journal and retained-source request receipt; actual
canonical JPEG and retained staging source bytes initially match exact manifest
size/hash, independently decode full JPEG with pinned ffprobe/ffmpeg, positive
bounded dimensions and EOF. Explicit second photo shutter then cancel, distinct
request, no canonical canceled photo and stage retained, pause microphone and
affirmative release; exact journal and canonical saved file unchanged across pause,
resume, finish and cold reopen/viewer actual Close. Two strict actual AAC segments.
Explicit local-only synthetic Downloads ZIP (existing verified DocumentsUI selector)
contains only sealed photo/audio+manifest, retained sources count two, no stage,
upload or agent. Confirm no microphone/notice at end and destroy fresh guest/netns.
This stock journey DOES NOT prove adversarial late file descriptor writes,
new URI read-open denial, or OS stale callback routing. Those remain separately
testable with explicit test-only fixture variant / host contract regression.

Run 52637028701 reached ACTIVE then STOCK_CAMERA_SHUTTER_MISSING; cleanup
INACTIVE and teardown complete. This confirms neither a visible eligible shutter
nor a completed photo. AOSP bottom_bar_contents defines the shutter and capture
bar; the earlier failure combined many distinct causes into one HOLD. The next
candidate keeps the existing touch policy unchanged and emits only a fixed
read-only category at timeout, based on the exact already-owned current tree:
ID_ABSENT, ID_HIDDEN, DESCRIPTION_ONLY, CAPTURE_BAR_ONLY, CANCEL_BAR_ONLY,
CLASS_MISMATCH, DESCRIPTION_MISMATCH, DISABLED, NOT_CLICKABLE, BOUNDS_INVALID,
TARGET_SMALL, UNSAFE_INSETS, ID_AMBIGUOUS, NATIVE_DIALOG or NO_OBSERVATION.
No alternate selector or screenshots, hierarchy, arbitrary text, class or
bounds are exported. A missing or clipped target still does not get touched.

Run 52639101629 stopped at INSTALL:UI_DUMP_INVALID before the camera diagnostic.
The original shared dump helper parsed once. This scoped startup-only change
allows at most three read-only fresh uniquely named snapshots, each bracketed
by exact host/guest identity, focused product Activity, denied mic/notification
permissions, absent service/notice, no affirmative active AppOps. Invalid XML
only can retry; foreign or unknown owner, unexpected capture/permission state,
valid foreign tree, command or size failure remain HOLD. No input or action
is taken to obtain a snapshot and normal shutter selectors remain unchanged.
This is a handling improvement for the observed invalid XML, not a verified
cause of its production or evidence of actual stock capture.

Startup snapshots specifically require negotiated ADB shell_v2, non-PTY shell
with checked remote exit and empty stderr. Unique fixed path must be absent
(including symlink), the dump command must produce its known exact receipt, and
the resulting file must be regular and non-symlink; checked stat and bounded
read lengths must agree. Remote command/read or transport failure is not XML
and never retries. Only a successfully read malformed XML file may retry.

Run 52640132929 produced STOCK_SHUTTER_CLASS_MISMATCH after ACTIVE and exact
unique visible stock shutter resource evidence. No shutter touch happened.
Official Camera2 Android 15.0.0 r1 tagged and android15-release source
(retrieved directly from Gitiles format=TEXT, decoded fully) explicitly derives
ShutterButton from ImageView, does
not override the accessibility class, and forwards its visible click to the
shutter listener. The API35 framework ImageView.getAccessibilityClassName
returns the ImageView class. These are the source-backed reasons for adding
only android.widget.ImageView to the exact SHUTTER class allowlist:
https://android.googlesource.com/platform/packages/apps/Camera2/+/refs/tags/android-15.0.0_r1/src/com/android/camera/ShutterButton.java?format=TEXT
https://android.googlesource.com/platform/packages/apps/Camera2/+/refs/heads/android15-release/src/com/android/camera/ShutterButton.java?format=TEXT
https://android.googlesource.com/platform/packages/apps/Camera2/+/394baebc5579fa9c3f7e09bfbcac7ef666f6c002/src/com/android/camera/ShutterButton.java
https://raw.githubusercontent.com/aosp-mirror/platform_frameworks_base/android-15.0.0_r1/core/java/android/widget/ImageView.java
The specific installed runtime class was not exported, so this remains a
source-backed candidate, not a runtime identity claim. Other classes or
resources still hold. All description, enabled, clickable, exact owner,
48dp, complete current safe bounds and fresh native dialog guards remain
unchanged. DONE/CANCEL selectors remain unchanged, no fallback touch.

Run 52641353355 reached STOCK_SHUTTER_UNSAFE_INSETS after all preceding
shutter properties passed. The earlier conservative parser reserved status
and navigation bar frames even when authoritative mVisible=false. Android
API35 InsetsSource.calculateVisibleInsets uses visibility and returns no
insets for hidden sources; immersive mode can temporarily reveal bars:
https://raw.githubusercontent.com/aosp-mirror/platform_frameworks_base/android-15.0.0_r1/core/java/android/view/InsetsSource.java
https://developer.android.com/develop/ui/views/layout/immersive
https://developer.android.com/reference/android/view/WindowInsets.Type
The revised stock-only parser still requires both exact valid bar sources,
reserves every positively visible bar/IME and all nonempty systemGesture,
mandatorySystemGesture, tappableElement and cutout frames (including hidden
gesture/tappable sources), requires positive gesture source inventory and
exact edge hints; missing, malformed, unexpected sources/overlays hold.
It intersects actual current own-root window bounds with display safe area.
Every stock touch retains exact semantic selector, unique current owner,
48dp minimum (native special location decline remains 32dp), full target
bounds stable across three fresh observations, current focus and safe bounds.
No touching reserved edges. If actual shutter still intersects mandatory
or any active/reserved geometry, it still holds. Source evidence does not
establish actual bar or gesture state for the prior run.

Run 52642810344 reached PHOTO_SUCCESS:CAMERA_INSETS_UNCONFIRMED with ACTIVE
and cleanup INACTIVE, but the wrapper collapsed the exact underlying parser
reason. This next-wave one-shot is explicitly diagnostic-only after the
normal fresh synthetic product opens the stock preview. It does not touch
shutter, Review, location prompt, or any camera control. At the same exact
stock Activity and fresh pending staging proof, one authoritative stock
insets input is passed to the unchanged parser. Only a fixed reason enum
from that parser is emitted; on valid display proof, existing safe-tree,
owner-root and exact shutter predicate may categorize readiness read-only.
Unknown errors, owner changes and foreign/overlay state hold. No raw
geometry, IDs, text, screenshot, or hierarchy leaves the isolated guest.
Even SAFE_TARGET_PRESENT is still PHOTO_SUCCESS:HOLD, no photo captured
and no stock capability claim. Existing finally removes the synthetic
product/guest, with microphone inactivity proof or explicit UNKNOWN.
