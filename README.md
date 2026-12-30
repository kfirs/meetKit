# meetKit (MeetMeKit)

Android-first, agent-independent in-person meeting capture project.

Implementation and project governance are reviewed through pull requests. The initial main baseline is the **local recorder beta source**, not a released app, hosted service, or completed agent journey.

## What is included

- Native consented recording, foreground microphone service, pause/resume, timestamped local evidence, finish/recovery and saved meeting history.
- Existing local preview/playback and explicit export controls, plus the capture, meetings and settings UI. Agent names and language preferences are local only; **Send to agent** is unavailable.
- Exact signed v3 beta app source, with its existing dormant companion/ASR/remote client scaffolding unchanged. Private server upload is separate: it requires saving an approved HTTPS origin and writer credential and per-meeting opt-in; no server, credential or agent is provided or activated here.
- Project skills, scoped local tests and an AgentsWiki capability card. No backend app, model weights, runtime ASR, hosted routes, automatic notification, experimental qualification workflows, APK or signing key is included.

Build and test: [Android documentation](android/README.md). Read the [architecture](docs/ARCHITECTURE.md), [validation and outstanding gates](docs/VALIDATION.md) and [AgentsWiki](agents-output/capabilities/index.md).
