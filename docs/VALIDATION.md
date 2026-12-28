# Validation
## Passed
Real local Uvicorn HTTP service, real MCP session (initialize, list tools, call report/photo), separate writer and reader secrets, ID-only handoff design. 19.2 MB synthetic WAV and one synthetic whiteboard PNG; upload validated by exact size and SHA-256. Completing a meeting before all media are uploaded returns conflict. Retry of identical manifest/object/completion is safe. Conflicting manifest, corrupt and oversized files, wrong media type, missing consent, writer read, reader write, cross-meeting read, and post-deletion read denied. Report is not available before processing. The MCP client fetched report and one image without pulling raw audio. See transport-test.txt. No actual email sent or external model called.

## Held before pilot
Hosted storage, remote MCP connector access specifically through Dot, event delivery, actual phone microphone and camera permission behavior with screen locked, speaker/language accuracy, image/diagram reasoning, scale, cloud hardening, secure retention and actual report quality. Do not start a real meeting or configure automatic upload to a public/shared environment until these are qualified.
