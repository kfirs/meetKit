# Issue #15 platform privacy and Back candidate

Base: main `bf178bb3dfe87d28ddf199b0e6fc4a899cc433dd`, tree `848c739b502d0c1e05dcfe568b3980d7077159ca`. This source-only change addresses findings 1, 5 and 12. It does not enable capture, upload, agent routing, application restore, or any new permission.

- Android 13+ MainActivity uses a dynamic `OnBackInvokedDispatcher` callback only for an actually visible, resumed, selected meeting detail. Each selection generation retires preceding registrations; a committed callback retires before closing detail, and stale callbacks are ignored. Root and other tabs keep the system behavior. API 26–32 keep the existing legacy Back handler. The explicit app detail Back remains available. The demo activity's existing opt-out is unchanged.
- The manifest retains allowBackup=false and references explicit legacy backup and Android 12+ cloud/device-transfer exclusion rules. Android's official documentation notes device-to-device transfers may ignore allowBackup=false on some OEMs; all documented storage domains are excluded in both new sections and the older rule. This does not disable user-authorized exports, and no OEM transfer runtime is claimed.
- Common text fields request `IME_FLAG_NO_PERSONALIZED_LEARNING`; password/credential fields additionally request `IMPORTANT_FOR_AUTOFILL_NO`. Existing password input type and disabled view state save remain. Android keyboards may ignore the learning request; this is not a guarantee against keyboard retention.

Official guidance:
- [Predictive Back](https://developer.android.com/guide/navigation/custom-back/predictive-back-gesture)
- [Android Auto Backup](https://developer.android.com/identity/data/autobackup)
- [EditorInfo IME flag](https://developer.android.com/reference/android/view/inputmethod/EditorInfo#IME_FLAG_NO_PERSONALIZED_LEARNING)

Validation scope: pure Java lease registration regression, source XML/manifest checks, API35 Java compile and resource link. No emulator, no real recording, no live account, no device transfer or IME qualification. Release gates: actual API 33/35 committed and canceled gestures in detail, back at root and across modal/lifecycle transitions; API26–32 legacy detail/root; verify Android backup inclusion/restore on supported emulator profiles and OEM D2D scope; inspect editor flags using a synthetic IME. PR14 and PR17 share MainActivity and must integrate/review these lifecycle/field hunks against their eventual exact merge baselines. Other Issue #15 lanes own capture, uploads, camera/privacy separately.
