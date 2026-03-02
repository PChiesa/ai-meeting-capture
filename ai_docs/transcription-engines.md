# Transcription Engines — Comparison and Configuration

## Overview

AI Meeting Capture supports three transcription engines, configurable via `config.yaml`. The system uses a primary + fallback strategy.

## Option A: Whisper Medium (Local CPU)

**Best for:** Day-to-day use when you want everything local and don't want to wait too long.

- **Model:** `whisper-medium` (769M params)
- **Engine:** `faster-whisper` with CTranslate2 (int8 quantization)
- **Speed:** ~20–35 min for a 1-hour meeting on i7-10th-gen
- **English WER:** ~5–8%
- **Portuguese WER:** ~12–18% (adequate for task extraction; Claude fills gaps)
- **Languages:** 99 (auto-detect)
- **Privacy:** Fully local, audio never leaves your machine

### Configuration

```yaml
transcription:
  default: "whisper-medium"
  whisper:
    model: "medium"
    compute_type: "int8"
    cpu_threads: 8
    vad_filter: true
    vad_min_silence_ms: 1000
```

## Option B: Whisper Large V3 Turbo (Local CPU)

**Best for:** Important meetings where you need the highest local accuracy, especially for Portuguese.

- **Model:** `large-v3-turbo` (809M params, 4 decoder layers)
- **Engine:** `faster-whisper` with CTranslate2 (int8 quantization)
- **Speed:** ~25–45 min for a 1-hour meeting on i7-10th-gen
- **English WER:** ~3–5%
- **Portuguese WER:** ~8–12%
- **Languages:** 99 (auto-detect)
- **Privacy:** Fully local

### Configuration

```yaml
transcription:
  default: "whisper-turbo"
  whisper:
    model: "large-v3-turbo"
    compute_type: "int8"
    cpu_threads: 8
    vad_filter: true
```

### Key CPU Optimizations

- `compute_type="int8"` — Quantization cuts memory and compute ~50%
- `beam_size=1` — Greedy decoding, much faster than default beam_size=5
- `vad_filter=True` — Skip silence segments, ~40% speedup if meeting has pauses
- `cpu_threads=8` — Use all physical cores (don't exceed physical core count)

## Option C: ElevenLabs Scribe v2 (Cloud API)

**Best for:** Best possible accuracy, especially for Portuguese or mixed-language meetings.

- **Model:** ElevenLabs Scribe v2 (cloud)
- **Speed:** Seconds
- **English WER:** ~3.3%
- **Portuguese WER:** ≤5% ("Excellent Accuracy" tier)
- **Languages:** 99 with seamless code-switching
- **Privacy:** Cloud (SOC 2, HIPAA, GDPR; zero-retention available)
- **Cost:** ~$0.28–0.40/hr of audio
- **Extras:** Speaker diarization (32), word timestamps, audio events, keyterm prompting

### Configuration

```yaml
transcription:
  default: "scribe"
  scribe:
    api_key: "${ELEVENLABS_API_KEY}"
    zero_retention: true
    keyterms:
      - "Acme Corp"
      - "NovaTech"
      - "Sprint Review"
```

### Why Scribe Wins

1. Portuguese accuracy is 2–3x better than Whisper
2. Built-in code-switching handles English↔Portuguese mid-sentence
3. Speaker diarization is built in — no separate pyannote pipeline
4. Keyterm prompting: provide up to 100 project-specific terms
5. Results in seconds instead of 30+ minutes

## Comparison Table

| | Whisper Medium | Whisper Turbo | Scribe v2 |
|---|---|---|---|
| English WER | ~5–8% | ~3–5% | ~3.3% |
| Portuguese WER | ~12–18% | ~8–12% | ≤5% |
| Code-switching | Poor | Poor | Excellent |
| Speed (1hr) | ~20–35 min | ~25–45 min | Seconds |
| Speaker diarization | No | No | Built-in (32) |
| Privacy | Local | Local | Cloud (zero-ret.) |
| Cost | Free | Free | ~$0.28–0.40/hr |
| Keyterm prompting | No | No | Yes (100 terms) |
| GPU needed? | No | No | No (cloud) |

## Routing Logic

The transcription router in `transcribe.py` works as follows:

1. Try the configured `default` engine
2. If it fails (API error, network down, etc.), try the `fallback` engine
3. Both `default` and `fallback` are configurable in `config.yaml`

Recommended setups:
- **Always online:** `default: scribe`, `fallback: whisper-medium`
- **Privacy first:** `default: whisper-turbo`, `fallback: whisper-medium`
- **Speed + local:** `default: whisper-medium`, `fallback: whisper-medium`
