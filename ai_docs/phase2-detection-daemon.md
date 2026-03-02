# Phase 2: Detection Daemon — Calendar + Presence (Week 3–4)

## Goals

Get the detection daemon running with calendar pre-scheduling (Layer 1) and Teams presence detection (Layer 2), so meetings are automatically captured.

## Tasks

- [ ] Build calendar polling (Layer 1) with MSAL token refresh
- [ ] Build presence polling (Layer 2)
- [ ] Create `meeting_metadata` table population from calendar events
- [ ] Wire daemon to Meetily's start/stop recording commands
- [ ] Test: calendar event triggers recording automatically

## Implementation Notes

### Azure AD / MSAL Setup

The Graph client needs OAuth tokens. Use `azure-identity` with `InteractiveBrowserCredential` for initial auth, then cache the refresh token for headless daemon use.

```python
from azure.identity import InteractiveBrowserCredential
from msgraph import GraphServiceClient

credential = InteractiveBrowserCredential(
    client_id=config.graph.client_id,
    tenant_id=config.graph.tenant_id,
)

client = GraphServiceClient(credential, scopes=config.graph.scopes)
```

### Calendar Polling (Layer 1)

- Poll every 60 seconds
- Look for meetings starting within 2 minutes
- Store metadata (subject, attendees, join URL) in `meeting_metadata` table
- Trigger `START_RECORDING` at meeting start time minus 30 seconds
- Use meeting end time + 2 minute buffer for `STOP_RECORDING` (unless Presence still shows InACall)

### Presence Polling (Layer 2)

- Poll every 15 seconds
- Detect: `activity == "InACall"` or `"InAMeeting"` or `"InAConferenceCall"`
- Catches ad-hoc Teams calls not on calendar
- Grace period: wait 30 seconds after `activity` returns to `Available` before stopping

### Meetily Integration

Need to figure out:
1. How to programmatically start/stop Meetily recording
2. How to get the WAV file path after recording stops
3. Whether Meetily has a CLI, IPC, or command-line API

Options:
- Tauri IPC commands
- CLI wrapper
- Direct control of system audio capture (bypass Meetily for recording)
