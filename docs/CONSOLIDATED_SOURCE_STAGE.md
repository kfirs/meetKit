# Consolidated source stage (not a release)

This source-only integration combines exact existing reviews without changing their branches:

- Main baseline `bf178bb3dfe87d28ddf199b0e6fc4a899cc433dd`.
- App chain #24→#25→#27→#28, exact head `04bff8f883350e74767aa5e9e59f4082da4cdcfe`, tree `aeb372fb1cdbeeecc6eab2d83d60b886d684152a`.
- Disabled local backend reference and enrollment chain #16→#26, exact head `e6794e7139f27ee55280c70eb540a2edc31fabf0`, tree `10f8113cbc8f5ec182a5dcc9af07a96750c5c1b2`.
- Shared build metadata/hygiene #23, exact head `20722b919121d6d5666fc6b8503df8cff5c9313d`.

The two capability-index links are retained; repository orientation and Android README reflect the presence of disabled backend code, not service activation. API compatibility guards and prior pairing/lease/consent/identity checks remain unchanged; app Java/resources/manifest are exactly #28. Build metadata changes are exactly #23; the manual build can be explicitly unsigned. Application ID/namespace `com.inpersonmeetkit.app`, API 26/35 and version 3 remain unchanged. No #22 migration or signing, no new workflows, no endpoint mount, no provider or host configuration. The disabled local backend is not an authorized deployed application. No actual audio/meeting data, model assets, credentials or APKs are included.

## Actual evidence and gates

Independent #24 D1 normal recorder proof: [run52939210137](https://github.com/kfirs/meetKit/actions/runs/52939210137), an older exact isolated virtual-only build; not this merged source. #25 source was independently reviewed for consent/refresh/theme/date; runtime still separate. Earlier product-shaped synthetic fixture transcribed and cold-reopened actual selected insights, but was not normal recorder positive-speech ASR or external provider. #27/R3 independently passed actual host Java→local ASGI synthetic lost begin/confirm/cancel response, scoped request/result, cold metadata read and revoke. No actual Android owner enrollment UI/journal, fresh authority-backed production transport or provider/wake evidence. #28 API compatibility passed source/API35 compile and link, not actual API36 Gradle lint/device qualification.

On this exact integration, author local synthetic Android Python source/SQLite 96/96, backend+wiki 36/36 and capability structural validator passed. Shell syntax passed. Any later unsigned compile/host check is recorded separately by exact source hash; no runtime/deployment claim. Independent complete integration review remains required.

## Integration order and remaining work

Keep #24–28 and #23 exact frozen references until Kfir authorizes replacement or consolidation. A single later reviewed main-target PR can include their closure while preserving previous evidence; do not merge dependent drafts indiscriminately. Resolve the separate owner package/API36 decision and verify old-data migration before changing application ID. Qualify exact new D1 behavior, Android compatibility/accessibility/performance, normal selected positive-speech transcription, hardware, backend authenticated identity/durable storage, explicit per-meeting share and real return path independently. Zero-cost local-only manual agent pull is the first pilot; remote authenticated HTTPS relay requires separate authorization, with no public data link, no paid call, no automatic wake. See [agent connector pilot](AGENT_CONNECTOR_PILOT.md), [pairing settings](SETTINGS_PAIRING_UX.md), [API compatibility](API_COMPATIBILITY_FOLLOWUP.md), [build consistency](ANDROID_BUILD_CONSISTENCY.md).
