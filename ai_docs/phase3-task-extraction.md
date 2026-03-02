# Phase 3: Task Extraction + Classification (Week 5–6)

## Goals

Enable Claude to classify meetings to projects and extract structured tasks from transcripts. This is where the project-centric model comes alive.

## Tasks

- [ ] Implement `create_task`, `list_tasks`, `update_task` MCP tools — **DONE** (implemented in Phase 1)
- [ ] Implement `get_calendar_context` and `classify_meeting_project` — **DONE** (implemented in Phase 1)
- [ ] Add `client_domains` matching for attendee-based project classification — **DONE** (schema supports it)
- [ ] Seed 3–5 real projects with client names, descriptions, keywords, domains
- [ ] Build `/process-meetings` and `/daily-digest` MCP prompts — **DONE** (implemented in Phase 1)
- [ ] Test Scribe vs local Whisper on a real Portuguese meeting — compare accuracy
- [ ] Configure Scribe keyterms with client/project-specific vocabulary
- [ ] Test full flow: calendar → record → transcribe → classify → extract → store

## Classification Strategy

The LLM classifies meetings to projects using multiple signals:

### Signal Priority

1. **Calendar subject** — If the subject contains a project or client name, it's a near-certain match
2. **Attendee email domains** — If attendee domains match a project's `client_domains`, strong signal
3. **Transcript content** — Mentions of client names, project keywords, topics
4. **Historical patterns** — Same attendees usually map to the same project

### The `get_calendar_context()` Tool

This is the primary classification tool. It returns:
- Meeting metadata (subject, attendees)
- Transcript preview (first 2000 chars)
- All active projects with their client_domains and keywords

The LLM reasons over this context to classify with a confidence score.

### Handling Edge Cases

- **No matching project** — Claude suggests creating a new one
- **Multiple possible projects** — Claude asks for clarification
- **Internal meetings** — Map to an "Internal Ops" project or skip
- **Multi-project meetings** — Support multiple classifications via `meeting_project_map`

## Task Extraction Patterns

The LLM should identify:

| Pattern | Example | Task |
|---|---|---|
| Direct assignment | "Sarah, can you send the wireframes?" | Assigned to Sarah |
| Self-commitment | "I'll have that ready by Friday" | Assigned to speaker |
| Deadline mention | "We need this by end of Q1" | Deadline captured |
| Decision | "Let's go with Option B" | Logged as decision |
| Follow-up | "Let's circle back on this next week" | Follow-up task |
| Blocker | "We're blocked on the API access" | High priority blocker |
