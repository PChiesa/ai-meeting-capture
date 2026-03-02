# Phase 4: OS Detection + Polish (Week 7–8)

## Goals

Complete the detection system with Layer 3 (OS process + mic) and Layer 4 (call records), and polish edge cases.

## Tasks

- [ ] Integrate Layer 3 (OS process + mic detection) for Zoom/Meet/Webex
- [ ] Add Google Meet browser window title detection
- [ ] Implement Layer 4 (post-meeting callRecords polling, needs admin consent)
- [ ] Grace period logic, edge case handling (back-to-back meetings, drops)
- [ ] System notifications for recording start/stop/transcript ready
- [ ] Build `/weekly-review` MCP prompt — **DONE** (implemented in Phase 1)

## Layer 3 — OS Process + Mic Detection

### Supported Platforms

**macOS:**
- Process detection via `ps aux`
- Google Meet via AppleScript window title inspection
- Mic activity via `log show` for Control Center mic usage

**Windows:**
- Process detection via `tasklist /FO CSV`
- Google Meet browser detection — TBD (may need accessibility API)
- Mic activity — TBD (may need WMI or audio API)

### Known Meeting Processes

| macOS Process | Windows Process | App |
|---|---|---|
| `zoom.us` | `Zoom.exe` | Zoom |
| `Microsoft Teams` | `Teams.exe` / `ms-teams.exe` | Teams |
| `webex` | `CiscoCollabHost.exe` | Webex |
| `FaceTime` | — | FaceTime |
| `Slack` | `slack.exe` | Slack Huddles |

### Google Meet Caveat

Meet runs in a browser, so detection relies on window title inspection. Less reliable than native app detection. Primary catch for Meet should be Layer 1 (calendar) since most Meet meetings come from invites.

## Edge Cases to Handle

1. **Back-to-back meetings** — Detect meeting change (different subject/attendees) and split transcripts
2. **Brief drops** — 60-second grace period before stopping recording
3. **Screen sharing vs actual meeting** — Presence API may show "Presenting" which isn't a meeting
4. **Microphone-less meetings** — Some users only listen. Consider adding process-only detection mode
5. **VPN/network issues** — Graph API polling may fail. Layer 3 works offline as fallback

## System Notifications

- Recording started: "Recording started (calendar: 'Acme Weekly Sync')"
- Recording stopped: "Recording stopped. Transcript processing..."
- Transcript ready: "Transcript ready. Run /process-meetings in Claude Desktop."
- Error: "Meeting detected but Meetily recording failed"

### Implementation

macOS: `osascript -e 'display notification "..." with title "AI Meeting Capture"'`
Windows: `plyer` library or PowerShell `New-BurntToastNotification`
