# Phase 5: Refinement (Week 9–10)

## Goals

Tune accuracy, add advanced features, benchmark transcription options, and prepare for daily use.

## Tasks

- [ ] Add confidence scoring to project classification
- [ ] Support meetings spanning multiple projects
- [ ] Export: generate project status reports as markdown
- [ ] Tune detection thresholds based on real usage
- [ ] Benchmark all three STT options on actual meetings — settle on default
- [ ] Test Scribe→Whisper automatic fallback when offline
- [ ] Consider adding email/Teams chat tools to MCP server (Graph API)
- [ ] Document setup for fresh machines (Meetily install, Azure AD, ElevenLabs, MCP config)

## Transcription Benchmarking

Test each engine on the same set of real meetings (at least 3 English, 3 Portuguese, 1 mixed):

| Metric | Whisper Medium | Whisper Turbo | Scribe |
|---|---|---|---|
| English WER | measure | measure | measure |
| Portuguese WER | measure | measure | measure |
| Processing time | measure | measure | measure |
| Task extraction accuracy | measure | measure | measure |

"Task extraction accuracy" = did the LLM correctly identify all action items from each transcript? This is the metric that matters most.

## Advanced Features to Consider

### Confidence-Based Classification

Instead of binary classification, use a confidence score:
- ≥ 0.9 — Auto-classify
- 0.5–0.9 — Classify but flag for review
- < 0.5 — Ask user to classify manually

### Multi-Project Meetings

Some meetings span multiple projects. The `meeting_project_map` table supports this:
```sql
INSERT INTO meeting_project_map (meeting_id, project_id, confidence)
VALUES (1, 3, 0.7), (1, 5, 0.3);
```

Tasks from the meeting should be split across the relevant projects.

### Export / Reporting

- `/project-report <project>` — Generate a markdown status report
- Overdue task alerts
- Weekly email digest (via Graph API `sendMail`)

### Email/Chat Integration

Graph API can also read:
- `Mail.Read` — Scan emails for action items from meeting follow-ups
- Chat messages — Capture action items from Teams chat threads

This is a stretch goal for Phase 5+.
