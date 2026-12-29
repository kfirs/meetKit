# Living Meeting · native synthetic demo

This is **presentation-only**. No microphone, camera, recording, model call, real report, connector, network request, notification, agent action or persisted media is used. Every timer, waveform, whiteboard, transcript excerpt, receipt and draft is fictional. Use fictional text in sample fields.

## Open it

- In an ordinary Android development build, the existing launcher and capture app are unchanged. When no real meeting is active, tap **Explore Living Meeting demo · no recording**. The demo Activity is non-exported, a separate native screen, and no production capture/store/upload implementation changed.
- For a safer standalone review, run `./build-demo.sh` from Android directory (official JDK 17 and Android API 35/build-tools 35.0.0 configured). It compiles only the three presentation classes and packages separate application ID `com.inpersonmeetkit.demo`, with **no declared permissions, network, provider, service or real recorder code**. It does not replace `com.inpersonmeetkit.app`. The standalone app's launcher is the sample demo, not a change to the production app's launcher. The APK is development-signed; actual installation and screen inspection remain to be done.

## Walkthrough

1. **Settings → Agents**: fictional Review agent is already configured; add optional Dot or Project Assistant sample and choose one default for future owner-started meetings. This is independent of a meeting. The demo never creates real credentials or connections. The Meetings library preserves sample configured list, default and separate previous meeting states in memory; a cold process start resets all fictional state to the two seeded examples.
2. **New meeting**: configured default is selected, and the owner may choose another configured agent or local only. Automatic transfer stays off unless explicitly selected for this meeting. A fictional verified **Sample agent request** identifies the initiating configured agent, asks for the same deliberate confirmation, and defaults to returning only to that agent. Selecting a future account default does not change an active meeting; no agent request starts a real capture or transfers anything silently.
3. **Capture**: inspect amber/lilac native waveform, active timer, break counter, photo/note/mark thumbnails and chronology. On a typical portrait screen, controls stay in the thumb area; large fonts/narrow/landscape switch to scrolling stacked controls and a smaller decorative ring. Pause freezes the synthetic active clock and marks any new demo moment as break evidence.
4. **Finish demo**: seal the local sample and make its evidence immediately available. MeetKit does not analyse it. The selected agent alone would process the capture after handoff; auto handoff happens only on prior explicit fictional opt-in. Otherwise press **Send to agent** (owner-started; choose a configured agent, preselected from the meeting/default) or **Send back to agent** (initiating verified sample agent only). A scope-confirmation sheet precedes simulated manual handoff. The sequence distinguishes request, acceptance, reviewing and returned fictional insights, without real connection or notification.
5. **Replay / Agent**: select a seeded source; only fictional exact quoted evidence has a bounded silent position preview. Approximate or break-only evidence shows no linked audio. Returned sample decision and draft link back to the two seeded evidence chips; missing owner/deadline stay explicit. Review/edit/keep or dismiss the local draft. No GitHub issue or external action is created.

## Previous meetings

The Home screen is Meetings. It includes two distinct seeded examples (local-only and returned agent insights) and newly completed samples. View any entry, replay fictional evidence, inspect notes/photos, or open only that meeting’s returned agent response. Handoff statuses advance independently, including while another meeting is in view. Sample drafts and chosen/initiating recipients remain meeting-specific; shared Settings apply only to future choices. No second simulated recording while another is active; reopen it from Meetings. The library retains up to 24 sample entries per app process, without files, database, preferences, network or real agent.

## Native port contract and qualification

The sample state is not a production state authority. Production ViewModel/Compose (or native Views) should render immutable snapshots/events from the reviewed capture journal, authoritative timeline/repository and actual agent consent/verified receipts, with stable event IDs and uncertain/break evidence. Demo timing uses monotonic elapsed time; no synthetic timer or status may be reused as actual capture, recording or handoff status. Native app settings must store real authorized connections using separately reviewed secure integration, and an agent-invoked meeting must obtain actual owner consent with fixed initiating-agent identity; the demo merely illustrates that interaction.

Native controls are designed with ≥48dp minimum touch targets, wrapping text, insets, headings, no mandatory animation and system reduced-animation preference plus a demo Settings toggle; decorative orbital duplicates are excluded from accessibility and the chronology provides equivalent controls. Physical Android rendering/accessibility, root font 150–200%, 320/360/390/430dp, landscape, TalkBack/focus, RTL/localization and actual frame timing have not been tested. No screenshots or benchmark gains are claimed.

Host test (JDK 17+):
```bash
tmp=$(mktemp -d)
javac -d "$tmp" app/src/main/java/com/inpersonmeetkit/app/LivingMeetingDemoState.java tests/LivingMeetingDemoStateTest.java
java -cp "$tmp" com.inpersonmeetkit.app.LivingMeetingDemoStateTest
rm -rf "$tmp"
```
The host test exercises actual presentation state: consent, configured choices and account default, initiator freeze, local-only/explicit auto, pause/break timing, capture/receipt/agent insights separation, scope-confirmed manual delivery, bounded silent preview, local draft, and bounded in-memory history. It does not test Android layout/runtime, real media or production agent semantics. The integrated and standalone APK package/manifest checks establish build structure only. Independent native UI review and physical/rendered-device checks remain before connecting it to real capture.

## Local qualification result (29 Dec 2026)

The prior baseline had 66 deterministic checks; the history candidate now passes 67 checks including independent previous meeting content, returned insights and retained capture state. The exact Android sources compiled locally via Eclipse ECJ 3.39.0 (Java 8 target on OpenJDK 21) against the official API 35 and build-tools 35.0.0 archives verified against their published checksums. The integrated and standalone packages were assembled/dexed, debug-signed (v2/v3 verified) and zipaligned. The standalone manifest reports package `com.inpersonmeetkit.demo`, no uses-permission entries, one demo launcher Activity and no service/provider. All 73 DEX class descriptors belong to the three LivingMeetingDemo classes and nested/synthetic helpers. The integrated app reports `com.inpersonmeetkit.app.MainActivity` as its unchanged launcher. The JDK17 wrapper script itself is not executed here (equivalent ECJ/native tools were used). Physical-device launch, rendered screenshot, accessibility, usability and runtime remain pending. No microphone or real agent was used.
